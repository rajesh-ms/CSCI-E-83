"""Reconcile the frozen CDER accelerated-approvals report before cohort selection."""

import hashlib
import io
import math
import re
from collections import Counter, defaultdict
from datetime import date, datetime

import pdfplumber


_SOURCE_COLUMNS = (
    "Application Number", "Proprietary Name", "Established Name", "Applicant",
    "FDA Received Date", "Accelerated Approval Date", "Total Time to Accelerated Approval (Months)",
    "Accelerated Approval Indication", "Conversion-Withdrawal Status", "Full Approval Conversion- Withdrawal Date",
)
_SOURCE_APP = re.compile(r"^(NDA|BLA)[ -]+([0-9]{6})\b", re.MULTILINE)
_SOURCE_STATUS = {
    "converted": "converted",
    "not converted - application withdrawn": "withdrawn",
    "not converted - indication withdrawn": "withdrawn",
    "not yet converted": "ongoing",
}


def _source_clean(cell):
    return " ".join((cell or "").split())


def _source_check(manifest, key, observed):
    if observed != manifest.get(key):
        raise ValueError(f"{key} mismatch: manifest={manifest.get(key)!r}, observed={observed!r}")


def _source_header(text, manifest):
    lines = text.splitlines()
    if len(lines) < 3:
        raise ValueError("Missing report title, report_as_of or printed_total_approvals")
    title = _source_clean(lines[0])
    _source_check(manifest, "title", title)
    if not lines[1].startswith("As of "):
        raise ValueError(f"Missing report_as_of in header: {lines[1]!r}")
    try:
        as_of = datetime.strptime(lines[1][6:], "%B %d, %Y").date().isoformat()
    except ValueError as exc:
        raise ValueError(f"Invalid report_as_of in header: {lines[1]!r}") from exc
    _source_check(manifest, "report_as_of", as_of)
    total = re.fullmatch(r"Total Approvals\s+([0-9]+)", lines[2])
    if not total:
        raise ValueError(f"Missing printed_total_approvals in header: {lines[2]!r}")
    printed = int(total[1])
    _source_check(manifest, "printed_total_approvals", printed)
    return {"title": title, "report_as_of": as_of, "printed_total_approvals": printed}


def _source_table_rows(page):
    """Recognize the column header, not a row guessed from its first cell."""
    tables = page.extract_tables()
    if page.page_number == 1 and tables and all(len(r) == 1 for r in tables[0]):
        tables = tables[1:]  # The title/date box sits above the table.
    if len(tables) != 1:
        raise ValueError(f"Unexpected table schema on page {page.page_number}: {len(tables)} data tables")
    table = tables[0]
    for i, cells in enumerate(table):
        header = tuple(map(_source_clean, cells))
        if header == _SOURCE_COLUMNS:
            break
        if page.page_number == 1 and [c for c in header if c] in ([], ["NDA and BLA Accelerated Approvals"]):
            continue
        raise ValueError(f"Unexpected column schema on page {page.page_number}: {header!r}")
    else:
        raise ValueError(f"Missing column schema on page {page.page_number}")

    rows = []
    for row, cells in enumerate(table[i + 1:], 1):
        if len(cells) != len(_SOURCE_COLUMNS):
            raise ValueError(f"Invalid schema on page {page.page_number}, row {row}: {len(cells)} cells")
        rows.append({
            "source_id": f"p{page.page_number:02}-r{row:02}", "page": page.page_number, "row": row,
            "table_row": i + 1 + row, "raw_cells": cells,
        })
    return rows


def _source_extract(pdf_bytes, manifest):
    digest = hashlib.sha256(pdf_bytes).hexdigest()
    _source_check(manifest, "sha256", digest)
    _source_check(manifest, "bytes", len(pdf_bytes))
    raw_rows, text_counts, table_counts = [], [], []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        pages = len(pdf.pages)
        _source_check(manifest, "pages", pages)
        if not pages:
            raise ValueError("Report contains no pages")
        for page in pdf.pages:
            text = page.extract_text()
            if page.page_number == 1:
                header = _source_header(text, manifest)
            # Text starts and ruled-table rows are separate observations. Compare
            # the ordered application numbers too: equal counts alone can cancel errors.
            printed_ids = _SOURCE_APP.findall(text)
            rows = _source_table_rows(page)
            row_ids = []
            for row in rows:
                match = _SOURCE_APP.match(_source_clean(row["raw_cells"][0]))
                row_ids.append(match.groups() if match else None)
            if printed_ids != row_ids:
                raise ValueError(f"Page {page.page_number} reconciliation failed: "
                                 f"text has {len(printed_ids)} application starts, table has {len(rows)} rows; "
                                 "counts or ordered applications differ")
            text_counts.append(len(printed_ids))
            table_counts.append(len(rows))
            raw_rows.extend(rows)
            page.close()
    if len(raw_rows) != header["printed_total_approvals"]:
        raise ValueError(f"Total reconciliation failed: extracted {len(raw_rows)}, "
                         f"printed {header['printed_total_approvals']}")
    audit = {
        **header, "sha256": digest, "bytes": len(pdf_bytes), "pages": pages, "columns": list(_SOURCE_COLUMNS),
        "text_page_counts": text_counts, "table_page_counts": table_counts, "reconciled": True,
    }
    return raw_rows, audit


