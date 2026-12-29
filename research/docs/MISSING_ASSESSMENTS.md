# Missed assessments and deaths

[Open the dashboard](https://djsho.eu/covid19/missing-assessments/) · [First-dose definitions](TRIAL_DAY_ZERO.md)

## Interpretation

This is a post hoc investigation of an imbalance first found in the [P301 reporting audit](../data/trial-integrity/reporting.json). All nine deaths appear in the trial data. The missing items concern scheduled reaction diaries and samples. No trial randomized people to miss assessments. Never use these small, selected groups to estimate a causal effect of vaccination, compare products or infer intent.

| Moderna Part A, original assignment | Vaccine deaths / people | Placebo deaths / people | Vaccine / placebo observed days |
| --- | ---: | ---: | ---: |
| Any qualifying flag | 8 / 1,921 | 1 / 2,174 | 283,948 / 314,087 |
| No matching flag | 8 / 13,259 | 14 / 12,992 | 1,925,716 / 1,851,606 |
| All dosed | 16 / 15,180 | 15 / 15,166 | 2,209,664 / 2,165,693 |

One further placebo death occurred after recorded study exit and before disclosure under the date rule. Including it reconciles the 16 vs 16 count without changing the flagged group. Crossover and varying observation undermine a placebo interpretation after unblinding. No interval accounts for choosing this question after inspecting data.

## Moderna P301 S3

[Clinical and timing checks](../scripts/moderna_assessments.py) · [Results](../data/trial-integrity/moderna_assessments.json) · [Deviation and diary checks](../scripts/assessment_reasons.py) · [Results](../data/trial-integrity/assessment_reasons.json)

1. Select valid randomized first-dose participants. Link ADSL to DM, EX and the analysis deviations. Count all deaths from injection day through the earlier of AP01EDT and 26 March 2021 inclusive. Use ADDV Part A, significant missing endpoint assessments. The first screen uses the period label, including dates outside follow-up. First dates precede dose one for 66 vs 83 participants and follow the end for 3 vs 17. Restricting to a gap within the observed period gives 8 / 1,874 vs 1 / 2,103.
2. Link deviation sequence numbers to DV and SUPPDV. Separate the deviation reference date, the decision-note date, the significance classification and the instruction about retaining observations. Decisions can follow death. They do not date initial knowledge. Our stricter review check requires review by the end of observation and strictly before death. Review timing can itself introduce selection.
3. Check six post-dose diary periods and two clinic flags against ADAR, FACE and VS. Separate missing symptoms and temperature from measurements of vital signs. For laboratory gaps, check IS and MB for results in the corresponding specimen class and on the same recorded day. Multiple tests, specimens or visits may share a date. Neither a reason on an undated record nor a same-day result resolves the specific omission. See the [later protocol description](https://cdn.clinicaltrials.gov/large-docs/27/NCT04470427/Prot_000.pdf#page=96). It cannot establish which procedure staff followed in an individual visit.
4. Require the fatal event records to agree on seriousness, date and death status. Check coded and reported terms in the raw and analysis files after normalizing whitespace. Group co-recorded terms within a person. Match each of the 31 blinded deaths uniquely against the [FDA review, Table 37 and footnotes b and e](https://www.fda.gov/media/156342/download#page=80) by arm, age, sex, dose count and relative day. The FDA counts the most recent injection as day one. A matching tuple corroborates the record but cannot independently verify a cause of death. Two raw histories of fatal events say pending autopsy. One corresponding FDA entry gives head injury with a subsequent update to toxicity to various agents. One cause remains unknown. Preserve both the original and updated distributions. Do not infer the substance, mechanism, or intent.
5. Check DD autopsy status, serious-event intervals and dated hospital contacts. Neither absence of a hospital record nor a gap before onset rules out illness. Count all six baseline RSKF indicators separately from general history. Match 176,395 general rows by participant and sequence across MH and ADMH, checking coded terms and ongoing status. Require an ongoing condition’s reference date to be at or before dose one. Count exact coded terms once per person. Diagnoses can overlap. A narrow screening definition can miss ongoing disease.
6. Release pooled clinical margins without person rows, exact dates, case narratives, or record identifiers. A person may appear in multiple condition rows. Only the eight second-dose recipients contribute to the second-dose chart. There is one placebo death in the subgroup, so we avoid linking clinical characteristics to arm.

## Time and uncertainty

Each person contributes one observation per calendar day from dose one through the last observed day, including death. For a first gap at elapsed day g, observation after the gap begins at g plus the selected delay. Bound the split within observed days. All earlier days stay in the other interval, as do all days without a flag. Each death and person-day belongs to exactly one interval. The two intervals can contain the same person. For a fixed start day, instead select people still observed with a strictly earlier gap and count subsequent deaths including that start day. The landmark rows overlap and must never be added together. See [why timing matters](https://pubmed.ncbi.nlm.nih.gov/37037013/).

Crude counts per 100,000 divide deaths by people. Rate ratios divide each arm’s deaths by observed person-days before comparing rates. The [exact conditional interval](../lens/trial_comparison.py) inverts binomial tails given the total under independent Poisson rates. No artificial event is added for a zero count. The intervals describe count uncertainty under that model, without adjustment for multiple searches, site dependence, selection, ascertainment or time-varying prognosis. The broad range after a first gap reflects just one placebo death. A different testing schedule or response to illness could also affect who receives a flag.

## Other trials

- [Pfizer C4591001 S1 code](../scripts/pfizer_assessments.py) and [results](../data/trial-integrity/pfizer_assessments.json). Use six explicit deviation terms, then include missed illness visits. Separate same-day events. Compare with two consecutive missing diary days in the monitored subset, using ten daily symptom fields per dose. A fully missed week can coexist with negative CE summaries. The temperature, unplanned assessment and later medication checks do not determine the summary derivation rule. The [reviewer guide](https://phmpt.org/wp-content/uploads/2022/05/125742_S1_M5_c4591001-S-csdrg.pdf#page=21) and define file do not justify assuming no symptoms. A complete audit needs the derivation code, alternative observations and an audit trail.
- [AstraZeneca code](../scripts/az_assessments.py) and [results](../data/trial-integrity/az_assessments.json). Ten registry records were screened. Compare D8110C00001 [US results](https://clinicaltrials.gov/study/NCT04516746?tab=results) with the [EU tables](https://www.clinicaltrialsregister.eu/ctr-search/trial/2020-005226-28/results). The difference between substudy enrollment and an analysis denominator does not count missed diary days. [Figure 2 in the follow-up report](https://www.mdpi.com/2076-393X/12/8/883) omits one participant from its mortality analysis because of a partial death date. It does not show a missing diary or omission from the safety totals. Establishing temporal order requires linked participant records.

## Reproduction

Run from the research directory in the environment specified in [the day-zero guide](TRIAL_DAY_ZERO.md). Use Poppler’s pdftotext and zstd. Keep owner-only inputs outside the repository. Each output lists its sources. Use the FDA release file IDs and verify the input digests before calculation. The Moderna scripts use the day-zero tree plus P301 S3 MH, ADMH, ADAE, DD, HO, SUPPDV, ADAR, FACE, VS, IS and MB in the root or the subdirectories accepted by the loaders. Pfizer uses S1 ADSL, DV, CE, FACE and VS. Keep registry snapshots and the EU results HTML for the AstraZeneca check. The registry script writes its aggregate to the data directory.

```sh
python -m scripts.moderna_assessments "$INPUT" "$FDA_REVIEW_PDF" > moderna_assessments.json
python -m scripts.assessment_reasons "$INPUT" > assessment_reasons.json
python -m scripts.pfizer_assessments "$INPUT" > pfizer_assessments.json
python -m scripts.az_assessments "$REGISTRY" "$EU_HTML"
python -m unittest discover -s tests -p 'test*assess*.py'
```

Compare outputs to the four JSON reports in [trial-integrity](../data/trial-integrity/). The public website uses these files alone. No clinical input or remote processing is required to browse it.
