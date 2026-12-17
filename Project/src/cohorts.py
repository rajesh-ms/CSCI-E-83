"""Cohorts of FDA regulatory records (not patients or trials)."""

from collections import defaultdict
from datetime import date
from itertools import groupby, product
import re


# Indication-only codebook, reviewed on the eligible September PDF rows
# (pp. 6–17), without the status or action date. The group is broader than
# malignant disease: SEGA/astrocytoma and renal angiomyolipoma in TSC are
# tumor-directed uses (p14). TSC by itself is not. OFORTA's "LEUEMIA (CLL)"
# on that page needs no spelling correction: CLL is independent evidence.
# SCLC and CML also occur without an expanded diagnosis. Do not use ALL
# (ordinary word), an "-oma" suffix, any chemotherapy, biomarker, or brand.
_ONCOLOGY_TERM = re.compile(
    r"\b(?:cancers?|(?:adeno|cholangio)?carcinomas?|sarcomas?|melanomas?|"
    r"lymphomas?(?!\s+kinase)|leuka?emias?|myelomas?|"
    r"neuroblastomas?|glioblastomas?|astrocytomas?|angiomyolipomas?|"
    r"(?:solid|gastrointestinal stromal) tumou?rs?|"
    r"hematolog(?:ic|ical) malignanc(?:y|ies)|cll|cml|sclc|nsclc|sega|gist)\b",
    re.IGNORECASE,
)

# The actual targets on the non-oncology rows, including nonmalignant
# hematology and infectious disease. HIV is a qualifier rather than a veto:
# the indications for Kaposi sarcoma on p7 include HIV-negative and AIDS
# populations. "Follicular development" (p16) is fertility, not lymphoma.
_OTHER_TERM = re.compile(
    r"\b(?:HIV(?:[- ]1)?|iron overload|chagas disease|duchenne muscular dystrophy|"
    r"tuberculosis|sickle cell disease|mycobacterium avium complex|fabry disease|"
    r"primary biliary cholangitis|methemoglobinemia|reversal of the anticoagulant effects|"
    r"neurogenic orthostatic hypotension|hunter syndrome|preterm birth|thrombocytopenia|"
    r"bacillus anthracis|anthrax|pulmonary arterial hypertension|multiple sclerosis|"
    r"follicular development)\b", re.IGNORECASE,
)

# Ignore mentions in an explicitly historical/negative clause. Don't discard
# the rest of the indication (a separate active target can still qualify).
_BACKGROUND = re.compile(
    r"\b(?:history of|no evidence of|without)\b"
    r".*?(?=[.;,]|\b(?:but|now|(?:and|with) active|for (?:the )?treatment of)\b|$)",
    re.IGNORECASE,
)


def _therapy(indication):
    text = " ".join(indication.split())
    background = list(_BACKGROUND.finditer(text))
    for term in _ONCOLOGY_TERM.finditer(text):
        if not any(m.start() <= term.start() < m.end() for m in background):
            return "oncology", f"Indication term: {term[0]}"
    other = _OTHER_TERM.search(text)
    if other:
        return "other", f"Indication term: {other[0]}"
    if background:
        return "other", f"Background only, not a tumor target: {background[0][0]}"
    return "other", "No reviewed oncology term; unrecognized indication (review)"


def non_oncology_target(indication: str) -> str:
    """Name the first reviewed target, only after selection and therapy coding."""
    match = _OTHER_TERM.search(" ".join(indication.split()))
    if not match:
        return "Unclassified"
    term = match[0].casefold()
    if term.startswith("hiv"):
        return "HIV"
    if term == "bacillus anthracis":
        return "Anthrax"
    return term.capitalize()


def fifth_anniversary(approval: date) -> date:
    try:
        return approval.replace(year=approval.year + 5)
    except ValueError:  # February 29 has no counterpart five years later.
        return date(approval.year + 5, 2, 28)


def _name_key(text):
    return " ".join((text or "").split()).casefold()


def _ingredient_key(row):
    return _name_key(row["ingredient"])


def _product_key(row):
    brand = _name_key(row["brand"])
    # Use an ingredient fallback only in this selection key, not as a reported brand.
    if not brand or re.fullmatch(r"n/a(?: \d+)?", brand):
        return _ingredient_key(row)
    # VITRAKVI (p9), LEVAQUIN (p15) and KALETRA (p16) print dosage forms
    # after the proprietary name. Remove only those documented parentheticals;
    # JADENU SPRINKLE and AFINITOR DISPERZ, for example, remain distinct.
    return re.sub(r"\s+\((?:capsules|oral solution)\)$", "", brand)


