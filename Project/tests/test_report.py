import csv
import json
from pathlib import Path

import nbformat
import pytest
from bs4 import BeautifulSoup


def test_missing_review_is_pending_and_a_completed_review_requires_a_source():
    from src.reporting import merge_reviews

    sample = [{"source_id": "p1r1", "verification_status": "pending", "action_document_url": "",
               "review_note": ""}]
    assert merge_reviews(sample, []) == sample
    with pytest.raises(ValueError):
        merge_reviews(sample, [{"source_id": "p1r1", "verification_status": "verified",
                                "action_document_url": "", "review_note": ""}])


@pytest.fixture
def documented_review():
    from build_report import ROOT

    with (ROOT / "results" / "checklist.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    return rows, {**rows[1], "action_document_url": "https://www.fda.gov/media/123456/download",
                  "verification_status": "verified", "review_note": "Test annotation."}


def test_documented_check_cannot_be_reassigned_to_another_approval(documented_review):
    from src.reporting import merge_reviews

    rows, review = documented_review
    assert merge_reviews(rows, [review])[1]["verification_status"] == "verified"
    with pytest.raises(ValueError, match="ingredient"):
        merge_reviews(rows, [{**review, "source_id": rows[0]["source_id"]}])


def test_link_to_agency_homepage_does_not_count_as_documented_verification(documented_review):
    from src.reporting import merge_reviews

    rows, review = documented_review
    with pytest.raises(ValueError, match="action-document"):
        merge_reviews(rows, [{**review, "action_document_url": "https://www.fda.gov/"}])


def test_ongoing_and_source_listing_checks_are_not_independent_decisions(documented_review):
    from src.reporting import merge_reviews

    rows, review = documented_review
    for url in ("https://www.fda.gov/media/196973/download",
                "https://www.fda.gov/drugs/nda-and-bla-approvals/accelerated-approvals/?ref=check"):
        with pytest.raises(ValueError, match="source listing"):
            merge_reviews(rows, [{**review, "action_document_url": url}])
    ongoing = next(r for r in rows if r["status"] == "ongoing")
    with pytest.raises(ValueError, match="ongoing"):
        merge_reviews(rows, [{**ongoing, "verification_status": "verified",
                              "action_document_url": review["action_document_url"]}])
    with pytest.raises(ValueError, match="event_date"):
        merge_reviews(rows, [{**review, "event_date": "2005-01-08"}])


def test_a_dated_daily_med_label_can_support_but_not_replace_an_fda_decision(documented_review):
    from src.reporting import merge_reviews

    rows, review = documented_review
    label = "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=35c227d1-5b24-44b0-b5d3-f0f6b1c46bd5"
    ongoing = next(r for r in rows if r["status"] == "ongoing")
    context = {**ongoing, "verification_status": "context", "supporting_url": label}
    merged = merge_reviews(rows, [context])
    assert next(r for r in merged if r["status"] == "ongoing")["supporting_url"] == label
    with pytest.raises(ValueError, match="action-document"):
        merge_reviews(rows, [{**review, "action_document_url": label}])


def test_opening_summary_reads_labeled_counts_independently_of_display_order():
    from build_report import ROOT
    from src.reporting import report_text

    result = json.loads((ROOT / "results" / "analysis_summary.json").read_text(encoding="utf-8"))
    result["outcomes"].reverse()
    assert "2 of 16 later non-oncology" in report_text(result, result)["intro"]


def test_reordered_checks_with_an_undated_ongoing_record_retain_their_identities():
    from build_report import ROOT
    from src.reporting import merge_reviews

    rows = json.loads((ROOT / "results" / "analysis_summary.json").read_text(encoding="utf-8"))["checklist"]
    assert merge_reviews(rows, rows[::-1]) == rows


