import pytest


def _record(i):
    era = "early" if i < 6 else "late"
    status = ("converted", "withdrawn", "ongoing")[i % 3]
    return {
        "source_id": f"p{i + 1}-r1", "page": i + 1, "application": f"NDA {10000+i}",
        "ingredient": f"ingredient {i}", "brand": f"Brand {i}", "indication": f"Use {i}",
        "era": era, "therapy": ("other", "oncology")[i % 2],
        "approval_date": "2003-05-01" if era == "early" else "2013-05-01",
        "status": status, "five_year_state": "unresolved", "review_months": 7.0,
        "event_date": None if status == "ongoing" else ("2010-05-01" if era == "early" else "2020-05-01"),
        "resolution_years": None if status == "ongoing" else 7.0,
    }


def test_late_events_remain_unresolved_but_are_not_currently_ongoing():
    from src.describe import describe

    rows = [_record(i) for i in range(12)]
    output = describe({"eligible": rows, "primary": rows}, 283)
    assert output["subsequent"] == {"converted": 4, "withdrawn": 4, "ongoing": 4}
    assert output["durations"]["conversion_years"]["n"] == 4
    assert output["durations"]["conversion_years"]["median"] == 7.0
    assert sum(r["unresolved"] for r in output["outcomes"]) == 12


def test_checklist_covers_strata_ties_and_never_claims_human_verification():
    from src.describe import describe

    rows = [_record(i) for i in range(12)]
    rows[0]["ingredient"] = "Brentuximab Vedotin"
    alternate = dict(rows[0], source_id="alternate", five_year_state="withdrawn",
                     status="withdrawn", indication="Alternative use", resolution_years=2.0)
    data = {"eligible": [alternate, *rows], "primary": rows}
    checklist = describe(data, 283)["checklist"]
    assert len({r["source_id"] for r in checklist}) == 10
    assert {(r["era"], r["therapy"]) for r in checklist} == {
        ("early", "other"), ("early", "oncology"), ("late", "other"), ("late", "oncology")}
    assert next(r for r in checklist if r["source_id"] == rows[0]["source_id"])["alternative_source_ids"] == "alternate"
    assert all(r["verification_status"] == "pending" and not r["action_document_url"] for r in checklist)
    assert describe(data, 283)["checklist"] == checklist