def _source_date(value, field, notes, reasons):
    if not value:
        if field != "event_date":
            reasons.append(f"missing_{field}")
        return None
    match = re.fullmatch(r"([0-9]{1,2})/([0-9]{1,2})/([0-9]{4})(?: ([23]))?", value)
    if match and (not match[4] or field == "event_date"):
        try:
            iso = date(int(match[3]), int(match[1]), int(match[2])).isoformat()
        except ValueError:
            pass
        else:
            if match[4]:
                notes[field] = match[4]
            return iso
    reasons.append(f"malformed_{field}")
    return None


def _source_parse(raw, as_of):
    app, brand, ingredient, applicant, received, approval, months, indication, status, event = (
        _source_clean(v) for v in raw["raw_cells"]
    )
    flags, reasons, notes = [], [], {}
    for field, value in (("ingredient", ingredient), ("applicant", applicant), ("indication", indication)):
        if not value:
            reasons.append(f"missing_{field}")
    fallback = brand.casefold() in {"", "n/a", "n/a 1"}
    if fallback:
        flags.append("brand_provisional" if brand else "brand_missing")

    received_date = _source_date(received, "received_date", notes, reasons)
    approval_date = _source_date(approval, "approval_date", notes, reasons)
    event_date = _source_date(event, "event_date", notes, reasons)
    flags.extend(f"{field}_footnote_{note}" for field, note in notes.items())
    normalized_status = _SOURCE_STATUS.get(status.casefold())
    if normalized_status is None:
        reasons.append("unknown_status" if status else "missing_status")
    elif normalized_status == "ongoing" and event:
        reasons.append("ongoing_with_event_date")
    elif normalized_status != "ongoing" and not event:
        reasons.append("resolved_without_event_date")
    if received_date and approval_date and received_date > approval_date:
        reasons.append("received_after_approval")
    if approval_date and approval_date > as_of:
        reasons.append("approval_after_report")
    if event_date and approval_date and event_date < approval_date:
        reasons.append("event_before_approval")
    if event_date and event_date > as_of:
        reasons.append("event_after_report")

    duration = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*(†?)", months)
    adjusted = bool(duration and duration[2])
    review_months = float(duration[1]) if duration else None
    if review_months is None or not math.isfinite(review_months):
        review_months = None
        reasons.append("malformed_review_months" if months else "missing_review_months")
    if adjusted:
        flags.append("review_months_adjusted")
    return {
        **raw, "application": app, "brand": brand,
        "brand_raw": raw["raw_cells"][1], "brand_fallback": fallback, "ingredient": ingredient,
        "applicant": applicant, "indication": indication, "received_date": received_date,
        "approval_date": approval_date, "event_date": event_date, "date_footnotes": notes,
        "status": normalized_status, "review_months": review_months, "review_months_adjusted": adjusted,
        "flags": flags, "reasons": reasons,
    }


def _source_classify(parsed):
    # Application alone is not unique. Use its full text (including supplement/
    # original) and the indication. Dates and outcomes must not break conflicts.
    groups = defaultdict(list)
    for row in parsed:
        if row["indication"]:
            groups[(row["application"].casefold(), row["indication"].casefold())].append(row)
    conflicts = []
    for group in groups.values():
        if len(group) < 2:
            continue
        columns = zip(*(r["raw_cells"] for r in group))
        differences = [name for name, cells in zip(_SOURCE_COLUMNS, columns)
                       if len({_source_clean(c).casefold() for c in cells}) > 1]
        if differences:
            conflicts.append({"source_ids": [r["source_id"] for r in group], "differing_columns": differences})
            for row in group:
                row["reasons"].append("conflicting_records")
        elif not group[0]["reasons"]:
            for row in group[1:]:
                row["duplicate_of"] = group[0]["source_id"]
    records, exclusions, duplicates = [], [], []
    for row in parsed:
        if row["reasons"]:
            exclusions.append(row)
        elif "duplicate_of" in row:
            duplicates.append(row)
        else:
            records.append(row)
    return records, exclusions, duplicates, conflicts


def audit_source(pdf_bytes: bytes, manifest: dict) -> dict:
    """Return JSON-safe evidence; never read paths, fetch data or write exports.

    Identity/schema/reconciliation failures raise ValueError. Otherwise every
    printed approval has one raw entry and exactly one disposition: a valid
    record, a linked duplicate, or an exclusion with review reasons. ``row``
    counts approvals from 1 on each page; ``table_row`` includes the header.
    Dates are ISO strings or None. Review months are reported, not recomputed.
    """
    raw_rows, audit = _source_extract(pdf_bytes, manifest)
    parsed = [_source_parse(raw, audit["report_as_of"]) for raw in raw_rows]
    records, exclusions, duplicates, conflicts = _source_classify(parsed)
    audit.update({
        "raw_count": len(raw_rows), "valid_count": len(records), "exclusion_count": len(exclusions),
        "duplicate_count": len(duplicates), "conflicts": conflicts, "needs_review": bool(exclusions),
        "identity_fields": ["application", "indication"],
        "status_counts": dict(Counter(r["status"] for r in records)),
        "flag_counts": dict(Counter(flag for r in parsed for flag in r["flags"])),
        "exclusion_reasons": dict(Counter(reason for r in exclusions for reason in r["reasons"])),
    })
    return {"raw_rows": raw_rows, "records": records, "exclusions": exclusions,
            "duplicates": duplicates, "audit": audit}
