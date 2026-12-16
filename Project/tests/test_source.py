import json
from collections import Counter
from pathlib import Path

import pytest
from pdfplumber.page import Page

from src.source import audit_source


SOURCE = Path(__file__).resolve().parents[1] / "data" / "source"
# Counted from the printed application starts, not from extracted table cells.
PAGE_COUNTS = [17, 18, 17, 20, 19, 19, 19, 22, 14, 18, 17, 19, 20, 22, 25, 26, 30, 12]


@pytest.fixture(scope="module")
def snapshot():
    manifest = json.loads((SOURCE / "cder_aa_2026-09-30.manifest.json").read_text())
    return (SOURCE / manifest["file"]).read_bytes(), manifest


@pytest.fixture(scope="module")
def result(snapshot):
    return audit_source(*snapshot)


def test_frozen_source_and_page_counts(result, snapshot):
    assert set(result) == {"audit", "raw_rows", "records", "exclusions", "duplicates"}
    assert json.loads(json.dumps(result, allow_nan=False)) == result
    audit = result["audit"]
    assert audit["sha256"] == snapshot[1]["sha256"]
    assert audit["title"] == "CDER Drug and Biologic Accelerated Approvals Based on a Surrogate Endpoint"
    assert audit["report_as_of"] == "2026-09-30"
    assert audit["pages"] == 18
    assert audit["text_page_counts"] == audit["table_page_counts"] == PAGE_COUNTS
    assert audit["reconciled"] and not audit["needs_review"]
    assert audit["printed_total_approvals"] == len(result["raw_rows"]) == len(result["records"]) == 354
    assert result["duplicates"] == result["exclusions"] == []
    assert Counter(row["status"] for row in result["records"]) == {
        "converted": 213, "withdrawn": 55, "ongoing": 86,
    }


def test_real_row_five_not_page_one_section_title(result):
    row = result["records"][4]
    assert (row["source_id"], row["page"], row["row"]) == ("p01-r05", 1, 5)
    assert result["raw_rows"][4]["raw_cells"] == row["raw_cells"]
    assert len(row["raw_cells"]) == 10
    assert row["raw_cells"][0] == "BLA-761183\nSupplement 10"
    assert row["application"] == "BLA-761183 Supplement 10"
    assert (row["brand"], row["ingredient"], row["applicant"]) == (
        "TZIELD", "TEPLIZUMAB-MZWV", "PROVENTION BIO INC",
    )
    assert row["indication"] == (
        "TO DELAY THE DECLINE IN ENDOGENOUS INSULIN PRODUCTION IN PEDIATRIC "
        "PATIENTS AGE 8 TO 17 RECENTLY DIAGNOSED WITH STAGE 3 TYPE 1 DIABETES (T1D)"
    )
    assert (row["received_date"], row["approval_date"], row["event_date"]) == (
        "2025-07-21", "2026-06-12", None,
    )
    assert (row["status"], row["review_months"]) == ("ongoing", 10.7)


def test_same_size_corruption_rejected_by_digest(snapshot):
    pdf, manifest = snapshot
    corrupt = bytes([pdf[0] ^ 1]) + pdf[1:]
    with pytest.raises(ValueError, match=r"(?i)sha-?256|digest"):
        audit_source(corrupt, manifest)


def test_source_annotations_survive_cleaning(result):
    rows = {r["source_id"]: r for r in result["records"]}
    missing, provisional = rows["p08-r14"], rows["p11-r01"]
    assert (missing["brand_raw"], missing["brand"], missing["brand_fallback"]) == (
        "", "", True,
    )
    assert (provisional["brand_raw"], provisional["brand"], provisional["brand_fallback"]) == (
        "N/A 1", "N/A 1", True,
    )
    assert "brand_missing" in missing["flags"] and "brand_provisional" in provisional["flags"]
    adjusted = rows["p17-r04"]
    assert (adjusted["raw_cells"][6], adjusted["review_months"], adjusted["review_months_adjusted"]) == (
        "7.8†", 7.8, True,
    )
    assert adjusted["raw_cells"][9] == "11/12/2010 2"
    assert (adjusted["event_date"], adjusted["status"]) == ("2010-11-12", "withdrawn")
    assert adjusted["date_footnotes"] == {"event_date": "2"}
    assert rows["p17-r28"]["date_footnotes"] == {"event_date": "3"}
    assert rows["p17-r28"]["event_date"] == "2006-03-28"
    assert result["audit"]["flag_counts"]["review_months_adjusted"] == 4


