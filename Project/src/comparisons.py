"""Primary, secondary and sensitivity comparisons for selected approval units."""

import numpy as np
from scipy.stats import fisher_exact
import statsmodels.api as sm
from statsmodels.stats.multitest import multipletests


def _counts(rows, oncology_only=False):
    groups = ("oncology",) if oncology_only else ("oncology", "other")
    if any(r["therapy"] not in groups or r["era"] not in ("early", "late")
           or r["converted5"] not in (0, 1) for r in rows):
        raise ValueError("Invalid group, era or five-year indicator in cohort")
    cells = []
    for group in groups:
        for era in ("early", "late"):
            obs = [r["converted5"] for r in rows if (r["therapy"], r["era"]) == (group, era)]
            cells.append([sum(obs), len(obs)])
    return cells


def secondary_checks(primary):
    cells = _counts(primary)
    if any(n == 0 for _, n in cells):
        raise ValueError("Two eras in both therapeutic groups are required")
    exact = {}
    for i, group in enumerate(("oncology", "other")):
        table = [[y, n-y] for y, n in cells[2*i:2*i+2]]
        exact[group] = {"table": table, "p_raw": float(fisher_exact(table, alternative="two-sided").pvalue)}
    for entry, adjusted in zip(exact.values(), multipletests([v["p_raw"] for v in exact.values()], method="holm")[1]):
        entry["p_holm"] = float(adjusted)
    if any(y in (0, n) for y, n in cells):
        return {"fisher": exact, "glm": {"estimable": False, "reason": "A cell has all or no conversions."}}
    x = np.asarray([[1, int(r["era"] == "late"), int(r["therapy"] == "oncology"),
                     int(r["era"] == "late" and r["therapy"] == "oncology")] for r in primary])
    model = sm.GLM([r["converted5"] for r in primary], x, family=sm.families.Binomial()).fit()
    if not model.converged or not np.isfinite(model.conf_int()).all():
        return {"fisher": exact, "glm": {"estimable": False, "reason": "Nonconvergence or unbounded interval."}}
    names = ("intercept: early other", "late", "oncology", "late x oncology")
    return {"fisher": exact, "glm": {"estimable": True, "log_odds": {
        name: {"estimate": float(est), "ci": list(map(float, ci))}
        for name, est, ci in zip(names, model.params, model.conf_int())}}}


def compare_cohorts(cohorts: dict, seed: int) -> dict:
    from .inference import compare_cells, compare_single_group

    tables, analyses = {}, {}
    variants = {k: cohorts[k] for k in ("primary", "products", "window", "oncology")}
    variants.update({f"tie: {k}": rows for k, rows in cohorts["tie_alternatives"].items()})
    for name, rows in variants.items():
        single = name == "oncology"
        counts = _counts(rows, single)
        tables[name] = counts
        engine = compare_single_group if single else compare_cells
        analyses[name] = engine([tuple(cell) for cell in counts], seed)
    return {"tables": tables, "analyses": analyses, "secondary": secondary_checks(cohorts["primary"])}
