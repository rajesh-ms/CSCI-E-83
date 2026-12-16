import json
from pathlib import Path

import pytest


AS_OF = "2026-09-30"


def record(ref, **changes):
    row = {
        "source_id": ref, "page": 1, "application": "NDA 123456",
        "brand": f"Brand {ref}", "ingredient": f"Ingredient {ref}",
        "indication": "Treatment of HIV infection", "applicant": "Applicant",
        "received_date": "2011-06-01", "approval_date": "2012-02-29",
        "event_date": None, "status": "ongoing", "review_months": 9.0,
    }
    return {**row, **changes}


def test_fifth_anniversary_and_eventual_status_are_different_endpoints():
    from src.cohorts import build_cohorts

    rows = [
        record("a", status="converted", event_date="2017-02-28"),
        record("b", status="converted", event_date="2017-03-01"),
        record("c", status="withdrawn", event_date="2017-02-28"),
        record("d", status="withdrawn", event_date="2017-03-01"),
        record("e"),
    ]
    selected = build_cohorts(rows, AS_OF)["eligible"]
    assert {r["source_id"]: (r["five_year_state"], r["converted5"])
            for r in selected} == {
        "a": ("converted", 1), "b": ("unresolved", 0), "c": ("withdrawn", 0),
        "d": ("unresolved", 0), "e": ("unresolved", 0),
    }
    by_ref = {r["source_id"]: r for r in selected}
    assert by_ref["b"]["status"] == "converted"
    assert by_ref["b"]["resolution_years"] == pytest.approx(1827 / 365.25)
    assert by_ref["e"]["resolution_years"] is None


def test_approval_window_era_and_full_followup_apply_even_to_early_events():
    from src.cohorts import build_cohorts

    rows = [
        record("before", approval_date="1999-12-31"),
        record("first", approval_date="2000-01-01"),
        record("early", approval_date="2009-12-31"),
        record("late", approval_date="2010-01-01"),
        record("anniversary", approval_date="2020-12-30"),
        record("short", approval_date="2020-12-31", status="converted",
               event_date="2021-01-01"),
        record("after", approval_date="2021-01-01"),
    ]
    assert {r["source_id"]: r["era"] for r in
            build_cohorts(rows, "2025-12-30")["eligible"]} == {
        "first": "early", "early": "early", "late": "late", "anniversary": "late",
    }


@pytest.mark.parametrize(("status", "event"), [
    ("converted", None), ("withdrawn", None), ("ongoing", "2013-01-01"),
    ("unknown", None), ("converted", "2010-01-01"), ("converted", "2027-01-01"),
])
def test_invalid_action_is_not_a_five_year_outcome(status, event):
    from src.cohorts import build_cohorts

    with pytest.raises(ValueError, match="bad-row"):
        build_cohorts([record("bad-row", status=status, event_date=event)], AS_OF)


@pytest.mark.parametrize(("indication", "group", "evidence"), [
    # OFORTA's printed misspelling (p14); the corroborating acronym matters.
    ("B CELL CHRONIC LYMPHOCYTIC LEUEMIA (CLL)", "oncology", "CLL"),
    ("newly diagnosed Philadelphia positive CML", "oncology", "CML"),
    ("metastatic SCLC after platinum-based chemotherapy", "oncology", "SCLC"),
    ("advanced cholangiocarcinoma", "oncology", "cholangiocarcinoma"),
    ("HIV-negative patients with Kaposi’s sarcoma", "oncology", "sarcoma"),
    ("TSC with renal angiomyolipoma", "oncology", "angiomyolipoma"),
    ("tuberous sclerosis associated SEGA", "oncology", "SEGA"),
    ("adjuvant treatment following resection of gastrointestinal stromal tumors",
     "oncology", "gastrointestinal stromal tumors"),
    ("high-risk neuroblastoma", "oncology", "neuroblastoma"),
    ("transfusional iron overload due to thalassemia", "other", "iron overload"),
    ("stimulation of follicular development", "other", "follicular development"),
    ("HIV infection in people with a history of breast cancer", "other", "HIV"),
    ("HIV infection in patients without breast cancer", "other", "HIV"),
    ("HIV infection with a history of active breast cancer", "other", "HIV"),
    ("History of cancer; treatment of active lymphoma", "oncology", "lymphoma"),
    ("Treatment of pulmonary arterial hypertension with a tumor necrosis factor inhibitor",
     "other", "pulmonary arterial hypertension"),
    ("Fabry disease in all patients", "other", "Fabry disease"),
])
def test_therapy_uses_the_indication_and_quotes_evidence(indication, group, evidence):
    from src.cohorts import build_cohorts

    # Brand and ingredient must not override the approved use.
    row = record("p14", brand="Tumor Drug", ingredient="Cancer", indication=indication)
    tagged, = build_cohorts([row], AS_OF)["eligible"]
    assert tagged["indication"] == indication
    assert tagged["therapy"] == group
    assert evidence in tagged["therapy_evidence"]


