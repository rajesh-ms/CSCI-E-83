"""Descriptive summaries and a reproducible worklist for action-document review."""

from collections import Counter
import random

import numpy as np

from .cohorts import non_oncology_target


def _other_mix(primary):
    """Pool targets seen only once across eras, without looking at outcomes."""
    pairs = [(non_oncology_target(r["indication"]), r) for r in primary if r["therapy"] == "other"]
    frequency = Counter(name for name, _ in pairs)
    cells = Counter()
    converted = Counter()
    for name, row in pairs:
        if frequency[name] == 1 and name != "Unclassified":
            name = "Single-record indications"
        key = (name, row["era"])
        cells[key] += 1
        converted[key] += row["five_year_state"] == "converted"
    names = sorted({name for name, _ in cells},
                   key=lambda name: (name == "Single-record indications", -frequency[name], name))
    return [{"condition": name, "era": era, "n": cells[name, era],
             "converted": converted[name, era]} for name in names for era in ("early", "late")]


def describe(cohorts: dict, seed: int, *, supplements=()) -> dict:
    primary = cohorts["primary"]
    eligible = cohorts["eligible"]
    annual = Counter(int(r["approval_date"][:4]) for r in eligible)
    selected = Counter(int(r["approval_date"][:4]) for r in primary)
    coverage = [{"year": year, "n": annual[year], "selected": selected[year]}
                for year in range(2000, 2021)]
    peak = max(coverage, key=lambda row: row["n"])["year"]
    brands = Counter(r["brand"] for r in eligible if r["approval_date"][:4] == str(peak)
                     and r["brand"] and not r.get("brand_fallback"))
    peak_brand = None
    if brands:
        brand, count = brands.most_common(1)[0]
        peak_brand = {"year": peak, "brand": brand, "n": count}
    ties = [t for t in cohorts.get("ties", []) if t["cohort"] == "primary"]
    selection = {"ties": len(ties), "outcome_changes": sum(t["outcome_changes"] for t in ties)}
    outcomes, follow_up = [], []
    for group in ("oncology", "other"):
        for era in ("early", "late"):
            cell = [r for r in primary if (r["therapy"], r["era"]) == (group, era)]
            counts = Counter(r["five_year_state"] for r in cell)
            outcomes.append({"therapy": group, "era": era, "n": len(cell),
                             **{s: counts[s] for s in ("converted", "withdrawn", "unresolved")}})
            after_five = Counter(r["status"] for r in cell if r["five_year_state"] == "unresolved")
            follow_up.append({"therapy": group, "era": era,
                              **{s: after_five[s] for s in ("converted", "withdrawn", "ongoing")}})
    later = Counter(r["status"] for r in primary if r["five_year_state"] == "unresolved")
    timings = {
        "review_months": [(r, r["review_months"]) for r in primary if r["review_months"] is not None],
        "conversion_years": [(r, r["resolution_years"]) for r in primary if r["status"] == "converted"],
        "withdrawal_years": [(r, r["resolution_years"]) for r in primary if r["status"] == "withdrawn"],
    }
    durations, outliers = {}, []
    for name, pairs in timings.items():
        if not pairs:
            durations[name] = {"n": 0, "min": None, "median": None, "max": None, "upper_fence": None}
            continue
        values = [value for _, value in pairs]
        q1, median, q3 = map(float, np.quantile(values, [0.25, 0.5, 0.75]))
        fence = q3 + 1.5 * (q3 - q1)
        durations[name] = {"n": len(pairs), "min": min(values), "median": median,
                           "max": max(values), "upper_fence": fence}
        outliers.extend({"measure": name, "value": v, "upper_fence": fence, "source_id": r["source_id"],
                         "page": r["page"], "brand": r["brand"], "approval_date": r["approval_date"],
                         "event_date": r["event_date"]} for r, v in pairs if v > fence)
    return {"annual": coverage, "peak_brand": peak_brand, "other_mix": _other_mix(primary),
            "selection": selection, "follow_up": follow_up,
            "outcomes": outcomes, "subsequent": {s: later[s] for s in ("converted", "withdrawn", "ongoing")},
            "durations": durations, "outliers": outliers,
            "checklist": _checklist(primary, eligible, seed, supplements)}


def _checklist(primary, eligible, seed, supplements):
    rng = random.Random(seed)
    chosen, alternatives = [], {}
    key = lambda r: " ".join(r["ingredient"].casefold().split())
    for r in primary:
        peers = [x for x in eligible if key(x) == key(r) and x["approval_date"] == r["approval_date"]
                 and x["source_id"] != r["source_id"]]
        alternatives[r["source_id"]] = "; ".join(sorted(x["source_id"] for x in peers))
        if key(r) in {"brentuximab vedotin", "ciprofloxacin"} and any(
                x["five_year_state"] != r["five_year_state"] for x in peers):
            chosen.append(r)
    order = sorted(primary, key=lambda x: x["source_id"])
    rng.shuffle(order)
    groups = sorted({(r["era"], r["therapy"]) for r in primary})
    while len(chosen) < min(10, len(primary)):
        available = [r for r in order if r not in chosen]
        represented = Counter((r["era"], r["therapy"]) for r in chosen)
        group = min((g for g in groups if any((r["era"], r["therapy"]) == g for r in available)),
                    key=lambda g: represented[g])
        chosen.append(next(r for r in available if (r["era"], r["therapy"]) == group))
    # Freeze the original sample before adding any purposively documented examples.
    sampled = {r["source_id"] for r in chosen}
    available = {r["source_id"]: r for r in primary if r["source_id"] not in sampled}
    for ref in supplements:
        if ref not in available:
            raise ValueError(f"Invalid or repeated supplemental check: {ref}")
        chosen.append(available.pop(ref))
    fields = ("source_id", "page", "era", "therapy", "application", "brand", "ingredient", "indication",
              "approval_date", "status", "event_date", "five_year_state")
    return [{**{k: r[k] for k in fields}, "alternative_source_ids": alternatives[r["source_id"]],
             "action_document_url": "", "verification_status": "pending", "review_note": "",
             "review_set": "sample" if r["source_id"] in sampled else "supplement",
             "supporting_url": ""} for r in chosen]
