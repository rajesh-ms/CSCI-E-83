# Five-year outcomes after FDA accelerated approval

Of 115 selected uses, 57 reached traditional approval within five years. The conversion rate rose in oncology and fell elsewhere. Holding the oncology share fixed, the later rate was 8.0 percentage points lower (95% bootstrap interval: -26.1 to +10.0 points). The [HTML report](Rajesh_Singh_CSCI_E83_Final_Report.html) explains why the overall direction remains uncertain.

The [final notebook](Rajesh_Singh_CSCI_E83_Final_Report.ipynb) uses the September 30, 2026 report from the FDA's Center for Drug Evaluation and Research (CDER). The [proposal](Rajesh_Singh_CSCI_E83_Project_Proposal.ipynb) and its HTML copy use the June data and remain as submitted.

## Reproduce the results

The notebook and HTML each show the results without running code or opening another file. Appendix A gives the document evidence and Appendix B lists the analysis modules and build driver. To rerun the notebook offline, install the dependencies and choose **Restart Kernel and Run All**. The first code cell contains the PDF, review notes and compressed modules.

To rebuild the notebook, HTML and tables from the source files, use Python 3.13 and run these commands in PowerShell from `Project`:

```powershell
& ..\.venv\Scripts\python.exe -m pip install -r .\requirements-lock.txt
& ..\.venv\Scripts\python.exe .\build_report.py
& ..\.venv\Scripts\python.exe -m pytest -q
```

The builder checks the PDF against the [source manifest](data/source/cder_aa_2026-09-30.manifest.json). It runs the notebook in an empty directory and compares its results with a separate run of the project modules. Both runs use seed `20260930`. Edit [the template](build_report.py), [the report text](src/reporting.py) or [the figures](src/figures.py) and rebuild rather than editing generated copies.

## Follow a result back to the FDA report

The [study design](docs/superpowers/specs/2026-12-11-cder-five-year-design.md) explains the selection rules. The [glossary](GLOSSARY.md) defines the outcomes.

- [Annual counts](results/annual.csv) compare all eligible records with the first eligible use per established ingredient or combination name. The [five-year outcomes](results/outcomes.csv) summarize those [selected uses](results/primary.csv).
- [Non-oncology case mix](results/other_mix.csv) counts each recurring indication and pools conditions represented just once. `n = 0` means there is no conversion rate. [Later decisions](results/follow_up.csv) include only uses unresolved on their fifth anniversary.
- [Analysis summary](results/analysis_summary.json) gives the audit counts, effect sizes, frequentist and Bayesian estimates, and sensitivity results.
- Use `source_id` to find an approval in the [original rows](results/raw_rows.csv). For example, `p14-r07` means page 14, approval row 7. The [exclusions](results/exclusions.csv) and [same-day ties](results/ties.csv) explain selection decisions.
- The [checklist](results/checklist.csv) preserves the ten original cases, including the two outcome-changing ties. Nine have final action documents. VYONDYS 53 has ongoing-status evidence, not a final decision. One separate MAKENA review brings the total to ten documented decisions without changing the cohort. The [retrospective](docs/retrospective.md) explains the limitations.

## Record a document check

Edit [data/verification.csv](data/verification.csv). The build regenerates `results\checklist.csv` and leaves your notes alone. Only copy the checklist into `data\verification.csv` if that file does not already exist.

Keep the source ID, application, ingredient, indication, approval date and outcome fields together. `review_set` distinguishes the original `sample` from any `supplement`. Link the specific FDA decision or Federal Register notice in `action_document_url`. Use `supporting_url` for a related document or a DailyMed label. Describe what you checked in `review_note`.

Use `verified` for a documented decision, `context` for evidence that does not establish a final action, `indexed` for search extracts alone, `discrepancy` for a conflict and `pending` for an unfinished check. Only `verified` counts as a documented decision.

The builder checks the record identity, URL format and presence of a note. It never opens the link or confirms the decision.
