# CDER five-year outcomes implementation plan

> **For agentic workers:** Use subagent-driven development per approved ticket. Work test-first; a reviewer checks the public behavior before a dependent ticket starts. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver one rerunnable notebook and an HTML reading copy explaining five-year regulatory outcomes after accelerated approval in two eras.

**Architecture:** A PDF adapter preserves the original rows. Cohort selection and statistical inference are separate, testable transformations. The report builder embeds their source and the pinned PDF; its outputs must be reproducible without the project checkout.

**Tech stack:** Python 3.13, pdfplumber, pandas, NumPy, SciPy, statsmodels, matplotlib, pytest, and Jupyter notebook execution and export.

**Spec:** [Approved September design](../specs/2026-12-11-cder-five-year-design.md). Paths below are relative to `Project`. Use `..\.venv\Scripts\python.exe -m pytest` from this directory.

**Delivery:** All six [local tickets](../../../.scratch/cder-five-year/issues/) are closed. The checklists below preserve the original plan; see the [review and retrospective](../../retrospective.md) for what was verified and what remains pending.

## Global constraints

- September 30, 2026 source; reconcile **354** printed approvals before filtering. The June proposal and its HTML stay untouched. Do not copy June cohort totals, weights or results into the September analysis.
- Early era 2000-2009; late era 2010-2020. Resample selected units, not approval rows. All differences are late minus early; the descriptive interaction is the oncology change minus the other change.
- Primary: 20,000 within-cell bootstrap draws; 20,000 within-group permutations; 50,000 beta posterior draws; 95% intervals. Use reproducible seeds and document them.
- No remote services at notebook runtime. No causal, clinical-benefit, trial-duration or predictive claims. Report pending verification honestly.

## Review focus

1. A title beginning “NDA and BLA” is not a record; `BLA-761183` *is*. Accept the hyphen and check both page-level counts and the total (ticket 1).
2. A conversion on the fifth anniversary counts; one a day later does not. A missing date on a resolved row is not an ongoing outcome (tickets 1-2).
3. Filter the sensitivity window and therapy eligibility before selecting the earliest unit. Do not let a tie use outcomes to choose a winner (ticket 2).
4. An empty era-by-group cell is not a zero conversion rate. A cell of all successes or failures has a proper beta posterior, but can cause separation in a GLM (tickets 4-5).
5. A previously executed notebook can display stale results. Execute a copy without saved outputs, adjacent modules or data files (ticket 6).

## Tickets

### Task 1: Reconcile the frozen source (no blockers)

- [ ] In `tests/test_source.py`, use the real frozen file and a corrupted copy: expect a clean audit for the first and a digest error for the second. Pin the printed total and a manually read row, including full application text, indication, status and dates. Assert both extraction methods give the same page counts.
- [ ] Run `-m pytest tests/test_source.py -q` in the project interpreter; verify the missing behavior fails before implementing it.
- [ ] In `src/source.py`, implement `audit_source(pdf_bytes: bytes, manifest: dict) -> dict` returning `records`, `exclusions`, `duplicates`, `raw_rows` and `audit`. Each record keeps its source-page/row reference and the original ten cells. Emit normalized application, name, indication, applicant, received/approval/event dates, status and review months. Reject unexpected schemas/statuses and malformed nonempty dates; report missing required values or chronology violations. Export the audit and row ledgers without losing originals.
- [ ] Rerun the focused test, then review counts against independently read page text and header totals.

### Task 2: Calculate outcomes and select cohorts (blocked by 1)

- [ ] In `tests/test_cohorts.py`, use 2012-02-29 with conversions on 2017-02-28 and 2017-03-01: expect converted and unresolved respectively. Reverse a same-day pair's input order: expect the same selected indication. Cover a pre-window approval and a drug with an earlier non-oncology indication.
- [ ] Verify `-m pytest tests/test_cohorts.py -q` is red; implement `build_cohorts(records: list[dict], as_of: str) -> dict` in `src/cohorts.py`. Return `eligible`, `primary`, `products`, `window`, `oncology`, `ties` and the alternative tie selections. Include raw identity, therapy evidence, era, five-year state, conversion indicator and observed durations. Review classification against indications, independently of outcomes.
- [ ] Re-run the tests, export the unit-level data, and check that every selected record has full follow-up and every cohort's three outcome counts sum to its denominator.

### Task 3: Describe the cohort and prepare a human audit (blocked by 2)

- [ ] In `tests/test_describe.py`, use cases that resolve late or remain ongoing. Verify no ongoing case gets a zero duration and that a ten-record checklist has ten distinct source references, required ties when present, era/group coverage and no invented reviewer results.
- [ ] Verify red, then implement `describe(cohorts: dict, seed: int) -> dict` in `src/describe.py`: annual coverage, three-state outcomes, subsequent outcomes, duration summaries/fences and verification checklist. Produce the three labeled EDA figures with matplotlib. Visually check outliers against the PDF.
- [ ] Run `-m pytest tests/test_describe.py -q` and inspect the exported CSV and figures.

### Task 4: Test the primary contrasts without relying on FDA outcomes (no blockers)

- [ ] In `tests/test_inference.py`, pass cells `(successes, total)` in order early oncology, late oncology, early other, late other: `(1,4), (3,4), (3,4), (1,4)`. Expected group changes are `+0.5` and `-0.5`; standardized change `0`; difference in changes `1`. Confirm closed-form posterior means on a separate asymmetric example, seeded repeatability, and failure on a missing denominator.
- [ ] Verify red. Implement `compare_cells(cells: list[tuple[int,int]], seed: int) -> dict` in `src/inference.py`. Return observable cell counts/weights, crude/group/standardized/interaction estimates and bootstrap intervals, the primary permutation p-value, and posterior summaries by prior. Keep proportions internally; label and convert to percentage points only in reporting.
- [ ] Run `-m pytest tests/test_inference.py -q`; review the null, sign conventions, cell-size preservation and prior parameters.

### Task 5: Compare September estimates and sensitivity results (blocked by 2, 4)

- [ ] In `tests/test_comparisons.py`, check Holm adjustment on an independently worked two-test example, all-success/zero-success handling, cohort-specific weights, and oncology-only reporting without an invented other-therapy cell.
- [ ] Verify red. Implement `compare_cohorts(cohorts: dict, seed: int) -> dict` in `src/comparisons.py`. Return the primary and secondary comparisons, Fisher raw/adjusted p-values, estimability of the interaction GLM, cohort checks and changed tie selections. Report effect size, uncertainty, denominator and target population for each relevant comparison.
- [ ] Run `-m pytest tests/test_comparisons.py -q`, then compare the four observed cell tables with an independent tabulation of the exported selected units.

### Task 6: Build and verify the portable deliverables (blocked by 3, 5)

- [ ] In `tests/test_report.py`, check the rendered report contains all three figures, the actual review tally, September source metadata and an opening nontechnical results summary; no failed cells. Add an integration check that clears saved outputs and executes the notebook from an otherwise empty directory.
- [ ] Verify red. Create `build_report.py` to embed the frozen PDF, manifest and tested module text, execute the analysis, export CSV/JSON supporting files and render `Rajesh_Singh_CSCI_E83_Final_Report.ipynb` and `.html`. Put reusable code in the appendix. Add project-scoped requirements and locked versions for the verified environment; do not dump unrelated repository packages.
- [ ] Run the builder, focused tests and the whole project test suite; re-execute the portable copy offline. Check output tables, figures, and the original proposal digests. Record any cases still awaiting external verification. Conduct a final review and retrospective before calling the analysis complete.
