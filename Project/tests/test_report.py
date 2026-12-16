import csv
import json
from pathlib import Path

import nbformat
import pytest
from bs4 import BeautifulSoup


def test_missing_review_is_pending_and_a_completed_review_requires_a_source():
    from build_report import merge_reviews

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


def test_opening_summary_reads_labeled_counts_independently_of_display_order():
    from build_report import ROOT
    from src.reporting import report_text

    result = json.loads((ROOT / "results" / "analysis_summary.json").read_text(encoding="utf-8"))
    result["outcomes"].reverse()
    assert "2 of 16 later non-oncology" in report_text(result, result)["intro"]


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
    assert not doc.select("script[src], link[rel~=stylesheet][href]")
    assert len(doc.select('main img[src^="data:image/png;base64,"]')) == 3
    assert len(doc.select("main table")) >= 4
    visible = doc.main.get_text(" ", strip=True)
    assert "115 selected ingredients or combinations" in visible
    assert "pending" in visible


def test_tie_ledger_identifies_the_selected_pdf_row_without_an_empty_source_reference():
    from build_report import ROOT

    with (ROOT / "results" / "ties.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    for row in rows:
        assert row["selected_source_id"] in json.loads(row["candidate_source_ids"])
        if "source_id" in row:
            assert row["source_id"] == row["selected_source_id"]
