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


def test_oncology_only_contrast_uses_its_own_two_eras():
    from src.comparisons import compare_cohorts

    rows = _sample()
    result = compare_cohorts({
        "primary": rows, "products": rows, "window": rows,
        "oncology": [r for r in rows if r["therapy"] == "oncology"], "tie_alternatives": {},
    }, 17)
    assert result["analyses"]["oncology"]["estimates"]["standardized"] == pytest.approx(0.6)
    assert result["tables"]["oncology"] == [[1, 5], [4, 5]]