def test_each_cohort_filters_before_selecting_its_earliest_unit():
    from src.cohorts import build_cohorts

    def dose(ref, day, ingredient="Alpha Salt", brand="Shared", **kw):
        return record(ref, received_date=day, approval_date=day,
                      ingredient=ingredient, brand=brand, **kw)

    rows = [
        dose("pre", "1999-12-31"),
        dose("prior", "2000-01-01", raw_cells=["as printed"]),
        dose("inwindow", "2001-01-01", "  ALPHA\nSalt ", " SHARED "),
        dose("onc", "2002-01-01", indication="treatment of CLL", brand="New brand"),
        dose("base", "2004-01-01", "Alpha", "Shared"),
        dose("combo", "2005-01-01", "Alpha Salt / Beta", None),
        dose("suffix", "2006-01-01", "Alpha Salt-abcd", "N/A 1"),
        dose("again", "2007-01-01", "Alpha Salt-abcd", ""),
    ]
    before = json.dumps(rows)
    cohorts = build_cohorts(rows, AS_OF)
    assert json.dumps(rows) == before
    expected = {
        "eligible": {"prior", "inwindow", "onc", "base", "combo", "suffix", "again"},
        "primary": {"prior", "base", "combo", "suffix"},
        "products": {"prior", "onc", "combo", "suffix"},
        "window": {"inwindow", "base", "combo", "suffix"},
        "oncology": {"onc"},
    }
    for name, ids in expected.items():
        assert {r["source_id"] for r in cohorts[name]} == ids
        assert len(cohorts[name]) == len(ids)
    prior, = [r for r in cohorts["primary"] if r["source_id"] == "prior"]
    assert prior.items() >= rows[1].items()
    assert json.loads(json.dumps(cohorts, allow_nan=False)) == cohorts


@pytest.mark.parametrize("changes", [
    {"ingredient": " \n"}, {"indication": ""}, {"status": "converted", "event_date": ""},
])
def test_missing_identity_indication_or_resolved_date_requires_review(changes):
    from src.cohorts import build_cohorts

    with pytest.raises(ValueError, match="bad-row"):
        build_cohorts([record("bad-row", **changes)], AS_OF)


def test_product_identity_separates_named_brands_not_printed_dosage_forms():
    from src.cohorts import build_cohorts

    rows = [
        record("a", brand="VITRAKVI (CAPSULES)", approval_date="2010-03-03"),
        record("b", brand="Vitrakvi (oral solution)"),
        record("c", brand="JADENU"),
        record("d", brand="JADENU SPRINKLE"),
    ]
    products = build_cohorts(rows, AS_OF)["products"]
    assert {r["brand"] for r in products} == {"VITRAKVI (CAPSULES)", "JADENU", "JADENU SPRINKLE"}


