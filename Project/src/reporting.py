"""Analysis assembly and reader-facing text for the September report."""

from collections import Counter
from datetime import date
from urllib.parse import urlparse

from .cohorts import fifth_anniversary
from .comparisons import cohort_label


def _document(url, *, supporting=False):
    parsed = urlparse(url)
    host = parsed.hostname or ""
    official = any(host == h or host.endswith("." + h) for h in ("fda.gov", "federalregister.gov", "govinfo.gov"))
    if supporting and host == "dailymed.nlm.nih.gov":
        official = True
    if parsed.scheme != "https" or not official or not parsed.path.strip("/"):
        raise ValueError("Completed checks require an official action-document URL")
    return parsed.path.rstrip("/")


def merge_reviews(checklist, reviews, *, source_urls=()):
    """Validate annotations against the selected uses. This step never downloads a document."""
    listings = {"/media/196973/download", "/drugs/nda-and-bla-approvals/accelerated-approvals"}
    listings.update(urlparse(url).path.rstrip("/") for url in source_urls)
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
            supporting = review.get("supporting_url", "").strip()
            if state not in {"pending", "context", "indexed", "verified", "discrepancy"}:
                raise ValueError("Unknown verification status: " + state)
            if supporting:
                _document(supporting, supporting=True)
            if url or state != "pending":
                path = _document(url)
                if state == "verified" and path in listings:
                    raise ValueError("The source listing cannot independently verify its own decisions")
            if state != "pending":
                if not note:
                    raise ValueError("Completed checks require a review note")
                if state == "verified" and row["status"] == "ongoing":
                    raise ValueError("An ongoing use has no final decision to verify")
                fields = ("application", "ingredient", "indication", "approval_date", "status",
                          "event_date", "five_year_state")
                # A missing action date is None in the notebook and an empty field in CSV.
                mismatched = [key for key in fields if (review.get(key) or "") != (row[key] or "")]
                # The original ten-row CSV predates the optional supplement column.
                if review.get("review_set", "sample") != row.get("review_set", "sample"):
                    mismatched.append("review_set")
                if mismatched:
                    raise ValueError(f"{row['source_id']}: review identity differs: {', '.join(mismatched)}")
            row.update(verification_status=state, action_document_url=url, review_note=note, supporting_url=supporting)
        merged.append(row)
    return merged


