"""Inference for counts of selected units converting within five years.

Both entry points use one local NumPy generator initialized with the returned
seed: 20,000 stratified bootstrap replicates, 20,000 within-group permutations,
then 50,000 independent cell-posterior draws per prior. Intervals are 95%.
"""

from math import lcm

import numpy as np


def _is_count_integer(value):
    if isinstance(value, np.integer):
        return value.dtype.kind in ("i", "u")
    return isinstance(value, int) and not isinstance(value, bool)


def _checked_cells(cells, expected):
    if not isinstance(cells, (list, tuple)) or len(cells) != expected:
        raise ValueError(f"expected {expected} era-by-group cells")
    checked = []
    for index, cell in enumerate(cells):
        if not isinstance(cell, (list, tuple)) or len(cell) != 2:
            raise ValueError(f"cell {index} must be a (successes, total) pair")
        if not all(_is_count_integer(v) for v in cell):
            raise ValueError(f"cell {index} counts must be integers")
        successes, total = map(int, cell)
        if total <= 0 or not 0 <= successes <= total:
            raise ValueError(f"cell {index} needs total > 0 and 0 <= successes <= total")
        checked.append([successes, total])
    return checked


def _cell_contrasts(successes, totals, weights):
    eo, lo = successes[:2]
    n_eo, n_lo = totals[:2]
    oncology = lo / n_lo - eo / n_eo
    if len(totals) == 2:
        return {"crude": oncology, "oncology": oncology, "standardized": oncology}
    et, lt = successes[2:]
    n_et, n_lt = totals[2:]
    other = lt / n_lt - et / n_et
    return {
        "crude": (lo + lt) / (n_lo + n_lt) - (eo + et) / (n_eo + n_et),
        "oncology": oncology,
        "other": other,
        "standardized": weights["oncology"] * oncology + weights["other"] * other,
        "interaction": oncology - other,
    }


def _permutation_p(counts, rng):
    """Test exchangeability of era labels within every therapeutic group."""
    groups = list(zip(counts[::2], counts[1::2]))
    denominator = lcm(*(ne * nl for (_, ne), (_, nl) in groups))
    # Multiply the standardized contrast by grand total * denominator.
    # Python-integer scores avoid overflow and count mathematically tied tails.
    null_score = np.zeros(20_000, dtype=object)
    observed_score = 0
    for (se, ne), (sl, nl) in groups:
        n = ne + nl
        s = se + sl
        factor = n * (denominator // (ne * nl))
        # Under the joint null, assign exactly nl of the n units to the late era.
        late = rng.hypergeometric(s, n - s, nl, size=null_score.size).astype(object)
        null_score += factor * (n * late - nl * s)
        observed_score += factor * (ne * sl - nl * se)
    extreme = np.count_nonzero(np.abs(null_score) >= abs(observed_score))
    return (1 + extreme) / (1 + null_score.size)


def _interval(draws):
    return np.quantile(draws, [0.025, 0.975]).tolist()


def _posterior(successes, totals, weights, rng):
    successes = np.asarray(successes)
    failures = totals - successes
    summaries = {}
    for a in (1, 0.5, 2):
        rates = rng.beta(successes + a, failures + a, size=(50_000, len(totals)))
        changes = rates[:, 1::2] - rates[:, ::2]
        standardized = np.sum(changes * list(weights.values()), axis=1)
        summaries[f"Beta({a},{a})"] = {
            "mean": float(standardized.mean()),
            "ci": _interval(standardized),
            "prob_positive": float(np.mean(standardized > 0)),
        }
    return summaries


def _compare_era_cells(cells, seed, groups):
    counts = _checked_cells(cells, 2 * len(groups))
    if not _is_count_integer(seed) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    seed = int(seed)
    successes, totals = zip(*counts)
    grand_total = sum(totals)
    weights = {
        group: (ne + nl) / grand_total
        for group, ne, nl in zip(groups, totals[::2], totals[1::2])
    }
    estimates = _cell_contrasts(successes, totals, weights)
    rng = np.random.default_rng(seed)
    # Resampling n observed binary outcomes with replacement gives Binomial(n, s/n).
    boot = rng.binomial(totals, np.divide(successes, totals), size=(20_000, len(counts)))
    replicates = _cell_contrasts(boot.T, totals, weights)
    return {
        "seed": seed,
        "cells": counts,
        "weights": weights,
        "estimates": {name: float(value) for name, value in estimates.items()},
        "bootstrap_ci": {name: _interval(values) for name, values in replicates.items()},
        "permutation_p": _permutation_p(counts, rng),
        "posterior": _posterior(successes, totals, weights, rng),
    }


def compare_cells(cells: list[tuple[int, int]], seed: int) -> dict:
    """Compare (successes, total) cells: early/late oncology, then early/late other.

    Effects are late minus early proportions. Standardization holds the pooled
    group shares fixed; the interaction subtracts the other change from oncology.
    """
    return _compare_era_cells(cells, seed, ("oncology", "other"))


def compare_single_group(cells: list[tuple[int, int]], seed: int) -> dict:
    """Compare early/late oncology alone; its pooled weight is one."""
    return _compare_era_cells(cells, seed, ("oncology",))
