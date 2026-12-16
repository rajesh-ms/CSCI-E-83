# Five-year outcomes after FDA accelerated approval

Of 115 selected uses, 57 reached traditional approval within five years. Conversion became more common in oncology and less common for other uses. The [HTML report](Rajesh_Singh_CSCI_E83_Final_Report.html) shows how those changes affected the overall estimate.

The [final notebook](Rajesh_Singh_CSCI_E83_Final_Report.ipynb) uses the September 30, 2026 report from the FDA's Center for Drug Evaluation and Research (CDER). The [proposal](Rajesh_Singh_CSCI_E83_Project_Proposal.ipynb) and its HTML copy use the June data and remain as submitted.

## Reproduce the results

To rerun the notebook offline, install the dependencies and choose **Restart Kernel and Run All**. The first calculation cell includes the PDF, review notes and compressed analysis code. The appendix shows the code in full.

To rebuild the notebook, HTML and tables from the source files, use Python 3.13 and run these commands in PowerShell from `Project`:

```powershell
& ..\.venv\Scripts\python.exe -m pip install -r .\requirements-lock.txt
& ..\.venv\Scripts\python.exe .\build_report.py
& ..\.venv\Scripts\python.exe -m pytest -q
```

The builder checks the PDF against the [source manifest](data/source/cder_aa_2026-09-30.manifest.json). It runs the notebook in an empty directory and compares its results with a separate run of the project modules. Both runs use seed `20260930`.

## Follow a result back to the FDA report

The [study design](docs/superpowers/specs/2026-12-11-cder-five-year-design.md) explains the selection rules. The [glossary](GLOSSARY.md) defines the outcomes.

- [Five-year outcomes](results/outcomes.csv) summarizes the [selected records](results/primary.csv), one per established ingredient or combination name.
- [Analysis summary](results/analysis_summary.json) gives the audit counts, effect sizes, frequentist and Bayesian estimates, and sensitivity results.
- Use `source_id` to find an approval in the [original rows](results/raw_rows.csv). For example, `p14-r07` means page 14, approval row 7. The [exclusions](results/exclusions.csv) and [same-day ties](results/ties.csv) explain selection decisions.
- The [checklist](results/checklist.csv) lists ten cases and their same-day alternatives. The [retrospective](docs/retrospective.md) explains what the checks establish.

## Record a document check

Edit [data/verification.csv](data/verification.csv). The build regenerates `results\checklist.csv` and leaves your notes alone. Only copy the checklist into `data\verification.csv` if that file does not already exist.

Keep the source ID, application, ingredient, indication and approval date together. In `action_document_url`, link to the specific FDA decision or Federal Register notice. Describe what you checked in `review_note`. Set `verification_status` to `verified` for a match or `discrepancy` for a conflict. Leave unfinished checks `pending`. Investigate conflicts before submission, then rebuild.

The builder checks the record identity, URL format and presence of a note. It never opens the link or confirms the decision.
