import pytest


def _sample():
    rows = []
    for (group, era), successes in zip(
        [("oncology", "early"), ("oncology", "late"), ("other", "early"), ("other", "late")],
        [1, 4, 0, 5],
    ):
        rows.extend({"therapy": group, "era": era, "converted5": int(i < successes)}
                    for i in range(5))
    return rows


def test_fisher_holm_and_glm_separation_are_reported_on_same_binary_tables():
    from src.comparisons import secondary_checks

    checks = secondary_checks(_sample())
    assert checks["fisher"]["other"]["p_holm"] == pytest.approx(2/126)
    assert checks["fisher"]["oncology"]["p_holm"] == pytest.approx(52/252)
    assert checks["glm"]["estimable"] is False


def test_compare_common_and_group_specific_era_effects_on_identical_bernoulli_rows():
    from src.comparisons import secondary_checks

    rows = []
    for group, era, yes, n in (("oncology", "early", 9, 23), ("oncology", "late", 32, 58),
                               ("other", "early", 14, 18), ("other", "late", 2, 16)):
        rows.extend({"therapy": group, "era": era, "converted5": int(i < yes)} for i in range(n))
    # The additive fit matches both margins with 13.549 fitted early oncology events.
    # The interaction fit reproduces the four cell counts; AIC penalizes its extra coefficient.
    fit = secondary_checks(rows)["glm"]
    assert fit["aic"] == pytest.approx({"additive": 163.949733, "interaction": 149.698426})
    assert fit["log_odds"]["late x oncology"]["estimate"] == pytest.approx(3.848145)


def test_oncology_only_contrast_uses_its_own_two_eras():
    from src.comparisons import compare_cohorts

    rows = _sample()
    result = compare_cohorts({
        "primary": rows, "products": rows, "window": rows,
        "oncology": [r for r in rows if r["therapy"] == "oncology"], "tie_alternatives": {},
    }, 17)
    assert result["analyses"]["oncology"]["estimates"]["standardized"] == pytest.approx(0.6)
    assert result["tables"]["oncology"] == [[1, 5], [4, 5]]