def test_delivered_notebook_reexecutes_without_adjacent_project_code_or_inputs(tmp_path):
    from build_report import FINAL_NAME, run_notebook

    root = Path(__file__).resolve().parents[1]
    saved = nbformat.read(root / (FINAL_NAME + ".ipynb"), as_version=4)
    for cell in saved.cells:
        if cell.cell_type == "code":
            cell.execution_count = None
            cell.outputs = []
    assert list(tmp_path.iterdir()) == []
    # Apply only to this test kernel, after Jupyter has set up its local transport.
    saved.cells.insert(0, nbformat.v4.new_code_cell(
        "import sys\n"
        "def no_network(event, args):\n"
        "    if event in {'socket.connect', 'socket.getaddrinfo'}:\n"
        "        raise RuntimeError('Notebook attempted a network request')\n"
        "sys.addaudithook(no_network)"
    ))
    doc = run_notebook(saved, tmp_path)
    nbformat.validate(doc)
    outputs = [o for c in doc.cells if c.cell_type == "code" for o in c.outputs]
    assert all(o.output_type != "error" for o in outputs)
    png = [o for o in outputs if "image/png" in o.get("data", {})]
    assert len(png) >= 3
    evidence = next(o.data["application/json"] for o in outputs if "application/json" in o.get("data", {}))
    expected = json.loads((root / "results" / "analysis_summary.json").read_text(encoding="utf-8"))
    assert evidence == expected
    assert evidence["source"]["printed_total_approvals"] == 354
    assert evidence["verification"]["sampled"] == 10
    assert len(list(csv.DictReader((root / "results" / "primary.csv").open(encoding="utf-8")))) == evidence["n_primary"]
    html = (root / (FINAL_NAME + ".html")).read_text(encoding="utf-8")
    assert html.count("data:image/png;base64,") >= 3


def test_html_reading_copy_is_static_and_shows_the_results_without_network_assets():
    from build_report import FINAL_NAME, ROOT

    doc = BeautifulSoup((ROOT / (FINAL_NAME + ".html")).read_text(encoding="utf-8"), "html.parser")
    assert not doc.select("script, link[rel~=stylesheet][href]")
    images = doc.select('main img[src^="data:image/png;base64,"]')
    notebook = nbformat.read(ROOT / (FINAL_NAME + ".ipynb"), as_version=4)
    plots = [o for c in notebook.cells for o in c.get("outputs", []) if "image/png" in o.get("data", {})]
    assert len(images) == len(plots) >= 7
    for image, plot in zip(images, plots):
        assert image["src"].split(",", 1)[1] == plot.data["image/png"]
        assert image["alt"] == plot.metadata["image/png"]["alt"]
        assert image["alt"].strip() and "No description" not in image["alt"]
    alternatives = " ".join(image["alt"] for image in images)
    assert all(value in alternatives for value in ("45", "12", "HIV", "-26.1", "+10.0", "-9.2", "-5.7"))
    assert len(doc.select("main table")) >= 4
    visible = doc.main.get_text(" ", strip=True)
    assert "115 selected ingredients or combinations" in visible
    assert "pending" in visible


def test_grader_can_read_the_audit_and_evidence_without_running_the_analysis():
    from build_report import FINAL_NAME, ROOT

    page = BeautifulSoup((ROOT / (FINAL_NAME + ".html")).read_text(encoding="utf-8"), "html.parser")
    # Restrict this check to the reading copy, not strings in the program listing.
    for pre in page.select("pre"):
        pre.decompose()
    rows = [[cell.get_text(strip=True) for cell in tr.select("td")] for tr in page.select("tr")]
    assert any("HIV" in row and "10/10" in row and "0/0" not in row for row in rows)
    assert any("23/41" in row and "34/74" in row for row in rows)
    assert any("354" in row for row in rows) and any("213" in row for row in rows)
    links = {link["href"] for link in page.select("a[href]")}
    with (ROOT / "data" / "verification.csv").open(encoding="utf-8-sig", newline="") as file:
        checks = list(csv.DictReader(file))
    assert {r["action_document_url"] for r in checks} <= links
    assert {r["supporting_url"] for r in checks if r["supporting_url"]} <= links
    assert all(any(r["source_id"] in row for row in rows) for r in checks)


