# Heart attacks from day 0

[Dashboard](https://djsho.eu/covid19/heart-attacks/) · [Aggregate CSV](https://djsho.eu/covid19/heart-attacks/heart-attacks.csv) · [Earlier review of 84 events](PFIZER_EVENTS.md)

## Two hospitalizations

The [case audit](../scripts/pfizer_mi_cases.py) starts with the same 84 dated events from 686 missed diary weeks. It links the two serious events to the administered product, injection clock, onset clock, supporting sponsor profiles, adverse-event analysis, supplemental attribution and medical history files. The investigators judged both unrelated. Both were marked resolved.

* **NSTEMI after Pfizer dose 2.** Onset was the next day, roughly 25 hours later. The recorded alternative was three-vessel coronary disease. Coronary disease and other cardiovascular risk factors were already in the medical history. The start and end times match to the minute. Hospital length of stay and the clinical course cannot be inferred from that time pair.
* **Fall after placebo dose 2.** Onset was the next day, roughly 21 hours later. The fall’s explanation repeats the term. The simultaneous injury has a separate explanation referring to hypotension. That medical history is documented. The available record does not establish a mechanism for the fall.

The event files share a sponsor. File agreement establishes how the events were recorded. It cannot determine whether a particular exposure contributed to an event. See [WHO guidance](https://iris.who.int/bitstream/handle/10665/340802/9789241516990-eng.pdf#page=19). The [public result](../data/trial-integrity/pfizer_mi_cases.json) gives a broad age band and rounded hours. Individual medical histories, identifiers, event dates and clock readings stay out of public downloads.

## Day-zero analysis

Start on the first injection date. Use the original treatment assignment for randomized participants with a documented first injection, including anyone who missed dose 2 or was excluded from an efficacy analysis. This does not cover undosed participants. Count people with at least one acute myocardial infarction or myocardial infarction preferred term. Count records separately and retain lower-level labels. No MI record in either dated series had a partial onset date or coincided with a blinded injection date. A cardiac arrest, myocarditis, ischemia or chest pain alone does not establish an infarction.

| Cumulative from first dose | Pfizer vaccine vs placebo | Moderna vaccine vs placebo |
|---|---:|---:|
| Participants dosed | 23,161 vs 23,159 | 15,180 vs 15,166 |
| Day 0 | 0 vs 0 | 0 vs 0 |
| Days 0–6 | 0 vs 0 | 0 vs 0 |
| Days 0–13 | 1 vs 2 | 1 vs 1 |
| Days 0–27 | 2 vs 3 | 1 vs 2 |
| Days 0–55 | 3 vs 7 | 5 vs 4 |
| Blinded follow-up | 10 vs 12 | 11 vs 15 |
| Serious during blinded follow-up | 10 vs 10 | 10 vs 15 |
| Fatal outcome recorded for the MI | 0 vs 2 | 2 vs 4 |

The common [window calculator](../scripts/mi_windows.py) retains partial follow-up. The column reached_end counts people whose recorded follow-up reaches a fixed endpoint. Never interpret a shorter record as confirmation of event-free follow-up through the nominal endpoint. For the overall MI rate, count one calendar day for each date from dose 1 through first recorded MI or end of blinded observation inclusive. Report person-days and multiply cases per day by 36,525,000 for rates per 100,000 person-years. The [comparison functions](../lens/trial_comparison.py) use Newcombe score intervals for differences of crude proportions and exact conditional Poisson intervals for rate ratios. The latter compare events per observed time assuming independent Poisson counts. Missing diagnoses, differential follow-up and informative censoring remain possible.

The calendar clock restarts on dose 2 for the last-dose table. Each event goes to exactly one last-dose interval. Only recipients of dose 2 enter its denominator. This is a selected, exploratory comparison. For Moderna, days 7–27 after dose 2 gave 4/14,727 vs 0/14,635, a difference of +27.2 per 100,000 (95% interval −3.9 to +69.8). There was no correction for multiple comparisons. Within days 0–27 after either dose, counts were 3 vs 4 for Pfizer and 5 vs 2 for Moderna. The [FDA Moderna review, p. 76](https://www.fda.gov/media/156342/download#page=76) uses the latter clock.

## Checks beyond the preferred terms

* [Pfizer](../scripts/pfizer_mi.py) · [Output](../data/trial-integrity/pfizer_mi.json). The S1 cutoff is March 13, 2021. Compare [FDA table 44](https://www.fda.gov/media/152256/download#page=104) using its own safety population. The broader [sponsor search, p. 284](https://phmpt.org/wp-content/uploads/2021/12/STN-125742_0_0-Section-2.7.4-summary-clin-safety.pdf#page=284) also included acute coronary syndrome and coronary artery occlusion. Its 11 vs 17 records represent 11 vs 15 people. The summary describes all vaccine cases as resolved. One MI was still marked recovering with no end date in the four S1 event and analysis files examined. A later update could reconcile this. The case is distinct from the diary-week NSTEMI.
* [Moderna](../scripts/moderna_mi.py) · [Output](../data/trial-integrity/moderna_mi.json). The blinded period ends individually, capped at March 26, 2021. The underlying trial extract goes through May 4. Check the S3 raw and analysis files, the later S27 event release, sponsor tables and [updated Part A registry](https://clinicaltrials.gov/study/NCT04470427?tab=results). Later registry counts are higher for some serious terms. Without linkage we cannot determine whether they represent extended follow-up, revisions or overlap.
* **Review wording.** Recalculate all six windows after dropping the Pfizer placebo record labelled old infarction and adding one serious Moderna vaccine-arm record explicitly describing NSTEMI under the broader acute coronary syndrome code. The latter matches both event releases and the analysis record. Another report of nausea refers to an MI in a person already counted. The alternative blinded totals are 10 vs 11 and 12 vs 15. Neither adjustment changes the first 28 days after dose 1. This is a sensitivity analysis, with no independent clinical adjudication.
* **After unblinding.** Keep original assignment for the audit trail only. Pfizer adds 4 vs 2 and Moderna adds 5 vs 7. Both Pfizer and all seven Moderna cases originally assigned placebo followed active crossover vaccination. Two and three respectively occurred within 28 days of a crossover dose. People choosing crossover and their time at risk differ from the original groups. No untreated concurrent comparison is implied. Counts through the available releases are 14 vs 14 and 16 vs 22 respectively.

## Why AstraZeneca stays separate

[Code](../scripts/az_mi.py) · [Output](../data/trial-integrity/az_mi.json) · [EU registry](https://www.clinicaltrialsregister.eu/ctr-search/trial/2020-005226-28/results) · [US registry](https://clinicaltrials.gov/study/NCT04516746?tab=results) · [Two-year publication](https://pmc.ncbi.nlm.nih.gov/articles/PMC11359581/)

The final D8110C00001 safety groups by treatment received include 21,587 vaccine and 10,793 placebo recipients. Two serious terms give 27 vs 7 and 12 vs 10. For each arm the number of people is at least the larger term count and at most the sum, giving 27–39 vs 10–17. The possible risk-ratio range 0.79–1.95 reflects unknown overlap only. The table does not give compatible person-time, individual dates or a full nonserious count. The initial blinded fatal list explicitly names no MI and includes unspecified deaths.

All 732 serious terms agree across the registries. Their event sums match the full study totals despite a blinded-period label. Summing fatal diagnoses also exceeds reported deaths, so the four vs three MI-associated death entries cannot automatically be treated as seven distinct deaths. The MI row counts cannot be assigned reliable day-zero windows. We do not pool these data with the other trials.

## Reproduction and exports

From the research directory, use the clinical dependencies, zstd and Poppler. See the [day-zero scripts](../scripts/pfizer_day0.py) and module headers for required source files. Keep the restricted inputs and original case profiles outside the repository. The case verifier uses the same protected PDF as the earlier audit, S1 SUPPAE and the 159,604,960-byte S1 MH transport file in pfizer-verification/pfizer-mh.xpt.zst. Digests are checked before analysis.

```sh
python -m scripts.pfizer_mi_cases "$RESTRICTED" > cases-check.json
python -m scripts.pfizer_mi "$RESTRICTED" > pfizer-check.json
python -m scripts.moderna_mi "$RESTRICTED" > moderna-check.json
cmp cases-check.json data/trial-integrity/pfizer_mi_cases.json
cmp pfizer-check.json data/trial-integrity/pfizer_mi.json
cmp moderna-check.json data/trial-integrity/moderna_mi.json
python -m scripts.az_mi "$PUBLIC_INPUTS" --download
python -m unittest discover -s tests -p 'test*mi*.py'
```

The CSV contains overlapping views. Never sum across windows, preferred terms or sensitivity analyses. Rates in the first-dose and wording rows use people with MI. The ratio is repeated for both arm rows for ease of filtering. For the descriptive post-unblinding rows, dosed refers to the original cohort. No post-unblinding rates are calculated. The AstraZeneca combined row leaves unique people blank and gives bounds. Blank fields mean unavailable or inapplicable.