@pytest.mark.parametrize(("key", "incorrect"), [
    ("title", "An unrelated FDA report"),
    ("report_as_of", "2026-06-30"),
    ("printed_total_approvals", 353),
    ("pages", 17),
    ("bytes", 100),
])
def test_manifest_metadata_must_match_document(snapshot, key, incorrect):
    pdf, manifest = snapshot
    with pytest.raises(ValueError, match=key):
        audit_source(pdf, {**manifest, key: incorrect})


def change_table_page(monkeypatch, page_number, change):
    """Inject table-reading faults without changing the PDF or its page text."""
    extract = Page.extract_tables

    def altered(page, *args, **kwargs):
        tables = extract(page, *args, **kwargs)
        if page.page_number == page_number:
            change(tables[-1])
        return tables

    monkeypatch.setattr(Page, "extract_tables", altered)


@pytest.mark.parametrize(("change", "error"), [
    (lambda t: t.pop(), "reconciliation"),
    (lambda t: t[0].__setitem__(2, "Unrecognized header"), "schema"),
    (lambda t: t[1].pop(), "schema"),
])
def test_refuse_structurally_unreliable_extraction(snapshot, monkeypatch, change, error):
    change_table_page(monkeypatch, 2, change)
    with pytest.raises(ValueError, match=error):
        audit_source(*snapshot)


def test_auditable_row_exceptions_never_enter_valid_records(snapshot, monkeypatch):
    # Page 2 has one header, so table[1] is the first approval.
    def faults(table):
        table[1][8:10] = ["Converted", ""]
        table[2][8:10] = ["Not Yet Converted", "9/1/2026"]
        table[3][8] = "Withdrawn?"
        table[4][8:10] = ["Converted", "2/30/2026"]
        table[5][4] = "not a date"
        table[6][5] = "8/1/2025??"
        table[7][2] = ""
        table[8][4] = "9/30/2026"
        table[9][8:10] = ["Converted", "1/1/1900"]
        table[10][8:10] = ["Converted", "10/1/2026"]
        table[11][5] = ""
        table[12][5] = "10/2/2026"
        table[13][6] = "twelve"

    change_table_page(monkeypatch, 2, faults)
    r = audit_source(*snapshot)
    expected = [
        "resolved_without_event_date", "ongoing_with_event_date", "unknown_status",
        "malformed_event_date", "malformed_received_date", "malformed_approval_date",
        "missing_ingredient", "received_after_approval", "event_before_approval",
        "event_after_report", "missing_approval_date", "approval_after_report",
        "malformed_review_months",
    ]
    excluded = {e["source_id"]: e for e in r["exclusions"]}
    assert len(excluded) == len(expected)
    for i, reason in enumerate(expected, 1):
        assert reason in excluded[f"p02-r{i:02}"]["reasons"]
    assert excluded["p02-r01"]["status"] == "converted"
    assert excluded["p02-r01"]["event_date"] is None
    assert excluded["p02-r04"]["raw_cells"][9] == "2/30/2026"
    assert not excluded.keys() & {row["source_id"] for row in r["records"]}
    assert r["audit"]["needs_review"] and r["audit"]["reconciled"]
    assert len(r["raw_rows"]) == 354 == len(r["records"]) + len(excluded)


def test_conflicts_quarantine_both_rows_and_duplicates_link_to_retained_source(snapshot, monkeypatch):
    # Each pair shares a full application but originally describes different indications.
    def faults(t):
        t[11] = t[10].copy()
        t[14] = t[13].copy()
        t[14][8:10] = ["Converted", "9/1/2026"]

    change_table_page(monkeypatch, 2, faults)
    r = audit_source(*snapshot)
    assert [(d["source_id"], d["duplicate_of"]) for d in r["duplicates"]] == [
        ("p02-r11", "p02-r10"),
    ]
    assert {e["source_id"] for e in r["exclusions"]} == {"p02-r13", "p02-r14"}
    assert all("conflicting_records" in e["reasons"] for e in r["exclusions"])
    assert r["audit"]["conflicts"][0]["source_ids"] == ["p02-r13", "p02-r14"]
    assert len(r["records"]) == 351