def test_reader_can_reconcile_anniversaries_and_tied_approvals_in_the_report():
    from build_report import FINAL_NAME, ROOT

    page = BeautifulSoup((ROOT / (FINAL_NAME + ".html")).read_text(encoding="utf-8"), "html.parser")
    rows = [[c.get_text(strip=True) for c in r.select("td")] for r in page.select("tr")]
    assert any({"p14-r07", "2011-08-19", "2016-08-19", "2015-08-17"} <= set(row) for row in rows)
    cipro = " ".join(" ".join(row) for row in rows if "p16-r25" in row)
    assert all(ref in cipro for ref in ("p16-r23", "p16-r24", "p16-r26", "p17-r01"))
    assert any({"p08-r20", "2019-12-12", "2024-12-12", "Ongoing"} <= set(row) for row in rows)


def test_window_label_distinguishes_first_uses_from_all_eligible_records():
    from build_report import FINAL_NAME, ROOT

    page = BeautifulSoup((ROOT / (FINAL_NAME + ".html")).read_text(encoding="utf-8"), "html.parser")
    rows = [[c.get_text(strip=True) for c in r.select("td")] for r in page.select("tr")]
    label = next(row[0] for row in rows if "111" in row and "80/111" in row)
    assert "first" in label.lower() and "2001-2020" in label
    assert any(label in img["alt"] for img in page.select("img"))


def test_published_decisions_exclude_ongoing_and_indirect_evidence_and_keep_both_ties():
    from build_report import ROOT

    summary = json.loads((ROOT / "results" / "analysis_summary.json").read_text(encoding="utf-8"))
    with (ROOT / "results" / "checklist.csv").open(encoding="utf-8", newline="") as file:
        checks = list(csv.DictReader(file))
    with (ROOT / "data" / "verification.csv").open(encoding="utf-8-sig", newline="") as file:
        annotations = list(csv.DictReader(file))
    by_id = {r["source_id"]: r for r in checks}
    assert len(by_id) == len(checks) == len(annotations)
    assert by_id == {r["source_id"]: r for r in annotations}
    sample = {r["source_id"]: r for r in checks if r["review_set"] == "sample"}
    assert len(sample) == 10 and {"p14-r07", "p16-r25", "p08-r20"} <= sample.keys()
    assert sample["p08-r20"]["verification_status"] == "context"
    documented = [r for r in checks if r["verification_status"] == "verified"]
    assert len(documented) == summary["verification"]["verified"] >= 10
    assert len({r["source_id"] for r in documented}) == len(documented)
    assert all(r["event_date"] and r["review_note"] and r["action_document_url"] for r in documented)
    assert {(r["era"], r["therapy"]) for r in documented} == {
        ("early", "oncology"), ("early", "other"), ("late", "oncology"), ("late", "other")}


def test_source_appendix_displays_the_code_that_ran_and_the_build_driver():
    from build_report import FINAL_NAME, MODULES, ROOT

    page = BeautifulSoup((ROOT / (FINAL_NAME + ".html")).read_text(encoding="utf-8"), "html.parser")
    listings = {pre.get_text().rstrip() for pre in page.select("pre")}
    for path in [ROOT / "build_report.py", *(ROOT / "src" / f"{name}.py" for name in MODULES)]:
        assert path.read_text(encoding="utf-8").rstrip() in listings, path.name


def test_tie_ledger_identifies_the_selected_pdf_row_without_an_empty_source_reference():
    from build_report import ROOT

    with (ROOT / "results" / "ties.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    for row in rows:
        assert row["selected_source_id"] in json.loads(row["candidate_source_ids"])
        if "source_id" in row:
            assert row["source_id"] == row["selected_source_id"]