def run_analysis(pdf_bytes, manifest, reviews, seed):
    from .source import audit_source
    from .cohorts import build_cohorts
    from .describe import describe
    from .comparisons import compare_cohorts

    source = audit_source(pdf_bytes, manifest)
    cohorts = build_cohorts(source["records"], manifest["report_as_of"])
    supplements = [r["source_id"] for r in reviews if r.get("review_set") == "supplement"]
    eda = describe(cohorts, seed, supplements=supplements)
    sources = (manifest["official_report_url"], manifest["official_listing_url"])
    eda["checklist"] = merge_reviews(eda["checklist"], reviews, source_urls=sources)
    verification = Counter(r["verification_status"] for r in eda["checklist"])
    comparison = compare_cohorts(cohorts, seed)
    result = {
        "source": manifest, "seed": seed, "audit": source["audit"],
        "n_valid": len(source["records"]), "n_excluded": len(source["exclusions"]),
        "n_duplicates": len(source["duplicates"]), "n_eligible": len(cohorts["eligible"]),
        "n_primary": len(cohorts["primary"]),
        **{k: eda[k] for k in ("outcomes", "subsequent", "durations", "outliers", "follow_up", "selection",
                               "other_mix", "annual", "peak_brand", "checklist")},
        "verification": {"sampled": len(eda["checklist"]) - len(supplements),
                         "supplemental": len(supplements),
                         **{s: verification[s] for s in ("verified", "context", "indexed",
                                                          "discrepancy", "pending")}}, **comparison,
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


def _audit_text(result):
    audit, selection = result["audit"], result["selection"]
    printed = audit["printed_total_approvals"]
    table = _md_table(["Preparation step", "Count", "What it counts"], [
        ["Listed approvals", printed, f"All {audit['pages']} pages of the September CDER report"],
        ["Extraction exclusions", result["n_excluded"], "Incomplete, inconsistent or conflicting records"],
        ["Exact duplicates", result["n_duplicates"], "Repeated application and indication with identical fields"],
        ["Valid unique records", result["n_valid"], "Before restricting the approval year"],
        ["Outside study window", result["n_valid"] - result["n_eligible"], "Not eligible for this comparison"],
        ["Eligible approvals", result["n_eligible"], "2000-2020 with five full years of observation"],
        ["Additional records", result["n_eligible"] - result["n_primary"], "Not the selected use of an ingredient"],
        ["Selected uses", result["n_primary"], "One per established ingredient or combination name"],
        ["Same-day ties", selection["ties"], "Names with multiple earliest records, included above"],
        ["Outcome-changing ties", selection["outcome_changes"], "Subset examined in sensitivity checks"],
    ])
    flags = audit["flag_counts"]
    return (
        "The proposal used the June report from the FDA's Center for Drug Evaluation and Research (CDER). "
        "I repeated the analysis with the September 30, 2026 update [1]. On every page, the application "
        "numbers extracted from the tables matched the page text in both count and order.\n\n" + table +
        "\n\nI separated footnotes from dates and checked the sequence of receipt, approval and decision "
        f"dates. CDER listed {audit['status_counts']['ongoing']} approvals as "
        "ongoing. Those records have no decision date, so I left the time to a decision blank instead of "
        "assigning a value of zero. For the brand-name comparison, I used the established name when "
        f"the brand was blank ({flags['brand_missing']}) or provisional "
        f"({flags['brand_provisional']}).\n\n"
        "I ignored differences in spacing and capitalization when matching names, but kept salts, biologic "
        "suffixes and combinations intact. I chose the first eligible approval for each name during the "
        "study period, regardless of any approvals before 2000.\n\n"
        "For uses approved on the same day, I broke ties by indication text, then application number and "
        "finally the order in the PDF. The outcome played no part in that choice. The cutoff included "
        "actions on the fifth anniversary and excluded any that came later."
    )


def _mix_text(eda, cells):
    mix = eda["other_mix"]
    by_target = {(r["condition"], r["era"]): r for r in mix}

    def fraction(name, era):
        row = by_target[name, era]
        return f"{row['converted']}/{row['n']}" if row["n"] else "No uses"

    names = dict.fromkeys(r["condition"] for r in mix)
    table = _md_table(["Non-oncology indication", "2000-2009: converted / selected",
                       "2010-2020: converted / selected"],
                      [[name, fraction(name, "early"), fraction(name, "late")] for name in names])
    early = cells["other", "early"]
    late = cells["other", "late"]
    hiv = by_target["HIV", "early"]
    remaining = early["n"] - hiv["n"]
    converted = early["converted"] - hiv["converted"]
    return (
        f"HIV accounted for {hiv['n']} of {early['n']} non-oncology uses in the early era and none of the {late['n']} "
        f"in the later era. All {hiv['converted']} HIV uses converted within five years.\n\n"
        "I grouped the selected uses by the condition named in the indication, combining spelling variants "
        "of HIV. The last row groups conditions that appeared only once across both eras. "
        "Where an era had no uses, there was no rate to calculate.\n\n" + table +
        "\n\nSetting the HIV approvals aside brings the early "
        f"rate down to {converted}/{remaining} ({converted/remaining:.1%}), compared with "
        f"{late['converted']}/{late['n']} ({late['converted']/late['n']:.1%}) in the later era. "
        f"That leaves a gap of {100*(converted/remaining-late['converted']/late['n']):.1f} percentage points.\n\n"
        "This comparison was exploratory. The absence of later HIV uses ruled out a direct comparison "
        "of HIV conversion rates across eras. Even after excluding HIV, the mix of conditions differed "
        "in ways that adjusting for oncology alone could not address."
    )


def _timing_text(eda):
    durations = eda["durations"]
    timing = _md_table(["Measure", "Units with dates", "Minimum", "Median", "Maximum"],
                       [[name, d["n"], *(f"{d[k]:.2f}" if d[k] is not None else "n/a" for k in ("min","median","max"))]
                        for name, d in zip(("FDA review (months)", "Years to conversion", "Years to withdrawal"),
                                           [durations[k] for k in ("review_months","conversion_years","withdrawal_years")])])
    outliers = Counter(r["measure"] for r in eda["outliers"])
    return timing + (
        "\n\nThe FDA reports how many months it took to review an application. That figure does not measure "
        "the length of a clinical trial. The other two rows start at accelerated approval and include "
        "decisions after year five. Since ongoing uses have no end date, these medians describe only "
        "uses that converted or were withdrawn. More than half of the withdrawals came after year five.\n\n"
        "Using the upper quartile plus 1.5 times the interquartile range as a cutoff, I flagged "
        f"{outliers['review_months']} review times and {outliers['conversion_years']} conversion times. "
        "For MAKENA, 57.5 months passed between application receipt on April 20, 2006 and accelerated approval "
        "on February 3, 2011 (CDER p. 14). FABRAZYME took 17.88 years to convert, from April 24, 2003 "
        "to March 11, 2021 (p. 16). I kept both records because the dates "
        "in the FDA report confirmed the long intervals."
    )


def _inference_text(primary, ng, n):
    est, cis = primary["estimates"], primary["bootstrap_ci"]
    posterior = primary["posterior"]
    uniform = posterior["Beta(1,1)"]
    inference = _md_table(["Later minus earlier", "Change (percentage points)", "95% bootstrap interval"],
                          [[k.title(), _pp(est[k]), _interval(cis[k])]
                           for k in ("oncology", "other", "crude", "standardized", "interaction")])
    inference += (
        f"\n\nWith a weight of {ng}/{n}, oncology contributed {_pp(est['oncology']*ng/n)} percentage "
        f"points to the overall change. Other uses had a weight of {n-ng}/{n} and contributed "
        f"{_pp(est['other']*(n-ng)/n)} points. These contributions partly offset each other, leaving a "
        f"standardized difference of {_pp(est['standardized'])} points. Adjusting for the oncology share "
        "narrowed the crude gap only slightly.\n\n"
        "For each of 20,000 bootstrap samples, I resampled uses within the four combinations of era and "
        "therapeutic group, keeping their sizes and weights fixed. The interval endpoints are the 2.5th "
        "and 97.5th percentiles of the resulting estimates.\n\n"
        "The interaction subtracts the change outside oncology from the change in oncology. Its interval "
        "excludes zero, while the interval for the weighted average spans zero. The evidence is clearer "
        "about how the two groups differed than about the direction of the overall change.\n\n"
        "For the permutation test, I shuffled the era labels 20,000 times within each therapeutic group "
        "while keeping the number of approvals in each era fixed. Under the null hypothesis of no era "
        "difference in either group, the two-sided test of the absolute standardized change gave "
        f"p = {primary['permutation_p']:.4f}. Opposing changes can cancel in this statistic. The test also "
        "assumes that era labels are exchangeable within groups. The FDA did not assign approvals to eras "
        "at random, and the shift in the diseases treated makes that assumption doubtful."
    )
    bayes = _md_table(["Independent cell prior", "Posterior mean (points)", "95% credible interval", "P(change > 0)"],
                      [[k, _pp(v["mean"]), _interval(v["ci"]), f"{v['prob_positive']:.3f}"]
                       for k, v in posterior.items()])
    probabilities = [p["prob_positive"] for p in posterior.values()]
    bayes += (
        f"\n\nWith independent uniform priors, the posterior mean was {_pp(uniform['mean'])} points, "
        f"close to the observed standardized change of {_pp(est['standardized'])} points. The bootstrap "
        "interval and all three credible intervals include zero. The bootstrap estimates how much the "
        "result could vary across repeated samples. Each credible interval contains the middle 95% of "
        "the posterior distribution given the data, model and prior.\n\n"
        f"Under the uniform prior, the probability of an increase was {uniform['prob_positive']:.1%}. "
        f"Across all three priors it ranged from {min(probabilities):.1%} to {max(probabilities):.1%}. "
        "The pull toward 50% has the most influence outside oncology, where the groups are small. "
        "These probabilities answer a different question from the permutation p-value, which measures "
        "how unusual the observed change would be under the null hypothesis.\n\n"
        "Circles mark observed changes with bootstrap intervals. Diamonds mark posterior means with "
        "credible intervals for the standardized change only."
    )
    return inference, bayes


def _secondary_text(result):
    sec = result["secondary"]
    secondary = _md_table(["Within-group Fisher test", "Two-sided p", "Holm-adjusted p"],
                          [[g, f"{v['p_raw']:.4f}", f"{v['p_holm']:.4f}"] for g, v in sec["fisher"].items()])
    secondary += (
        "\n\nThe evidence for a decline outside oncology remained strong after Holm's adjustment. "
        "The observed oncology rate rose, although the confidence interval for that change also allows for a decline. "
        "The two p-values alone cannot tell us whether the changes differed. The interaction interval "
        "addresses that question directly."
    )
    glm = sec["glm"]
    if glm["estimable"]:
        coef = glm["log_odds"]["late x oncology"]
        secondary += (
            "\n\nAs an exploratory check, I fit two binomial logistic models to the same outcomes. "
            "The additive model assumes the same change in log odds for both groups, so it cannot capture "
            "an increase in one group and a decrease in the other. Allowing the change to differ by group "
            f"gave a lower Akaike information criterion (AIC) of {glm['aic']['interaction']:.1f} versus "
            f"{glm['aic']['additive']:.1f}, even after the penalty for the extra coefficient.\n\n"
            f"The change in log odds was {coef['estimate']:.2f} units greater in oncology than elsewhere "
            f"(95% Wald interval {coef['ci'][0]:.2f} to {coef['ci'][1]:.2f}). With four coefficients for "
            "four observed rates, the interaction model reproduces those rates exactly. It describes the "
            "same evidence on a different scale and offers no independent validation."
        )
    else:
        secondary += "\n\nExplanatory GLM not reported: " + glm["reason"]
    return secondary


def _sensitivity_text(result):
    sensitivity = []
    for k, a in result["analyses"].items():
        cells = result["tables"][k]
        denominator = sum(pair[1] for pair in cells)
        n_onc = sum(pair[1] for pair in cells[:2])
        sensitivity.append([cohort_label(k), denominator, f"{n_onc}/{denominator}",
                            _pp(a["estimates"]["standardized"]), _interval(a["bootstrap_ci"]["standardized"])])
    sens = _md_table(
        ["Selection", "Units", "Oncology weight", "Change (points)", "95% bootstrap interval"], sensitivity)
    all_area = [a["estimates"]["standardized"] for k, a in result["analyses"].items() if k != "oncology"]
    window_count = sum(r["n"] for r in result["annual"] if r["year"] >= 2001)
    sens += (f"\n\nEvery comparison that included both groups gave a lower rate in the later era. "
             f"The estimates ranged from {_pp(min(all_area))} to {_pp(max(all_area))} percentage points, "
             "and every interval included zero. I used each cohort's own pooled weights.\n\n"
             f"The shorter study period left {window_count} eligible records from which to select the "
             "first use of each established name. For the oncology-only analysis I restricted the records "
             "to oncology before selecting uses. That estimate describes oncology alone, so I left it out "
             "of the chart comparing both groups.\n\n"
             "I varied the same-day choice only in the primary cohort. The alternative use of brentuximab "
             "vedotin (p14-r08) converted after five years. The alternative ciprofloxacin application "
             "(p16-r23) was withdrawn before year five. The estimated difference stayed negative when I "
             "substituted either record or both.\n\n"
             "The brand-name comparison kept the original tie rule. Of the two JADENU records, p12-r17 "
             "converted within five years and p12-r18 did not. Neither entered the primary comparison "
             "because the same ingredient, deferasirox, had an earlier eligible approval under the name "
             "EXJADE (p15-r15) in 2005.")
    return sens


def _evidence_text(result):
    v = result["verification"]
    checks = result["checklist"]
    direct = sum(r["review_set"] == "sample" and r["verification_status"] == "verified" for r in checks)
    text = (
        f"The original sample of {v['sampled']} uses included both cases where choosing another same-day "
        "approval would have changed the five-year outcome. The remaining cases were sampled to balance "
        "the four combinations of era and therapeutic group. "
        f"Separate FDA action documents support {direct} of the sampled outcomes. "
    )
    if v["context"]:
        text += ("An initial approval letter and a later label can document continued accelerated "
                 "approval without establishing a final decision. ")
    if v["supplemental"]:
        text += ("I kept cases chosen for the availability of documents separate from the original sample "
                 f"({v['verified']-direct} of {v['supplemental']} verified). These supplemental checks did "
                 "not replace any sampled records or change the analysis.")
    text += (
        f"\n\nOnly the {v['verified']} documented decisions count toward verification. The remaining "
        f"checklist categories are context only ({v['context']}), indexed text only ({v['indexed']}), "
        f"discrepancies ({v['discrepancy']}) and pending checks ({v['pending']}). These checks cover "
        "the five-year outcomes of the selected uses, not every same-day alternative or the entire FDA file."
    )
    text += "\n\n### Dates used to classify each case\n\n" + _md_table(
        ["CDER row", "Product", "Accelerated", "Fifth anniversary", "CDER action date", "Year five",
         "Same-day alternatives"],
        [[r["source_id"], r["brand"], r["approval_date"],
          fifth_anniversary(date.fromisoformat(r["approval_date"])).isoformat(),
          r["event_date"] or "Ongoing", r["five_year_state"], r["alternative_source_ids"] or "None"]
         for r in checks])
    for key, title in (("sample", "Original sample"), ("supplement", "Supplemental check")):
        rows = []
        for r in checks:
            if r["review_set"] != key:
                continue
            link = f"[{r['brand']}]({r['action_document_url']})" if r["action_document_url"] else r["brand"]
            if r["supporting_url"]:
                link += f" ([{r['brand']} support]({r['supporting_url']}))"
            rows.append([r["source_id"], link, r["verification_status"], r["review_note"]])
        if rows:
            text += f"\n\n### {title}\n\n" + _md_table(
                ["CDER row", "Source", "Evidence", "What the document establishes"], rows)
    return text


def report_text(result, eda):
    """Assemble the dated study, using cell labels rather than display order."""
    primary = result["analyses"]["primary"]
    est = primary["estimates"]
    low, high = primary["bootstrap_ci"]["standardized"]
    cells = {(r["therapy"], r["era"]): r for r in result["outcomes"]}
    early, late = (cells["other", era] for era in ("early", "late"))
    totals = {key: sum(r[key] for r in cells.values()) for key in ("converted", "withdrawn", "unresolved")}
    n = result["n_primary"]
    oncology = n - early["n"] - late["n"]
    intro = (
        "The FDA can grant accelerated approval for a treatment based on an early measure, such as tumor "
        "shrinkage, that may predict benefit for patients with a serious condition. Follow-up studies "
        "may then support traditional approval for the same use, "
        "a change called conversion [2]. How often did that happen within five years?\n\n"
        f"I followed one use for each of {n} selected ingredients or combinations. By the fifth anniversary, "
        f"{totals['converted']} uses ({totals['converted']/n:.1%}) had converted, {totals['withdrawn']} "
        f"had been withdrawn and {totals['unresolved']} were unresolved. A use that converted in year eight, "
        "for example, still counted as unresolved at year five.\n\n"
        "Compared with 2000-2009, the 2010-2020 cohort had a higher conversion rate in oncology and a lower "
        f"rate elsewhere. Only {late['converted']} of {late['n']} later non-oncology uses converted within five years. "
        f"With the same share of oncology uses in both eras, the later rate was {abs(est['standardized'])*100:.1f} "
        f"percentage points lower overall. The 95% bootstrap interval runs from a {abs(low)*100:.1f}-point "
        f"decline to a {high*100:.1f}-point increase, leaving the direction of the overall change uncertain.\n\n"
        "Policy analysts could start by examining the follow-up requirements for the non-oncology uses "
        "that remained unresolved. The FDA's decision dates cannot tell patients how well a treatment worked."
    )
    peak = eda["peak_brand"]
    record = next(r for r in eda["annual"] if r["year"] == peak["year"])
    coverage = (
        f"Of the {record['n']} eligible approvals in {peak['year']}, {peak['n']} were for {peak['brand']}. "
        "Counting every record would give more weight to products with repeated indications or dosing "
        f"changes. Selecting one use per ingredient or combination left {record['selected']} records "
        "from that year in the primary comparison."
    )
    era_counts = {era: {k: sum(cells[g, era][k] for g in ("oncology", "other"))
                        for k in ("n", "converted")} for era in ("early", "late")}
    first, last = era_counts["early"], era_counts["late"]
    composition = (
        "I classified each use by the condition the drug was intended to treat. Oncology included blood "
        "cancers and treatment of tumors such as renal angiomyolipoma. A mention of past cancer in the "
        "indication was not enough to classify a use as oncology.\n\n"
        f"Oncology's share of selected uses rose from {cells['oncology', 'early']['n']}/{first['n']} "
        f"({cells['oncology', 'early']['n']/first['n']:.1%}) to {cells['oncology', 'late']['n']}/{last['n']} "
        f"({cells['oncology', 'late']['n']/last['n']:.1%}). The crude rate reflects both the shift "
        "in that share and changes in conversion rates within each group."
    )
    risks = _md_table(
        ["Group", "Era", "Selected", "Converted", "Withdrawn", "Unresolved", "Conversion rate"],
        [[r["therapy"].title(), "2000-2009" if r["era"] == "early" else "2010-2020",
          r["n"], r["converted"], r["withdrawn"], r["unresolved"], f"{r['converted']/r['n']:.1%}"]
         for r in cells.values()])
    risks += "\n\n" + _md_table(["Both groups", "2000-2009", "2010-2020"], [
        ["Converted / selected", *(f"{r['converted']}/{r['n']}" for r in (first, last))],
        ["Crude conversion rate", *(f"{r['converted']/r['n']:.1%}" for r in (first, last))],
    ])
    after = result["subsequent"]
    follow_up = (
        f"Of the {totals['unresolved']} uses unresolved at five years, {after['converted']} had converted "
        f"by September 2026, {after['withdrawn']} had been withdrawn and {after['ongoing']} were still "
        "ongoing. Earlier approvals had more time to reach a decision. Stopping the main comparison at "
        "the fifth anniversary gives every use the same follow-up period.\n\n"
    ) + _md_table(["Unresolved at five years", "Later converted", "Later withdrawn", "Still ongoing"],
                  [[f"{r['therapy'].title()}, {r['era']}", r["converted"], r["withdrawn"], r["ongoing"]]
                   for r in result["follow_up"]])
    inference, bayes = _inference_text(primary, oncology, n)
    limits = (
        "The percentages describe every selected use in this report. There is no sampling error in those "
        "counts. The intervals describe how much the estimates might vary in comparable sets of approvals. "
        "Approvals that share a sponsor, a mechanism of action or an ingredient may be related. Treating "
        "them as independent could make the intervals too narrow.\n\n"
        f"A single conversion changes the later non-oncology rate by {100/late['n']:.2f} percentage points. "
        f"With only {totals['withdrawn']} withdrawals in the first five years, there were too few to "
        "compare withdrawals reliably across subgroups. Appendix A shows how a labeling change can precede "
        "formal withdrawal and why an ongoing listing does not count as a final decision. Those checks "
        "cover only the records listed there."
    )
    conclusion = (
        f"The estimated change in five-year conversion was {_pp(est['standardized'])} percentage points "
        "after adjusting for the oncology share. The bootstrap and Bayesian intervals allow for both a "
        "decline and an increase. The evidence does not establish an overall increase or show that the "
        "two eras had the same rate.\n\n"
        f"The changes in oncology and other uses were {100*est['interaction']:.1f} percentage points apart. "
        "The decline outside oncology was smaller when I set aside the earlier HIV indications.\n\n"
        f"All {late['unresolved']} later non-oncology uses that had not converted by year five were "
        "still unresolved, with no recorded withdrawal by that date. For treatments of similar diseases, "
        "I would compare what the FDA required sponsors to confirm and when the studies were due. "
        "The approval records alone cannot "
        "establish whether a policy caused the differences or whether patients benefited."
    )
    return dict(intro=intro, audit=_audit_text(result), coverage=coverage, composition=composition,
                mix=_mix_text(eda, cells), risks=risks, follow_up=follow_up, timing=_timing_text(eda),
                inference=inference, bayes=bayes, secondary=_secondary_text(result),
                sensitivity=_sensitivity_text(result), limitations=limits, conclusion=conclusion,
                evidence=_evidence_text(result))
