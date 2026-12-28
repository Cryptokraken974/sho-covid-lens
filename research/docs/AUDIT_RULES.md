# Audit rules

For Phase 2 automated checks of collected tables, see [numerical audits](NUMERICAL_AUDITS.md). For Phase 3 comparisons of collected registrations and publications, see [protocol review](PROTOCOL_REVIEW.md). For Phase 4 study selection, pooling and grading, see [evidence synthesis](SYNTHESIS.md). For Phase 5 public dates and statement reviews, see [historical analysis](TIMELINE.md). The following rules apply to the curated benchmark.

Phase 0 checks structured facts selected by a curator. Each case requests one primary check on a comparison. Arm percentages are checked separately. The software relies on supplied links and source values. Clinical interpretation remains a human judgment.

## What triggers a finding

| Rule | Structured evidence and trigger | Meaning and reviewer action |
| --- | --- | --- |
| `CORRECTION` | A linked correction notice and a superseding report with a different analyzed participant total for the comparison | `corrected` identifies this documented revision. Trace the notice to the affected rows. Compare effect estimates and intervals separately. A revised sample size alone cannot show whether an interpretation changed. |
| `FOLLOW_UP` | The same comparison has a change in event counts between reports with different data cutoffs | `review` prompts a check of follow-up completeness, censoring, endpoint definitions and updates. Preserve both versions. The algorithm cannot identify the cause of the difference. |
| `DENOMINATOR` | Compare randomized with analyzed counts within each arm of the same comparison. A difference in either arm warrants inspection. | `review` prompts inspection of missing outcomes, exclusions and the planned analysis population. Assignments and observed outcomes can legitimately have different denominators. |
| `ELIGIBILITY` | Compare a curator-assigned claim ID with the target `hcq-mortality`. | `outside_scope` keeps a different question out of this comparison. Check population, intervention, comparator, endpoint and timing before changing the link. A shared claim ID alone cannot justify pooling. |
| `RETRACTION` | Check report status and the linked retraction notice. | `excluded` keeps a retracted result out of current primary synthesis. Verify the article identity and scope of the notice. Preserve the history regardless of the reported direction of effect. |
| `PERCENTAGE` | Compute 100 times events divided by participants analyzed per arm. Round to the nearest tenth of a percent using decimal half up. Compare exactly with the reported value. | `matched` means agreement after rounding. `review` prompts a check of the source row, footnotes, rounding convention and denominator. Use only crude proportions. |

Missing required evidence leaves a check `unassessed`. For the five primary rules, `clear` means that the tested condition did not trigger on the supplied data. Neither status certifies a paper. For example, an endpoint change with unchanged participant counts lies outside the correction check.

The percentage check allows no extra tolerance. One event in 16 is 6.25%, which rounds to 6.3% under this convention. A report using ties-to-even may show 6.2% and warrant a benign explanation. Never use this check on adjusted percentages, survival estimates or weighted results.

## How to inspect a finding

1. **Verify identity.** Match the exact comparison, outcome and analysis population across documents. One registry entry may cover multiple arms. A DOI may persist across revisions.
2. **Check coverage.** Read the linked passage at its locator. Record whether the available source is metadata, an abstract, a notice, selected sections or full text. Track supplementary files independently. Do not interpret a missing count as zero or a missing notice as clearance.
3. **Repeat the calculation.** Preserve reported figures alongside recomputed ones. Record assumptions and identify calculations requiring unavailable inputs. For example, the [RECOVERY paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC7556338/) uses a log-rank mortality rate ratio. Dividing the two observed risks yields a different measure. A mismatch between these measures cannot establish an arithmetic error.
4. **Try to resolve the flag.** Look for a dated correction, a documented analysis set, an amendment or a compatible alternative explanation. Record contrary evidence and unresolved uncertainties. Determine whether an issue affects a number, a study interpretation or a broader claim. Apply the [human review policy](SCIENTIFIC_CHARTER.md#human-review-and-corrections) before release.

The [schema](../lens/schema.sql) reserves separate reviewer decisions. Use `confirm` for the precise discrepancy supported by the evidence, `dismiss` when the challenge is resolved and `defer` when evidence is insufficient. Preserve the rationale and prior decisions. Confirming a discrepancy says nothing by itself about intent.

## Boundaries for interpretation and future checks

- **Protocol changes.** Compare dated registrations, protocol versions and statistical analysis plans against enrollment, interim analyses and unblinding. Separate a documented change from evidence that investigators selected a result after seeing outcomes.
- **Masking.** Identify who knew allocation, when and for which outcome. Unreported masking remains unclear.
- **Overlap.** Inspect recruitment windows, sites, common controls and dataset identifiers. Distinguish planned reuse from suspected duplication. Avoid counting overlapping groups twice.
- **Independent verification.** Keep external tool inputs, engine revision, outputs and limits with the finding. A successful statistical replay verifies only the tested calculation under its assumptions.

The [benchmark plan](BENCHMARKS.md) gives source-linked expectations and evaluation criteria.
