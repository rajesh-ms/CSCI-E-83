"""Analysis assembly and reader-facing text for the September report."""

from collections import Counter


def merge_reviews(checklist, reviews):
    """Apply human annotations; never count a blank or unlinked review as verified."""
    from urllib.parse import urlparse

    by_id = {r["source_id"]: r for r in reviews}
    if len(by_id) != len(reviews) or set(by_id) - {r["source_id"] for r in checklist}:
        raise ValueError("Duplicate or unknown checklist source ID")
    merged = []
    for row in checklist:
        row = dict(row)
        if row["source_id"] in by_id:
            review = by_id[row["source_id"]]
            state = review["verification_status"].strip().lower()
            url = review["action_document_url"].strip()
            note = review["review_note"].strip()
            parsed = urlparse(url)
            host = parsed.hostname or ""
            official = any(host == h or host.endswith("." + h) for h in ("fda.gov", "federalregister.gov", "govinfo.gov"))
            if state not in {"pending", "verified", "discrepancy"}:
                raise ValueError("Unknown verification status: " + state)
            if state != "pending" and (parsed.scheme != "https" or not official or not parsed.path.strip("/") or not note):
                raise ValueError("Completed checks require an official action-document URL and a review note")
            if state != "pending":
                mismatched = [key for key in ("application", "ingredient", "indication", "approval_date")
                              if not review.get(key) or review[key] != row[key]]
                if mismatched:
                    raise ValueError(f"{row['source_id']}: review identity differs: {', '.join(mismatched)}")
            row.update(verification_status=state, action_document_url=url, review_note=note)
        merged.append(row)
    return merged


def run_analysis(pdf_bytes, manifest, reviews, seed):
    from .source import audit_source
    from .cohorts import build_cohorts
    from .describe import describe
    from .comparisons import compare_cohorts

    source = audit_source(pdf_bytes, manifest)
    cohorts = build_cohorts(source["records"], manifest["report_as_of"])
    eda = describe(cohorts, seed)
    eda["checklist"] = merge_reviews(eda["checklist"], reviews)
    verification = Counter(r["verification_status"] for r in eda["checklist"])
    comparison = compare_cohorts(cohorts, seed)
    result = {
        "source": manifest, "seed": seed, "audit": source["audit"],
        "n_valid": len(source["records"]), "n_excluded": len(source["exclusions"]),
        "n_duplicates": len(source["duplicates"]), "n_eligible": len(cohorts["eligible"]),
        "n_primary": len(cohorts["primary"]), "outcomes": eda["outcomes"],
        "subsequent": eda["subsequent"], "durations": eda["durations"],
        "verification": {"sampled": len(eda["checklist"]), **{s: verification[s]
                         for s in ("verified", "discrepancy", "pending")}}, **comparison,
    }
    return source, cohorts, eda, result


def _pp(x):
    return f"{100*x:+.1f}"


def _interval(pair):
    return f"{_pp(pair[0])} to {_pp(pair[1])}"


def _md_table(headers, rows):
    def cell(x):
        return str(x).replace("|", r"\|").replace("\n", " ")
    return "\n".join("| " + " | ".join(cell(v) for v in values) + " |"
                     for values in (headers, ["---"]*len(headers), *rows))


