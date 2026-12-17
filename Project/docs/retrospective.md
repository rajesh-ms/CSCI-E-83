# September report: review and retrospective

The September PDF listed 354 approvals. Counting rows in the tables and in the page text gave the same total on each of the 18 pages. Of the 213 approvals in the study period, 115 entered the primary analysis. Recalculating the four conversion counts from September gave the same counts as the June proposal.

## What the review caught

A source ID alone could attach a review to the wrong approval. The builder now checks the application, ingredient, indication and approval date as well. It also rejects links to agency homepages.

The audit tables now preserve the reported brand even when the proprietary-name analysis uses the ingredient as a fallback. The opening summary uses the therapy and era labels to find the later non-oncology count, so changing the row order no longer changes the summary.

Only the primary analysis tested alternate same-day records. The reported range covers the comparisons in the table. The [tie ledger](../results/ties.csv) lists all candidates, including those in the other cohorts.

## What the rerun established

The notebook reproduced the exported JSON in an empty directory after the test cleared saved outputs and blocked Python network connections. The HTML needed its own check: the notebook ran offline even when the HTML still referenced external scripts. The revised reading copy contains seven embedded figures with text alternatives, thirteen static tables and no scripts.

The first version passed 91 tests. The revised checks also compare the saved figures with the HTML, verify the printed source against the files it lists and distinguish supplementary decisions from the original sample. The June proposal remains unchanged.

## What still needs judgment

The estimated decline was 8.0 percentage points. The 95% bootstrap interval ran from a 26.1-point decline to a 10.0-point increase. Only two of the 16 later non-oncology approvals converted within five years. With so few cases, it pays to check individual decisions early.

Ten of the 18 early non-oncology uses were HIV treatments, all converted by year five. There were no comparable HIV uses later. Setting those ten aside reduces the observed non-oncology gap from 65.3 to 37.5 percentage points. This comparison was prompted by the data and cannot isolate a policy effect.

The original ten [checklist](../results/checklist.csv) entries were initially pending. The [review notes](../data/verification.csv) now link nine selected outcomes to original letters or notices, including the full OFORTA, VIREAD and TRUVADA documents. For VYONDYS 53, an initial approval letter and a later label support continued accelerated status. The record remains in the sample as context, not a final action. The MAKENA notice supplies a tenth documented decision as a separate, purposive check. This is not an estimate of the error rate in the full file.

For ZYDELIG, the FDA approved the label change on February 18, 2022. Formal withdrawal took effect on May 26, 2022. Neither date changes the five-year outcome. The CIPRO decision addresses selected NDA 19-537 and mentions the withdrawal request for 19-858. It does not independently establish every same-day alternative's withdrawal date.

For an independent audit, check the original decisions and the linked same-day alternatives, then follow the [annotation instructions](../README.md). Rerunning the notebook reproduces the recorded labels without checking their sources.