def test_ties_use_text_then_application_and_expose_any_residual_ambiguity():
    from src.cohorts import build_cohorts

    rows = [
        record("a", ingredient="Alpha", indication="Z", application="NDA 100001"),
        record("b", ingredient="Alpha", indication="A", application="NDA 200002"),
        record("d", ingredient="Alpha", indication="a\n", application="NDA 200001",
               status="withdrawn", event_date="2013-01-01"),
        record("c", ingredient="Alpha", indication=" A", application="NDA 200001"),
    ]
    c = build_cohorts(rows, AS_OF)
    assert c == build_cohorts(rows[::-1], AS_OF)
    assert [r["source_id"] for r in c["primary"]] == ["c"]
    tie, = [t for t in c["ties"] if t["cohort"] == "primary"]
    assert tie["selected_source_id"] == "c"
    assert tie["candidate_source_ids"] == ["c", "d", "b", "a"]
    assert tie["ambiguous_source_ids"] == [["c", "d"]]
    changed = [dict(r, status="converted", event_date="2014-06-05") if r["source_id"] == "c"
               else r for r in rows]
    assert build_cohorts(changed, AS_OF)["primary"][0]["source_id"] == "c"


def test_tie_alternatives_vary_state_or_therapy_individually_and_jointly():
    from src.cohorts import build_cohorts

    rows = [
        record("a0", ingredient="A", indication="A: HIV"),
        record("a1", ingredient="A", indication="B: HIV",
               status="withdrawn", event_date="2013-01-01"),
        record("a2", ingredient="A", indication="C: HIV",
               status="withdrawn", event_date="2015-04-04"),
        record("b0", ingredient="B", indication="A: CLL"),
        record("b1", ingredient="B", indication="B: HIV"),
        record("c0", ingredient="C"),
        record("c1", ingredient="C", approval_date="2013-01-01", indication="for SEGA"),
    ]
    c = build_cohorts(rows, AS_OF)
    assert set(c) == {"eligible", "primary", "products", "window", "oncology", "ties", "tie_alternatives"}
    assert len(c["tie_alternatives"]) == 3
    assert {tuple(r["source_id"] for r in scenario) for scenario in c["tie_alternatives"].values()} == {
        ("a1", "b0", "c0"), ("a0", "b1", "c0"), ("a1", "b1", "c0"),
    }


def test_source_reference_collision_cannot_silently_depend_on_input_order():
    from src.cohorts import build_cohorts

    with pytest.raises(ValueError, match="p10-r01"):
        build_cohorts([record("p10-r01"), record("p10-r01", status="converted",
                                                  event_date="2014-11-02")], AS_OF)


def test_eligible_clinical_codes_match_independent_read_of_september_pdf():
    from src.cohorts import build_cohorts
    from src.source import audit_source

    # Independently read from the printed indication column, not generated
    # from the classifier, the names, the selected units or the status column.
    # Rows are in 1-based data-row order on each page; all remaining eligible
    # rows target malignancies or the specified tumor-related indications.
    other_by_page = {
        6: (16, 17), 7: (7, 8), 8: (20, 21), 9: (4,), 10: (2, 5),
        11: (1, 4, 5), 12: (2, 4, 8, 13, 16, 17, 18), 13: (9, 15, 17, 18),
        14: (5, 10, 20, 22), 15: (1, 2, 4, 6, 7, 11, 15, 17, 20, 21, 22, 23, 24),
        16: (1, 3, 9, 10, 14, 17, 20, 21, 22, 23, 24, 25, 26), 17: (1,),
    }
    source = Path(__file__).resolve().parents[1] / "data" / "source"
    manifest = json.loads((source / "cder_aa_2026-09-30.manifest.json").read_bytes())
    audited = audit_source((source / manifest["file"]).read_bytes(), manifest)
    rows = build_cohorts(audited["records"], manifest["report_as_of"])["eligible"]
    assert len(rows) == 213
    assert {r["source_id"] for r in rows if r["therapy"] == "other"} == {
        f"p{p:02}-r{n:02}" for p, numbers in other_by_page.items() for n in numbers
    }
    for r in rows:
        # Every eligible code has positive text evidence, not just a default.
        quote = r["therapy_evidence"].removeprefix("Indication term: ")
        assert quote and quote in r["indication"], r["source_id"]
