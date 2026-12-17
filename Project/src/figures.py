"""Static figures and their text alternatives, drawn from the same report data."""

import numpy as np
from matplotlib.figure import Figure

from .comparisons import cohort_label


BLUE, TEAL, ORANGE, PALE = "#21496c", "#006c65", "#a43e16", "#d2dfe8"
ERAS = {"early": "2000-2009", "late": "2010-2020"}


def _panel(title, height, grid="x"):
    figure = Figure(figsize=(8.7, height), layout="constrained")
    ax = figure.subplots()
    ax.set_title(title, loc="left", color=BLUE, weight="bold", pad=12)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0, pad=7)
    ax.set_axisbelow(True)
    ax.grid(axis=grid, color="#e2e8ec", linewidth=0.8)
    return figure, ax


def _annual(annual):
    fig, ax = _panel("Approval records and first eligible uses by year", 3.4, "y")
    years = np.array([r["year"] for r in annual])
    peak = max(annual, key=lambda r: r["n"])
    for key, offset, color, label in (("n", -0.19, BLUE, "Eligible records"),
                                      ("selected", 0.19, ORANGE, "Selected uses")):
        ax.bar(years + offset, [r[key] for r in annual], width=0.37, color=color, label=label)
        ax.text(peak["year"] + offset, peak[key] + 1, str(peak[key]), ha="center", color=color)
    ax.set(xticks=years[::2], ylabel="Number of records", ylim=(0, peak["n"] * 1.15))
    ax.legend(loc="upper left", frameon=False)
    return fig, (f"Annual volumes peaked in {peak['year']}: {peak['n']} eligible records and "
                 f"{peak['selected']} first eligible uses, one per established name.")


def _shares(title, rows, labels, groups):
    """Use a common baseline for the comparison of interest; label counts directly."""
    fig, ax = _panel(title, 1.6 + 0.53 * len(rows))
    bottom = np.zeros(len(rows))
    descriptions = []
    for key, label, color in groups:
        counts = np.array([row[key] for row in rows])
        widths = 100 * counts / np.array([row["n"] for row in rows])
        bars = ax.barh(labels, widths, left=bottom, color=color, label=label, height=0.77)
        ax.bar_label(bars, labels=[str(n) if n else "" for n in counts], label_type="center",
                     color=BLUE if color == PALE else "white", weight="bold")
        bottom += widths
    ax.invert_yaxis()
    ax.set(xlim=(0, 100), xlabel="Share of selected uses (%)  /  Numbers in bars are counts")
    ax.legend(ncols=len(groups), loc="upper center", bbox_to_anchor=(0.5, -0.31), frameon=False)
    for name, row in zip(labels, rows):
        descriptions.append(name + ": " + ", ".join(f"{row[k]} {label.lower()}" for k, label, _ in groups))
    return fig, title + ". " + "; ".join(descriptions) + "."


def _diseases(mix):
    fig, ax = _panel("Conditions represented outside oncology", 4.7)
    names = list(dict.fromkeys(r["condition"] for r in mix))
    sizes = {(r["condition"], r["era"]): r["n"] for r in mix}
    for era, offset, color in (("early", -0.19, BLUE), ("late", 0.19, ORANGE)):
        counts = [sizes[name, era] for name in names]
        y = np.arange(len(names)) + offset
        bars = ax.barh(y, counts, height=0.33, color=color, label=ERAS[era])
        ax.bar_label(bars, padding=4, fontsize=9, color=color)
    ax.set(yticks=np.arange(len(names)), yticklabels=names, xlabel="Selected uses (counts)",
           xlim=(0, max(sizes.values()) + 1))
    ax.invert_yaxis()
    ax.legend(ncols=2, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.16))
    alt = "; ".join(f"{name}: {sizes[name, 'early']} and {sizes[name, 'late']}" for name in names)
    return fig, "Non-oncology counts, early and late eras respectively. " + alt + "."


