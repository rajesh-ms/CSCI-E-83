# Five years after accelerated approval: September analysis design

## Problem statement

A regulatory-affairs analyst wants to know whether conversion to traditional approval within five years was more common among later CDER accelerated approvals than earlier ones. Today's status alone gives the wrong answer for an indication that converted in year eight. Comparing crude era rates also conflates changes within therapeutic groups with changes in their relative sizes.

## Solution and approaches

Preserve the [submitted proposal](../../../Rajesh_Singh_CSCI_E83_Project_Proposal.ipynb) as the June analysis. Build a separate, offline-reproducible final notebook and HTML reading copy from the [September PDF](../../../data/source/cder_aa_2026-09-30.pdf). The [intake manifest](../../../data/source/cder_aa_2026-09-30.manifest.json) identifies the exact 18-page file. Its printed total, 354, is a starting reconciliation check, **not** the number of eligible records or selected units.

Two choices are settled. Use September rather than trying to reconstruct missing June data from plots. Use tested Python modules to generate a portable notebook with the same code embedded; an import-only notebook would be smaller but would not run on its own. Package the frozen PDF as a notebook input as well, so rerunning the delivered notebook needs the declared Python dependencies but no separate source tree, personal path or FDA request. Work only under `Project`, apart from the agreed use of the existing Python environment. The course notebooks are read-only references.

## User stories

1. As a reviewer, I want to trace a result to the frozen FDA file, page and original cells, including any exclusions or corrections.
2. As an analyst, I want repeat indications, alternate doses and same-day ties handled consistently without selecting on outcome.
3. As a patient advocate, I want to distinguish withdrawal, later conversion and no recorded action without making a claim about patient benefit.
4. As a policy analyst, I want each group's counts and era change next to the standardized estimate, so opposing trends are visible.
5. As a statistician, I want to compare model-based and resampling uncertainty for the same contrast and see whether prior or cohort choices matter.
6. As the person checking FDA records, I want ten traceable examples and a place to record what I actually verified.
7. As a course reviewer, I want an executed notebook with an opening nontechnical summary, readable figures, limitations, and the analysis code in an appendix.

## Implementation decisions

- **Audit before inference.** Validate the source digest, title, date, reported total and ten-column schema. Extract all pages. Independently count the approval rows by page and reconcile to the printed total before deduplication. Retain raw cells, page/row identifiers, parsed fields and reasons for exclusions. Normalize documented status variants, date footnotes, whitespace, and missing/provisional brand names. Preserve reported review months, flag adjusted entries and check chronology. Unknown statuses, malformed nonempty dates and conflicting records require explicit review. Never turn a missing event date into zero or silently impute one.
- **Select before comparing.** For the primary cohort, filter valid records to 2000-2020 inclusive, then select the earliest approval per whitespace-normalized, case-folded established name, preserving salts, biologic suffixes and combinations. Break same-day ties by cleaned indication then application number; flag nonidentical rows still tied. Classify indications with reviewable oncology terminology (including CLL, CML and tumor-related indications); retain the original text, matched evidence, and any documented overrides. Use brand fallback only for the proprietary-name analysis, not to infer equivalence of ingredients.
- **Define the endpoint by calendar date.** Include events on the fifth anniversary; use February 28 when a February 29 approval has no corresponding day in the fifth year. Require complete follow-up to that anniversary as of September 30, 2026. A dated action later than the anniversary is unresolved at five years. Show conversion, withdrawal and unresolved separately, then combine the latter two only for binary inference. Separately describe what happened later to units unresolved at five years.
- **Report what was observed.** Produce annual counts from all eligible records, era-by-group counts and fractions from selected units, and plots of reported approval months and actual resolution intervals. Label the latter as conditional on resolution and review long intervals against the PDF. Present the crude change, both within-group changes and their weighted average in percentage points. Recalculate primary weights from the September cohort; freeze them for primary inference. Interpret the oncology-minus-other difference in era changes as an interaction on the probability scale, not a causal policy effect.
- **Quantify uncertainty on the same scale.** Use 20,000 bootstrap replicates within the four era-by-group cells and 95% percentile intervals, including for the difference in era changes. For the primary contrast, use 20,000 two-sided permutations of era labels within therapeutic group, preserving cell sizes; use absolute contrasts and a plus-one Monte Carlo p-value. State the exchangeability assumption and the joint null of no era difference within either group. Use 50,000 draws from independent beta-binomial cell posteriors under Beta(1,1); report the standardized posterior mean, 95% equal-tailed interval and probability of a positive contrast. Repeat with Beta(0.5,0.5) and Beta(2,2). Record reproducible random seeds.
- **Check robustness.** Run two within-group, two-sided Fisher tests with Holm adjustment. Fit the secondary binomial era-by-group GLM only if estimable; report instability or separation rather than substituting a made-up estimate. For proprietary-name and all-area 2001-2020 cohorts, recompute their own pooled weights. For oncology-only 2001-2020, filter to oncology *before* selecting and report the within-oncology change (weight one). Audit alternative same-day selections, including jointly varying outcome-changing ties. Report the resulting cohort sizes and contrasts rather than targeting the June results.
- **Verify and deliver.** Generate a seeded ten-record checklist spanning eras and groups, including the outcome-changing tied cases for brentuximab vedotin and ciprofloxacin if still present, with their alternative rows linked. Record FDA action-document links, check results, and discrepancies during human verification. Until reviewed, report them as pending. Do not equate generating the checklist with validating ten records. Deliver the executed notebook and HTML, with code, dependencies, source provenance and machine-readable audit outputs. Copy no results from June unless explicitly labeled for historical comparison.

## Testing decisions

| What the reviewer exercises | What it catches | What it cannot establish |
|---|---|---|
| Frozen PDF to extracted records and audit | Wrong edition, missing pages or rows, unrecognized source values | Whether FDA recorded every historical event correctly |
| Records to selected units and outcomes | Eligibility, oncology filters, ties, date cutoffs and denominators | Clinical meaning of an ambiguous indication |
| Four hand-counted cells to reported contrasts and uncertainty | Sign, weights, interaction, sparse cells, deterministic resampling and posterior math | Exchangeability or independence in a real approval process |
| Clean directory to executed notebook and HTML | Local imports, stale outputs, missing figures or hidden network dependencies | Accuracy of an unchecked FDA action document |

Use the worked subject matter from course chapters 14 (bootstrap), 17 (contingency tables), 18 (binomial posteriors) and 22 (GLMs). Tests should use hand-worked examples and source evidence; generating a number and immediately asserting the same number is not independent validation.

## Out of scope

CBER-only products, supervised prediction, survival modeling, whole-program causal effects, patient-level benefit, trial duration or cost inferred from review months, full trial-registry linkage, and presentation slides. The listed cohort is a census of this extraction. Intervals describe a hypothetical comparable approval process, not sampling error in counting a fixed PDF. Heterogeneity within broad groups, sparse cells and dependence through sponsors or ingredients limit the comparisons.