def _eligible_records(records, cutoff):
    eligible = []
    seen_refs = set()
    for row in records:
        approval = date.fromisoformat(row["approval_date"])
        if not 2000 <= approval.year <= 2020:
            continue
        anniversary = fifth_anniversary(approval)
        if anniversary > cutoff:
            continue
        ref = row["source_id"]
        if not ref or ref in seen_refs:
            raise ValueError(f"{ref!r}: missing or repeated eligible source_id")
        seen_refs.add(ref)
        if not _ingredient_key(row) or not _name_key(row["indication"]):
            raise ValueError(f"{row['source_id']}: missing ingredient or indication")
        status = row["status"]
        if status not in ("ongoing", "withdrawn", "converted") or (
            (status == "ongoing") != (row["event_date"] is None)
        ) or row["event_date"] == "":
            raise ValueError(f"{row['source_id']}: inconsistent status/event_date")
        event = date.fromisoformat(row["event_date"]) if row["event_date"] else None
        if event is not None and not approval <= event <= cutoff:
            raise ValueError(f"{row['source_id']}: action outside observation period")
        state = status if event and event <= anniversary else "unresolved"
        therapy, evidence = _therapy(row["indication"])
        eligible.append({
            **row, "five_year_state": state, "converted5": int(state == "converted"),
            "era": "early" if approval.year < 2010 else "late",
            "therapy": therapy, "therapy_evidence": evidence,
            "resolution_years": (event - approval).days / 365.25 if event else None,
        })
    return sorted(eligible, key=lambda row: row["source_id"])


def _text_rank(row):
    return (_name_key(row["indication"]), _name_key(row["application"]))


def _select_units(rows, key):
    groups = defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)
    selected, ties = [], {}
    for unit in sorted(groups):
        group = groups[unit]
        first = min(r["approval_date"] for r in group)
        candidates = sorted((r for r in group if r["approval_date"] == first),
                            key=lambda r: (*_text_rank(r), r["source_id"]))
        selected.append(candidates[0])
        if len(candidates) > 1:
            ties[unit] = candidates
    return selected, ties


def _tie_summary(cohort, unit, candidates):
    # A stable printed source location is the last resort, not evidence that
    # one use took precedence. Preserve every tied reference, even if its
    # five-year state and therapy are the same as the selected record's.
    ambiguous = []
    for _, subset in groupby(candidates, _text_rank):
        refs = [r["source_id"] for r in subset]
        if len(refs) > 1:
            ambiguous.append(refs)
    first = candidates[0]
    return {
        "cohort": cohort, "unit_key": unit, "approval_date": first["approval_date"],
        "selected_source_id": first["source_id"],
        "candidate_source_ids": [r["source_id"] for r in candidates],
        "ambiguous_source_ids": ambiguous,
        "outcome_changes": any(r["five_year_state"] != first["five_year_state"] for r in candidates),
        "therapy_changes": any(r["therapy"] != first["therapy"] for r in candidates),
    }


def _tie_alternatives(primary, ties):
    options = []
    for candidates in ties.values():
        # Candidates are already ranked without using outcomes. Keep the
        # first representative for each different three-state/therapy pair.
        by_result = {}
        for r in candidates:
            by_result.setdefault((r["five_year_state"], r["therapy"]), r)
        if len(by_result) > 1:
            options.append(list(by_result.values()))
    alternatives = {}
    for combination in product(*options):
        swaps = {_ingredient_key(r): r for choices, r in zip(options, combination)
                 if r["source_id"] != choices[0]["source_id"]}
        if swaps:
            label = "; ".join(f"{unit}: {r['source_id']}" for unit, r in swaps.items())
            alternatives[label] = [swaps.get(_ingredient_key(r), r) for r in primary]
    return alternatives


def build_cohorts(records: list[dict], as_of: str) -> dict:
    """Select earliest eligible uses from audited records in the dated snapshot.

    ``eligible`` contains records; the four selected cohorts contain units.
    ``ties`` audits earliest-date candidates *within each* cohort. Only
    ``tie_alternatives`` varies the primary cohort. Eventual resolution
    intervals are elapsed days / 365.25, not the calendar endpoint test.
    No date, name, or therapy field in a source row is rewritten.
    """
    eligible = _eligible_records(records, date.fromisoformat(as_of))
    window = [row for row in eligible if row["approval_date"] >= "2001-01-01"]
    cohorts = {"eligible": eligible, "ties": []}
    for name, rows, key in (
        ("primary", eligible, _ingredient_key), ("products", eligible, _product_key),
        ("window", window, _ingredient_key),
        ("oncology", [r for r in window if r["therapy"] == "oncology"], _ingredient_key),
    ):
        selected, ties = _select_units(rows, key)
        cohorts[name] = selected
        cohorts["ties"].extend(_tie_summary(name, unit, peers) for unit, peers in ties.items())
        if name == "primary":
            cohorts["tie_alternatives"] = _tie_alternatives(selected, ties)
    return cohorts
