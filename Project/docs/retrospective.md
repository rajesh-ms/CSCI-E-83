# September report: review and retrospective

The September PDF listed 354 approvals. Counting rows in the tables and in the page text gave the same total on each of the 18 pages. Of the 213 approvals in the study period, 115 entered the primary analysis. Recalculating the four conversion counts from September gave the same counts as the June proposal.

## What the review caught

A source ID alone could attach a review to the wrong approval. The builder now checks the application, ingredient, indication and approval date as well. It also rejects links to agency homepages.

The audit tables now preserve the reported brand even when the proprietary-name analysis uses the ingredient as a fallback. The opening summary uses the therapy and era labels to find the later non-oncology count, so changing the row order no longer changes the summary.

Only the primary analysis tested alternate same-day records. The reported range covers the comparisons in the table. The [tie ledger](../results/ties.csv) lists all candidates, including those in the other cohorts.

## What the rerun established

The notebook reproduced the exported JSON and three figures in an empty directory after the test cleared saved outputs and blocked Python network connections. The HTML needed its own check: the notebook ran offline even when the HTML still referenced external scripts. The reading copy now contains three embedded images, six static tables and no scripts.

All 91 project tests passed, including the offline rerun. Jupyter issued one Windows event-loop compatibility warning. No notebook cell failed. The June proposal remains unchanged.

## What still needs judgment

The estimated decline was 8.0 percentage points. The 95% bootstrap interval ran from a 26.1-point decline to a 10.0-point increase. Only two of the 16 later non-oncology approvals converted within five years. With so few cases, it pays to check individual decisions early.

At the first build, all ten [checklist](../results/checklist.csv) entries were pending. The [review notes](../data/verification.csv) now mark all ten verified, with different levels of evidence. Some notes rely on indexed text. The VYONDYS 53 entry cites the original CDER listing, so it does not independently confirm that status. For ZYDELIG, the FDA approved the label change on February 18, 2022. Formal withdrawal took effect on May 26, 2022. Neither date changes the five-year outcome.

For an independent audit, check the original decisions and the linked same-day alternatives, then follow the [annotation instructions](../README.md). Rerunning the notebook reproduces the recorded labels without checking their sources.
