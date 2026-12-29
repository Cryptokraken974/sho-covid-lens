# Were the 84 adverse events included?

[Interactive dashboard](https://djsho.eu/covid19/pfizer-events/) · [Aggregate CSV](https://djsho.eu/covid19/pfizer-events/events.csv) · [Diary audit](DIARY_AUDIT.md)

**All 84 dated events have a unique match in the Pfizer C4591001 S1 safety analysis file and in a printed sponsor case listing.** The 64 events at ages 16+ appear in S1 appendix 16.2.7.4.1. The 20 events at ages 12–15 appear in the later S211 appendix 16.2.7.2.1. We do not infer that the later appendix accompanied the initial adolescent review. The case listings and analysis data share a sponsor. They verify documentation, without independently adjudicating symptoms or causality.

## What counts as a match

1. Rebuild the [original cohort](../scripts/pfizer_diaries.py) using participant, weekly symptom, daily symptom and temperature files. Find 686 dose weeks among 649 people with seven missed days and all 11 weekly symptom summaries coded negative. No one can be assigned to these weeks solely from the absence of an event.
2. Select separate AE records with category ADVERSE EVENT and a complete onset date during blinded follow-up on injection date through calendar day 6. Do not assign incompletely dated onsets to a week. Do not add medication errors or the separate reactogenicity category. Match raw AE to the analysis file ADAE by participant and numeric sequence. Check category, coded term, onset, end, seriousness, grade, investigator attribution and outcome. Check administered arm against assignment, dose number, analysis date, grade and attribution. [Code](../scripts/pfizer_events.py) · [Results and input hashes](../data/trial-integrity/pfizer_events.json)
3. Rebuild the cohort separately for the [listing check](../scripts/pfizer_serious_narratives.py). Verify verbatim and coded terms in ADAE, then require a unique printed match on participant, onset date, serious status and combined coded and reported terms after normalizing letters and digits. Reassemble wrapped columns using text coordinates. Two serious events and four other events also match a selective narrative collection. Its remaining gaps do not imply absence from the complete listings. [Record checks and file hashes](../data/trial-integrity/pfizer_serious_narratives.json)
4. Recalculate elapsed minutes using the dose-specific clock and the onset time, allowing for calendar date changes. All 57 values agree with the sponsor time field. All four events at exactly 30 minutes have the immediate flag. Twenty-seven entries lack an onset time. Four of those share the injection date, so we cannot order them relative to injection. No times were imputed.

## Recount using all eligible trial records

Count distinct participants in each analysis group from dose 1 through one month after dose 2. Repeat through blinded follow-up, which ends at different times for different people. Use the [S1 guide, p. 84](https://icandecide.org/wp-content/uploads/2022/03/125742_S1_M5_c4591001-A-adrg.pdf#page=84) vaccination phases 1 and 2, then 1, 2, 3 and 99. Cross-check the main group against separate [safety table rules](../scripts/pfizer_safety_tables.py). Apply the same rules a second time after deleting only the 84 linked event rows. The denominators and all other events remain fixed. This is a check on the contribution of the records, not an estimate of events that went unobserved.

All pairs show vaccine vs placebo. The printed and recalculated overall numerators agree in each of the six comparisons.

| Reporting group | Participants | Events / people in audit | Month 1 | Without 84 | Blinded | Without 84 |
|---|---:|---:|---:|---:|---:|---:|
| [Main 16+, FDA Table 25](https://www.fda.gov/media/152256/download#page=57) | 21,926 vs 21,921 | 60 / 30 | 6,617 vs 3,048 | 6,599 vs 3,041 | 6,947 vs 3,568 | 6,930 vs 3,562 |
| [Ages 12–15, EMA Tables 24–25](https://www.ema.europa.eu/en/documents/variation-report/comirnaty-h-c-5735-ii-0030-epar-assessment-report-variation_en.pdf#page=41) | 1,131 vs 1,129 | 20 / 5 | 68 vs 67 | 65 vs 66 | 72 vs 71 | 69 vs 70 |
| Stable HIV 16+, [Pfizer](https://phmpt.org/wp-content/uploads/2021/12/STN-125742_0_0-Section-2.7.4-summary-clin-safety.pdf#page=76) and [FDA Table 41](https://www.fda.gov/media/152256/download#page=91) | 100 vs 100 | 4 / 3 | 26 vs 13 | 24 vs 12 | 29 vs 15 | 27 vs 15 |

Of 38 people, 32 contribute to the first count only through these events. The other six still have qualifying records. That number rises to nine through blinded follow-up. Forty-five of the 60 main-group events fall under terms in [FDA Table 30](https://www.fda.gov/media/152256/download#page=63). All 20 any-grade and 20 grade 3 or higher counts match. The overview in Table 25 separates grades 3 and 4. Counting only grade 3 in Table 30 would miss one severe diarrhoea and one severe arthralgia participant.

Seriousness is separate from intensity. Both serious records involved hospitalization, and one was grade 3. Investigators assessed both as unrelated. Removing them changes serious-event counts from 127 vs 116 to 126 vs 115 and from 268 vs 268 to 267 vs 267 in the main group. We checked the precise coded terms in [Pfizer Table 39](https://icandecide.org/wp-content/uploads/2023/04/125742_S1_M5_5351_c4591001-interim-mth6-report-body-1.pdf#page=248) and [Table 14.166](https://icandecide.org/wp-content/uploads/2023/04/125742_S1_M5_5351_c4591001-interim-mth6-report-body-1.pdf#page=1412). Acute myocardial infarction and myocardial infarction have separate rows.

## Two unresolved reporting details

- [FDA Table 24](https://www.fda.gov/media/152256/download#page=57) prints 81 / 2,191 and 0.4% for immediate events after placebo dose 1. The printed fraction gives 3.7%. The reconstructed denominator of 21,921 gives 0.37%. A missing digit is plausible. For dose 2, require two documented doses of the same product during blinded follow-up. All four numerator counts match.
- [FDA adolescent Table 15](https://www.fda.gov/media/149528/download#page=24) reports 64 vs 66 participants with nonserious events. The file gives 66 vs 66. Excluding two vaccine recipients who also experienced serious events yields 64 vs 66. The table does not specify that rule. None of the five adolescents in this audit had a serious event in that window. [Youth checks](../data/trial-integrity/pfizer_youth_safety.json) · [Main population checks](../data/trial-integrity/pfizer_safety_tables.json)

## Reading the export

Age is recorded at enrollment. Each CSV breakdown is separate. Events may repeat within people. People are distinct within each row. Eligible counts refer to people with negative weeks and weeks counts dose weeks. Highest assigns each person their maximum recorded severity across the 84. Each term occurring fewer than three times has one pooled count with both arm columns blank. The separate group denominators and recounts refer to the full safety populations. The selected diary subset cannot support a causal or randomized arm comparison. The original symptom answers are still missing.

## Reproduction

Run from the research directory in an environment with the clinical number-check dependencies, zstd and Poppler. Follow the [diary input instructions](DIARY_AUDIT.md). Use the restricted S1 files, including pfizer-adae.xpt or its zstd equivalent. The listing verifier also requires the exact sponsor PDFs under pfizer-verification with owner-only permissions. See its module header for filenames and the JSON for digests. Keep the source files outside the public tree. Only aggregate outputs are published.

```sh
python -m scripts.pfizer_events "$RESTRICTED" > events-check.json
python -m scripts.pfizer_serious_narratives "$RESTRICTED" > listings-check.json
cmp events-check.json data/trial-integrity/pfizer_events.json
cmp listings-check.json data/trial-integrity/pfizer_serious_narratives.json
python -m scripts.pfizer_safety_tables "$RESTRICTED" > safety-check.json
python -m scripts.pfizer_youth_safety "$RESTRICTED" "$RESTRICTED/pfizer-day0" "$RESTRICTED/trial-integrity-20261229"
python -m unittest discover -s tests -p 'test_pfizer*.py'
```