def report_text(result, eda):
    """Each returned section is displayed where it belongs in the notebook."""
    primary = result["analyses"]["primary"]
    est, cis, cell = primary["estimates"], primary["bootstrap_ci"], result["outcomes"]
    n = result["n_primary"]
    totals = {s: sum(r[s] for r in cell) for s in ("converted", "withdrawn", "unresolved")}
    later = result["subsequent"]
    ng = sum(r["n"] for r in cell if r["therapy"] == "oncology")
    late_other = next(r for r in cell if (r["therapy"], r["era"]) == ("other", "late"))
    posterior = primary["posterior"]
    uniform = posterior["Beta(1,1)"]
    zone = "includes zero" if cis["standardized"][0] <= 0 <= cis["standardized"][1] else "excludes zero"
    intro = (
        f"Of the **{n} selected ingredients or combinations**, {totals['converted']} had an approved use that "
        f"converted to traditional approval within five years. The FDA recorded {totals['withdrawn']} withdrawals. "
        f"The remaining {totals['unresolved']} uses were unresolved at five years. By September 2026, "
        f"{later['converted']} of those had converted, {later['withdrawn']} had been withdrawn and "
        f"{later['ongoing']} were still awaiting a decision.\n\n"
        f"The two groups moved in opposite directions. The five-year conversion rate changed by "
        f"{_pp(est['oncology'])} percentage points in oncology and {_pp(est['other'])} points elsewhere. "
        f"Only {late_other['converted']} of {late_other['n']} later non-oncology approvals converted within five years.\n\n"
        f"With the same mix of oncology and other indications in both eras, the estimated change was "
        f"**{_pp(est['standardized'])} percentage points**. The 95% bootstrap interval "
        f"({_interval(cis['standardized'])} points) {zone}. These records tell us when the FDA acted. "
        "They cannot tell us how much patients benefited."
    )
    audit = (
        f"The FDA's Center for Drug Evaluation and Research (CDER) listed {result['source']['printed_total_approvals']} "
        f"accelerated approvals as of {result['source']['report_as_of']}. I counted the application rows twice, "
        "once from the tables and once from the page text. The counts agreed on every page before filtering. "
        f"The audit found {result['n_valid']} valid unique records, {result['n_excluded']} exclusions and "
        f"{result['n_duplicates']} exact duplicates.\n\n"
        f"The chart counts all {result['n_eligible']} eligible approvals from 2000 through 2020. One ingredient "
        "can appear more than once. For the main comparison I kept the earliest eligible approval for each "
        f"established ingredient or combination name, leaving {n} records. A drug could have an earlier approval "
        "outside the study period. I kept salts and biologic suffixes in the names.\n\n"
        "When two uses shared an approval date, I sorted by indication text and then application number, "
        "without looking at the outcome. The selected use determined the therapeutic group. Its accelerated "
        "approval date determined the era and the five-year cutoff. An action on the fifth anniversary counted; "
        "an action the next day did not."
    )
    risks = _md_table(
        ["Therapy", "Era", "Selected", "Converted", "Withdrawn", "Unresolved", "Converted by five years"],
        [[r["therapy"].title(), "2000-2009" if r["era"] == "early" else "2010-2020",
          r["n"], r["converted"], r["withdrawn"], r["unresolved"], f"{r['converted']/r['n']:.1%}"] for r in cell])
    durations = eda["durations"]
    timing = _md_table(["Measure", "Units with dates", "Minimum", "Median", "Maximum"],
                       [[name, d["n"], *(f"{d[k]:.2f}" if d[k] is not None else "n/a" for k in ("min","median","max"))]
                        for name, d in zip(("FDA review (months)", "Years to conversion", "Years to withdrawal"),
                                           [durations[k] for k in ("review_months","conversion_years","withdrawal_years")])])
    timing += ("\n\nThe first row measures FDA review time in months, not the length of a clinical trial. "
               "The other rows count years from accelerated approval to a recorded decision, even if it came "
               "after year five. Ongoing approvals have no end date and drop out of those two rows.\n\n"
               "Two long intervals stood out. The FDA received MAKENA's application on April 20, 2006 and "
               "granted accelerated approval on February 3, 2011, a reported review time of 57.5 months "
               "(PDF page 14). FABRAZYME took nearly 18 years to convert, from April 24, 2003 to March 11, 2021 "
               "(page 16). Both dates for each drug match the PDF, so I kept both records.")
    inference = _md_table(["Later minus earlier", "Change (percentage points)", "95% bootstrap interval"],
                          [[k.title(), _pp(est[k]), _interval(cis[k])]
                           for k in ("oncology", "other", "crude", "standardized", "interaction")])
    inference += (f"\n\nThe weights were {ng}/{n} for oncology and {n-ng}/{n} for other uses. "
                  "For the 95% percentile intervals, I resampled approvals 20,000 times within the four "
                  "groups defined by era and therapy, keeping their sizes and weights fixed.\n\n"
                  "The two changes partly cancel in the weighted average. The interaction measures how far "
                  "apart they were: the change in oncology minus the change in other uses, in percentage points.\n\n"
                  "I also shuffled era labels 20,000 times within each therapeutic group. Under the null "
                  "hypothesis of no era difference in either group, the two-sided permutation test for the "
                  f"standardized change gave **p = {primary['permutation_p']:.4f}**. The test assumes that era "
                  "labels are exchangeable within each group under that hypothesis. The FDA did not randomly "
                  "assign approvals to eras.")
    bayes = _md_table(["Independent cell prior", "Posterior mean (points)", "95% credible interval", "P(change > 0)"],
                      [[k, _pp(v["mean"]), _interval(v["ci"]), f"{v['prob_positive']:.3f}"]
                       for k, v in posterior.items()])
    bayes += (f"\n\nWith a uniform prior for each rate, the probability that the later era had a higher "
              f"standardized conversion rate was {uniform['prob_positive']:.1%} given the data and model. "
              "Each credible interval contains the middle 95% of the posterior distribution under the stated "
              "prior and independent binomial model. The choice of prior matters most where there are few "
              "observations, particularly outside oncology.")
    sec = result["secondary"]
    secondary = _md_table(["Within-group Fisher test", "Two-sided p", "Holm-adjusted p"],
                          [[g, f"{v['p_raw']:.4f}", f"{v['p_holm']:.4f}"] for g, v in sec["fisher"].items()])
    glm = sec["glm"]
    if glm["estimable"]:
        coef = glm["log_odds"]["late x oncology"]
        secondary += (f"\n\nThe binomial model estimates the interaction on a different scale. The change in "
                      f"log odds for oncology exceeded the change for other uses by {coef['estimate']:.2f} "
                      f"(95% interval {coef['ci'][0]:.2f} to {coef['ci'][1]:.2f}). This coefficient describes "
                      "the four observed groups. I did not use it to predict future approvals.")
    else:
        secondary += "\n\nExplanatory GLM not reported: " + glm["reason"]
    labels = {"primary": "Primary: established name", "products": "Proprietary name", "window": "All areas, 2001-2020",
              "oncology": "Oncology only, 2001-2020"}
    sensitivity = []
    for k, a in result["analyses"].items():
        cells = result["tables"][k]
        denominator = sum(pair[1] for pair in cells)
        n_onc = sum(pair[1] for pair in cells[:2])
        sensitivity.append([labels.get(k, k), denominator, f"{n_onc}/{denominator}",
                            _pp(a["estimates"]["standardized"]), _interval(a["bootstrap_ci"]["standardized"])])
    sens = "### How much did the choice of records matter?\n\n" + _md_table(
        ["Selection", "Units", "Oncology weight", "Change (points)", "95% bootstrap interval"], sensitivity)
    all_area = [a["estimates"]["standardized"] for k, a in result["analyses"].items() if k != "oncology"]
    sens += (f"\n\nAcross the comparisons that included both groups, the estimated change ranged from "
             f"{_pp(min(all_area))} to {_pp(max(all_area))} percentage points. Each comparison uses its own "
             "mix of indications. The oncology-only row answers a narrower question: how did the rate "
             "change within oncology?\n\n"
             "For brentuximab vedotin and ciprofloxacin, choosing a different record from the same day "
             "changed the five-year outcome. I repeated the primary analysis with each substitution and "
             "then with both. The proprietary-name and shorter-window comparisons kept the original tie rule.")
    v = result["verification"]
    limits = (f"The checklist records **{v['verified']} verified, {v['discrepancy']} discrepancies, "
              f"and {v['pending']} pending**. These are review labels. Some checks relied on indexed text "
              "from FDA documents. For VYONDYS 53, the source was the same CDER report used for the analysis, "
              "so that entry provides no independent confirmation.\n\n"
              "The percentages cover the full cohort in this file. The intervals describe how estimates might "
              "vary across comparable approval histories. There is no sampling error in counting the file itself. "
              "Approvals can share a sponsor, a drug mechanism or ingredients, so they may not be independent.\n\n"
              "The mix of diseases and treatments within each group can change over time, as can FDA follow-up. "
              "With so few later approvals outside oncology, individual decisions deserve a closer look before "
              "drawing conclusions about the program as a whole. I did not test for subgroup differences in withdrawals.")
    return dict(intro=intro, audit=audit, risks=risks, timing=timing, inference=inference, bayes=bayes,
                secondary=secondary, sensitivity=sens, limitations=limits)
