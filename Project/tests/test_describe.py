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


def test_annual_coverage_distinguishes_repeat_records_from_first_eligible_uses():
    from src.describe import describe

    selected = [_record(0), _record(6)]
    repeats = [dict(selected[0], approval_date="2013-06-01", source_id=f"extra{i}") for i in range(2)]
    summary = describe({"eligible": selected + repeats, "primary": selected}, 83)
    years = {r["year"]: r for r in summary["annual"]}
    assert (years[2013]["n"], years[2013]["selected"]) == (3, 1)
    assert (years[2002]["n"], years[2002]["selected"]) == (0, 0)
    assert summary["peak_brand"] == {"year": 2013, "brand": "Brand 0", "n": 2}


def test_disease_mix_keeps_empty_cells_and_counts_only_selected_non_oncology_uses():
    from src.describe import describe

    rows = [dict(_record(0), indication="HIV-1", five_year_state="converted"),
            dict(_record(2), indication="HIV 1"),
            dict(_record(4), indication="Fabry disease"),
            dict(_record(6), indication="FABRY DISEASE", five_year_state="converted"),
            dict(_record(8), indication="Chagas disease"),
            dict(_record(7), indication="Kaposi sarcoma in patients with HIV")]
    repeat = dict(rows[0], source_id="repeat")
    data = describe({"eligible": [*rows, repeat], "primary": rows}, 83)
    counts = {(r["condition"], r["era"]): (r["converted"], r["n"]) for r in data["other_mix"]}
    assert counts == {
        ("HIV", "early"): (1, 2), ("HIV", "late"): (0, 0),
        ("Fabry disease", "early"): (0, 1), ("Fabry disease", "late"): (1, 1),
        ("Single-record indications", "early"): (0, 0), ("Single-record indications", "late"): (0, 1),
    }


def test_follow_up_only_counts_cases_unresolved_at_five_and_audits_primary_ties():
    from src.describe import describe

    rows = [_record(i) for i in (0, 2, 6, 8)]
    rows[0].update(five_year_state="converted", event_date="2004-05-01", resolution_years=1)
    ties = [{"cohort": name, "outcome_changes": changed}
            for name, changed in [("primary", True), ("primary", False), ("products", True)]]
    data = describe({"primary": rows, "eligible": rows, "ties": ties}, 83)
    assert data["selection"] == {"ties": 2, "outcome_changes": 1}
    assert [r for r in data["follow_up"] if r["therapy"] == "other"] == [
        {"therapy": "other", "era": "early", "converted": 0, "withdrawn": 0, "ongoing": 1},
        {"therapy": "other", "era": "late", "converted": 1, "withdrawn": 0, "ongoing": 1},
    ]


def test_extra_document_checks_never_replace_any_sampled_approval():
    from src.describe import describe

    rows = [_record(i) for i in range(12)]
    cohort = {"eligible": rows, "primary": rows}
    sample = describe(cohort, 83)["checklist"]
    sampled_ids = [r["source_id"] for r in sample]
    extra = next(r["source_id"] for r in rows if r["source_id"] not in sampled_ids)
    checks = describe(cohort, 83, supplements=[extra])["checklist"]
    assert checks[:10] == sample and len(checks) == 11
    assert checks[-1]["review_set"] == "supplement" and checks[-1]["source_id"] == extra
    for invalid in ([sampled_ids[0]], ["not-selected"], [extra, extra]):
        with pytest.raises(ValueError, match="supplement"):
            describe(cohort, 83, supplements=invalid)