def _timing(primary, durations):
    fig = Figure(figsize=(8.7, 3.8), layout="constrained")
    left, right = fig.subplots(1, 2)
    for ax in (left, right):
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#e2e8ec")
        ax.spines[["top", "right"]].set_visible(False)
    style = dict(patch_artist=True, boxprops={"facecolor": PALE, "edgecolor": BLUE},
                 medianprops={"color": ORANGE, "linewidth": 2}, flierprops={"markeredgecolor": TEAL})
    left.boxplot([r["review_months"] for r in primary if r["review_months"] is not None],
                 tick_labels=["All selected uses"], **style)
    left.set(title="FDA review before approval", ylabel="Months")
    right.boxplot([[r["resolution_years"] for r in primary if r["status"] == s]
                   for s in ("converted", "withdrawn")], tick_labels=["Converted", "Withdrawn"], **style)
    right.set(title="From approval to a decision", ylabel="Years (resolved uses only)")
    return fig, (f"Boxplots: median FDA review {durations['review_months']['median']:.1f} months. "
                 f"Among resolved uses, median times were {durations['conversion_years']['median']:.2f} "
                 f"years to conversion and {durations['withdrawal_years']['median']:.2f} to withdrawal.")


def _intervals(title, rows):
    """Each row is (label, estimate, interval, posterior), in units of probability."""
    fig, ax = _panel(title, 1.45 + 0.44 * len(rows))
    ax.axvline(0, color="#394856", linestyle="--", linewidth=1.2)
    alt = []
    for i, (label, estimate, interval, posterior) in enumerate(rows):
        color, marker = (ORANGE, "D") if posterior else (BLUE, "o")
        lo, hi = np.multiply(interval, 100)
        ax.hlines(i, lo, hi, color=color, linewidth=2.2)
        ax.plot(100 * estimate, i, marker, color=color, markersize=7)
        # Keep estimates outside the plotting area so labels cannot cover an interval.
        ax.text(1.02, i, f"{estimate*100:+.1f}", transform=ax.get_yaxis_transform(),
                color=color, va="center", weight="bold")
        alt.append(f"{label}: {estimate*100:+.1f} ({lo:+.1f} to {hi:+.1f})")
    ax.set(yticks=range(len(rows)), yticklabels=[r[0] for r in rows],
           ylim=(len(rows)-0.5, -0.5), xlabel="Later minus earlier (percentage points)")
    return fig, title + ". Percentage points, estimates and 95% intervals: " + "; ".join(alt) + "."


def report_figures(summary, primary, results):
    """Keep the narrower oncology-only question separate from both-group sensitivity estimates."""
    outcomes = summary["outcomes"]
    era_rows = []
    for era in ERAS:
        row = {r["therapy"]: r["n"] for r in outcomes if r["era"] == era}
        era_rows.append({**row, "n": sum(row.values())})
    changes = results["analyses"]["primary"]
    contrasts = [(name.title(), changes["estimates"][name], changes["bootstrap_ci"][name], False)
                 for name in ("oncology", "other", "crude", "standardized")]
    contrasts.extend((f"Bayes: {prior}", p["mean"], p["ci"], True)
                     for prior, p in changes["posterior"].items())
    sensitivity = [(cohort_label(name), a["estimates"]["standardized"],
                    a["bootstrap_ci"]["standardized"], False)
                   for name, a in results["analyses"].items() if name != "oncology"]
    return {
        "annual_approvals": _annual(summary["annual"]),
        "therapy_mix": _shares("Therapeutic mix by era", era_rows, list(ERAS.values()),
                               [("oncology", "Oncology", BLUE), ("other", "Other", PALE)]),
        "other_mix": _diseases(summary["other_mix"]),
        "five_year_outcomes": _shares(
            "Regulatory status on the fifth anniversary", outcomes,
            [f"{r['therapy'].title()}, {ERAS[r['era']]}" for r in outcomes],
            [("converted", "Converted", TEAL), ("withdrawn", "Withdrawn", ORANGE),
             ("unresolved", "Unresolved", PALE)]),
        "resolution_intervals": _timing(primary, summary["durations"]),
        "uncertainty": _intervals("Conversion changes and 95% intervals", contrasts),
        "sensitivity": _intervals("Record selection: changes and 95% bootstrap intervals", sensitivity),
    }
