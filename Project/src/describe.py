"""Descriptive summaries and a reproducible worklist for action-document review."""

from collections import Counter
import random

import numpy as np


def describe(cohorts: dict, seed: int) -> dict:
    primary = cohorts["primary"]
    eligible = cohorts["eligible"]
    annual = Counter(int(r["approval_date"][:4]) for r in eligible)
    outcomes = []
    for group in ("oncology", "other"):
        for era in ("early", "late"):
            cell = [r for r in primary if (r["therapy"], r["era"]) == (group, era)]
            counts = Counter(r["five_year_state"] for r in cell)
            outcomes.append({"therapy": group, "era": era, "n": len(cell),
                             **{s: counts[s] for s in ("converted", "withdrawn", "unresolved")}})
    later = Counter(r["status"] for r in primary if r["five_year_state"] == "unresolved")
    timings = {
        "review_months": [(r, r["review_months"]) for r in primary if r["review_months"] is not None],
        "conversion_years": [(r, r["resolution_years"]) for r in primary if r["status"] == "converted"],
        "withdrawal_years": [(r, r["resolution_years"]) for r in primary if r["status"] == "withdrawn"],
    }
    durations, outliers = {}, []
    for name, pairs in timings.items():
        if not pairs:
            durations[name] = {"n": 0, "min": None, "median": None, "max": None, "upper_fence": None}
            continue
        values = [value for _, value in pairs]
        q1, median, q3 = map(float, np.quantile(values, [0.25, 0.5, 0.75]))
        fence = q3 + 1.5 * (q3 - q1)
        durations[name] = {"n": len(pairs), "min": min(values), "median": median,
                           "max": max(values), "upper_fence": fence}
        outliers.extend({"measure": name, "value": v, "upper_fence": fence, "source_id": r["source_id"],
                         "page": r["page"], "brand": r["brand"], "approval_date": r["approval_date"],
                         "event_date": r["event_date"]} for r, v in pairs if v > fence)
    return {"annual": [{"year": year, "n": annual[year]} for year in range(2000, 2021)],
            "outcomes": outcomes, "subsequent": {s: later[s] for s in ("converted", "withdrawn", "ongoing")},
            "durations": durations, "outliers": outliers, "checklist": _checklist(primary, eligible, seed)}


def _checklist(primary, eligible, seed):
    rng = random.Random(seed)
    chosen, alternatives = [], {}
    key = lambda r: " ".join(r["ingredient"].casefold().split())
    for r in primary:
        peers = [x for x in eligible if key(x) == key(r) and x["approval_date"] == r["approval_date"]
                 and x["source_id"] != r["source_id"]]
        alternatives[r["source_id"]] = "; ".join(sorted(x["source_id"] for x in peers))
        if key(r) in {"brentuximab vedotin", "ciprofloxacin"} and any(
                x["five_year_state"] != r["five_year_state"] for x in peers):
            chosen.append(r)
    order = sorted(primary, key=lambda x: x["source_id"])
    rng.shuffle(order)
    groups = sorted({(r["era"], r["therapy"]) for r in primary})
    while len(chosen) < min(10, len(primary)):
        available = [r for r in order if r not in chosen]
        represented = Counter((r["era"], r["therapy"]) for r in chosen)
        group = min((g for g in groups if any((r["era"], r["therapy"]) == g for r in available)),
                    key=lambda g: represented[g])
        chosen.append(next(r for r in available if (r["era"], r["therapy"]) == group))
    fields = ("source_id", "page", "era", "therapy", "application", "brand", "ingredient", "indication",
              "approval_date", "status", "event_date", "five_year_state")
    return [{**{k: r[k] for k in fields}, "alternative_source_ids": alternatives[r["source_id"]],
             "action_document_url": "", "verification_status": "pending", "review_note": ""} for r in chosen]


def eda_figures(summary: dict, primary: list[dict]):
    from matplotlib.figure import Figure

    fig1 = Figure(figsize=(8, 3.3), layout="constrained")
    ax = fig1.subplots()
    ax.bar([r["year"] for r in summary["annual"]], [r["n"] for r in summary["annual"]], color="#32648b")
    ax.set(title="All eligible approval records before ingredient selection",
           xlabel="Accelerated approval year", ylabel="Records", xticks=range(2000, 2021, 2))
    fig2 = Figure(figsize=(8, 3.4), layout="constrained")
    ax = fig2.subplots()
    bottom = np.zeros(4)
    for label, color in zip(("converted", "withdrawn", "unresolved"), ("#297a70", "#b65f39", "#bbc6cf")):
        n = np.asarray([r[label] for r in summary["outcomes"]])
        total = np.asarray([r["n"] for r in summary["outcomes"]])
        heights = np.divide(100.0*n, total, out=np.zeros(4), where=total > 0)
        bars = ax.barh(range(4), heights, left=bottom, color=color, label=label.capitalize())
        ax.bar_label(bars, labels=[str(x) if x else "" for x in n], label_type="center", fontsize=9)
        bottom += heights
    labels = [f"{r['therapy'].title()}, {r['era']}" for r in summary["outcomes"]]
    ax.set(yticks=range(4), yticklabels=labels, xlim=(0, 100), xlabel="Percent of selected units (labels are counts)",
           title="Recorded outcomes at the fifth anniversary")
    ax.invert_yaxis()
    ax.legend(ncols=3, loc="upper center", bbox_to_anchor=(0.5, -0.22), frameon=False)
    fig3 = Figure(figsize=(8, 3.5), layout="constrained")
    left, right = fig3.subplots(1, 2)
    left.boxplot([r["review_months"] for r in primary if r["review_months"] is not None],
                 tick_labels=["All selected units"])
    left.set(title="FDA-reported time to approval", ylabel="Months")
    right.boxplot([[r["resolution_years"] for r in primary if r["status"] == s]
                   for s in ("converted", "withdrawn")], tick_labels=["Converted", "Withdrawn"])
    right.set(title="Time to a recorded resolution", ylabel="Years (resolved units only)")
    return {"annual_approvals": fig1, "five_year_outcomes": fig2, "resolution_intervals": fig3}
