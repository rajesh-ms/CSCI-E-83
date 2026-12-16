import json

import pytest

from src.inference import compare_cells, compare_single_group


def test_opposing_changes_are_late_minus_early_on_the_probability_scale():
    cells = [(1, 4), (3, 4), (3, 4), (1, 4)]
    result = compare_cells(cells, seed=83)

    assert result["cells"] == [[1, 4], [3, 4], [3, 4], [1, 4]]
    assert result["weights"] == {"oncology": 0.5, "other": 0.5}
    assert result["estimates"] == pytest.approx({
        "crude": 0, "oncology": 0.5, "other": -0.5,
        "standardized": 0, "interaction": 1,
    })


@pytest.mark.parametrize("cells", [
    [], [(1, 2)] * 3, [(1, 2)] * 5,
    *[[(1, 2)] * 3 + [bad_cell] for bad_cell in (
        (), (1,), (1, 2, 3), (0, 0), (0, -1), (-1, 2), (3, 2),
        (0.5, 2), (1, 2.0), ("1", 2), (True, 2), (1, False), (1, None),
    )],
])
def test_missing_or_invalid_counts_are_rejected(cells):
    with pytest.raises(ValueError, match="cell"):
        compare_cells(cells, seed=83)


def test_bootstrap_percentiles_use_fixed_pooled_weights_and_observed_cell_sizes():
    result = compare_cells([(2, 2), (4, 8), (0, 3), (2, 2)], seed=173)
    assert result["weights"] == pytest.approx({"oncology": 2/3, "other": 1/3})
    assert result["estimates"]["crude"] == pytest.approx(0.2)
    assert result["estimates"]["standardized"] == pytest.approx(0)

    # Only late oncology varies: Binomial(8, 1/2) has 95% endpoints 1 and 7.
    expected = {
        "crude": [-0.1, 0.5], "oncology": [-7/8, -1/8], "other": [1, 1],
        "standardized": [-1/4, 1/4], "interaction": [-15/8, -9/8],
    }
    assert result["bootstrap_ci"].keys() == expected.keys()
    for name, endpoints in expected.items():
        assert result["bootstrap_ci"][name] == pytest.approx(endpoints)


def test_permutation_matches_enumerated_within_group_two_sided_null():
    # 10 oncology labelings x 3 other labelings. Six have the observed
    # contrast (-23/48), one has -1, and six have +29/48 in the opposite tail.
    result = compare_cells([(1, 2), (1, 3), (1, 1), (0, 2)], seed=812)
    assert result["estimates"]["standardized"] == pytest.approx(-23/48)
    assert result["permutation_p"] == pytest.approx(13/30, abs=0.015)


def test_permutation_includes_ties_even_when_binary_fractions_round_differently():
    # Complementing the outcomes changes 3/5 - 1/3 to 2/5 - 2/3.
    # Both absolute changes equal 4/15, the smallest possible under this null.
    result = compare_cells([(1, 3), (3, 5), (0, 1), (0, 1)], seed=42)
    assert result["permutation_p"] == 1


def test_extreme_degenerate_cells_get_plus_one_floor_and_point_bootstrap_intervals():
    result = compare_cells([(0, 40), (40, 40), (0, 40), (40, 40)], seed=47)
    assert result["permutation_p"] == 1 / 20_001
    for name, estimate in result["estimates"].items():
        assert result["bootstrap_ci"][name] == [estimate, estimate]


def test_posterior_means_match_closed_form_on_asymmetric_cells():
    result = compare_cells([(1, 2), (4, 6), (2, 3), (0, 1)], seed=103)
    # Weight the differences of Beta posterior means (s+a)/(n+2a) by 2/3, 1/3.
    expected = {"Beta(1,1)": -1/180, "Beta(0.5,0.5)": -5/168, "Beta(2,2)": 1/105}
    assert result["posterior"].keys() == expected.keys()
    for prior, mean in expected.items():
        summary = result["posterior"][prior]
        assert summary.keys() == {"mean", "ci", "prob_positive"}
        assert summary["mean"] == pytest.approx(mean, abs=0.005)
        lo, hi = summary["ci"]
        assert -1 <= lo < mean < hi <= 1
        assert 0 < summary["prob_positive"] < 1


def test_oncology_only_uses_two_cells_and_a_unit_weight():
    result = compare_single_group([(0, 1), (1, 1)], seed=132)
    assert result["cells"] == [[0, 1], [1, 1]]
    assert result["weights"] == {"oncology": 1.0}
    assert result["estimates"] == {"crude": 1, "oncology": 1, "standardized": 1}
    assert result["bootstrap_ci"] == {k: [1, 1] for k in result["estimates"]}
    assert result["permutation_p"] == 1  # Two labelings, |change| = 1 for both.
    expected = {"Beta(1,1)": 1/3, "Beta(0.5,0.5)": 1/2, "Beta(2,2)": 1/5}
    assert result["posterior"].keys() == expected.keys()
    for prior, mean in expected.items():
        assert result["posterior"][prior]["mean"] == pytest.approx(mean, abs=0.006)

    # Uniform prior: late and (1 - early) are independent Beta(2,1).
    # Integrating their densities (2x) gives exact probabilities in both tails.
    uniform = result["posterior"]["Beta(1,1)"]
    assert uniform["prob_positive"] == pytest.approx(5/6, abs=0.008)
    lo, hi = uniform["ci"]
    assert (1 + lo)**4 / 6 == pytest.approx(0.025, abs=0.003)
    r = 1 - hi
    assert 2*r**2 - 4*r**3/3 + r**4/6 == pytest.approx(0.025, abs=0.003)


@pytest.mark.parametrize("cells", [[(1, 2)] * 4, [(1, 2)], [(0, 0), (1, 2)]])
def test_oncology_only_requires_exactly_two_nonempty_cells(cells):
    with pytest.raises(ValueError, match="cell"):
        compare_single_group(cells, seed=83)


@pytest.mark.parametrize(("compare", "cells"), [
    (compare_cells, [(1, 2), (4, 6), (2, 3), (0, 1)]),
    (compare_single_group, [(1, 2), (4, 6)]),
])
def test_report_json_records_the_seed_and_reproduces_the_simulations(compare, cells):
    result = compare(cells, seed=83)
    assert result.keys() == {
        "seed", "cells", "weights", "estimates", "bootstrap_ci", "permutation_p", "posterior",
    }
    assert result["seed"] == 83
    decoded = json.loads(json.dumps(result, allow_nan=False))
    assert compare(cells, seed=decoded["seed"]) == decoded
    assert compare(cells, seed=84)["posterior"] != decoded["posterior"]


@pytest.mark.parametrize("seed", [None, True, 3.5, -1])
def test_seed_must_be_a_nonnegative_integer(seed):
    with pytest.raises(ValueError, match="seed"):
        compare_cells([(1, 2)] * 4, seed=seed)
