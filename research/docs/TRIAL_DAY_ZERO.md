# Vaccine trials from day 0

[Dashboard](https://djsho.eu/covid19/trial-day-zero/) · [All comparisons (CSV)](https://djsho.eu/covid19/trial-day-zero/comparisons.csv) · [Earlier file inventory](TRIAL_NUMBERS.md)

This 29 December 2026 audit asks what was recorded starting on injection day in C4591001 phase 2/3, mRNA-1273 P301 and D8110C00001. It examines one pivotal trial per product. The cohorts, age distributions, case definitions and observation windows differ. Do not rank products by these contrasts. The public exports contain aggregate checks and input references only.

## Main comparison

Count each person once per outcome, in their original assigned arm, from the calendar date of the first dose through the last blinded date inclusive. An illness on day 0 can reflect infection before vaccination. A same-day event can precede injection. Days 0–6, 0–13 and 0–27 contain 7, 14 and 28 calendar days. Each is capped at the individual end of blinded follow-up. Treatment assignment, product received, analysis eligibility and dates are separate variables.

| Blinded observation from dose one | Vaccine / placebo | Cases | Reported adverse events | Serious events | All deaths |
|---|---:|---:|---:|---:|---:|
| Pfizer, all dated doses | 23,161 / 23,159 | 132 / 1,032 | 7,057 / 3,627 | 272 / 269 | 16 / 15 |
| Pfizer, outside evaluable set | 906 / 749 | 44 / 124 | 298 / 178 | 26 / 29 | 3 / 2 |
| Moderna, all valid dosed | 15,180 / 15,166 | 75 / 844 | 5,736 / 6,065 | 265 / 288 | 16 / 15 |
| Moderna, outside per-protocol set | 893 / 1,002 | 18 / 74 | 337 / 405 | 41 / 42 | 4 / 3 |
| AstraZeneca, published dosed analysis | 21,583 / 10,797 | 374 / 370 | Different window | Different window | Different window |

Counts refer to affected participants. The ordinary adverse event column uses the raw AE category ADVERSE EVENT by onset. Solicited reactions and medication errors are coded separately. The serious column uses AESER=Y across categories. Columns overlap. Diary entries absent from the AE file cannot be recovered by adding its reaction rows. Trials followed nonserious and serious events for different lengths of time. A reported event can be unrelated to treatment. Deaths use the recorded date of death regardless of cause, including days 0–13, with no delay. An event with a later fatal outcome is not itself a date of death.

**Incomplete records.** Undosed people have no first-dose clock. The separate randomization analysis includes available outcomes for them, with no imputed vaccine exposure or invented case follow-up. The age and prior infection filters used in headline publications are not used in the broad day 0 calculation. The efficacy-set comparisons change membership alone, retaining the day 0 clock. Conditioning on a later dose, illness or deviation breaks the original randomized comparison. Some people were excluded precisely because they became ill or died. The comparison cannot show that an outcome was suppressed.

## Arithmetic and uncertainty

The [calculation module](../lens/trial_comparison.py) uses the fraction with an observed event among people entering each comparison. Crude efficacy is 1 − (vaccine fraction / placebo fraction). The absolute difference is 10,000 times the difference in proportions. We use 95% Newcombe hybrid score intervals based on two Wilson intervals without continuity correction, and log risk-ratio intervals for nonzero counts away from the boundary. Efficacy intervals reverse the ratio limits. No continuity correction or artificial event is added. A zero placebo fraction makes the ratio undefined. Repeated enrollment records are a sensitivity count only and receive no interval. Small counts give unstable intervals. These exploratory checks do not adjust for multiple comparisons, clustering, underreporting or unequal observation.

For the individual-file time comparison, count days through the first qualifying case or censor date inclusive. The rate reduction uses those sums by arm, without fitting sponsor models or reproducing site-specific testing opportunities. Recorded follow-up dates cannot establish continuous medical contact. Crude and person-time estimates can both be biased if illness or risk affects exit. In particular, a non-event with short observation contributes to the denominator in the crude calculation. No protected time is allocated before vaccination.

[Independent follow-up check](../scripts/trial_retention.py) · For all valid dosed assignments, each person contributes days through their individual blinded endpoint, including their death day. The risk set at the start of day d includes those whose last day is at least d. The Kaplan–Meier survival product uses each day’s deaths divided by its starting risk set before removing same-day censorings. Later risk estimates require noninformative censoring. Person-year rates use 365.25 days. Rate ratio intervals invert the conditional binomial distribution of arm deaths given the total under independent Poisson rates. These intervals address sampling uncertainty only. Date matches in the exit table use priority death, day before unblinding, study exit, data cutoff, day before period two. This is a date partition, not an attribution of motive.

## Pfizer

[Input references and counts](../data/trial-integrity/pfizer_day0.json) · [FDA clinical review, pp. 40–41, 51–52](https://www.fda.gov/media/152256/download#page=40) · [S1 guide](https://phmpt.org/wp-content/uploads/2022/03/125742_S1_M5_c4591001-A-adrg.pdf)

- Among 46,441 phase 2/3 assignment records, 12 are repeat enrollment records and 109 further people lack a first-dose date. The 46,320 dated assignments include three with a blank first product. The separate [mortality explorer](https://djsho.eu/covid19/mortality/) requires a known first product, explaining its 46,317. Its blinded mortality counts agree. Six identified first products differ from assignment.
- VAX101DT through BDCSRDT includes all dated first injections. STCSRDT extends through available follow-up to 13 March 2021. ADC19EF positive C19ONST onsets determine symptomatic cases. No reliable full open-label case series was identified. Across all ages, 543 vs 620 people had unknown or indeterminate illness records. Counting every such illness as positive gives 675 vs 1,635 after removing overlap. That deliberately extreme scenario cannot establish infection.
- Replaying eligibility, oversight, product or dose spacing, early unblinding and important deviations reproduces the evaluable flag. Table 12 uses ages 16+ and counts 240 vs 58 important-deviation exclusions. Including adolescents produces 240 vs 60, the numbers in the narrative. This arithmetic does not establish how the text was written.
- Across 37,113 DV rows, sequence, category, coded term and start dates match ADDV. Of those excluded for important deviations at ages 16+, a product-deviation date matches for 203 vs 23. The 110 vs 0 unsuitable-product and 76 vs 3 incorrect-dose flags are documented issues. The FDA discusses temperature and dilution problems. These codes alone cannot establish the exact error in each injection.
- An exploratory cluster links 52 vaccine assignments at a single site on one dose date to both a medication error and a wrong-dose deviation that day, with recorded unblinding eight days later. The 52 contribute 416 blinded person-days in total. Two had adverse events by blinded close, 12 across all recorded follow-up. None had a reported serious event or death. The logs do not establish which individual knew which assignment earlier.
- The Table 20 reconstruction reproduces 128 vs 998 first cases and 21,385 vs 21,315 at risk. Placebo time rounds to 7.873 vs 7.874 thousand person-years in the review. The strict blinded calculation ends before unblinding. Counting the disclosure date adds 1 vs 9 first cases to the broad calculation. The later 19 vs 19 deaths include crossovers. Two placebo-assigned participants died on or after a later trial dose.
- The date-only estimate drops incomplete dates. The AE upper counts add people whose incomplete date could overlap the window. Removing known earlier clock times retains missing or equal times. Through the blinded endpoint, the assigned groups include 1 vs 1 deaths from the separate HIV cohort.

## Moderna

[Input references and counts](../data/trial-integrity/moderna_day0.json) · [FDA review pp. 39 and 47](https://www.fda.gov/media/156342/download#page=39) · [Analysis plan](https://cdn.clinicaltrials.gov/large-docs/27/NCT04470427/SAP_001.pdf) · [Reviewer guide](https://fdahhs.ent.box.com/s/3psctdrfhsuz9cmyzufi57z78faps9d9/file/2204342435932)

- Of 30,423 enrollment records, eight lack valid randomization flags including five dosed records. The exposed set includes 30,346 of 30,415 valid assignments. TR01SDT through AP01EDT is capped at 26 March 2021, using that cutoff for 320 missing period ends. The 69 undosed assignments have no first-dose case surveillance. In 39 records the randomization date precedes dose one. Our time starts at injection, removing 159 vs 94 pre-dose days relative to the recorded start variable for TTCVDC4.
- The broad endpoint counts dated adjudicated COVIDA cases. Applying trial prior-infection censoring gives 74 vs 841 rather than 75 vs 844. Applying the delayed start and per-protocol population gives 55 vs 744. The first 28 days include 12 vs 34 cases and 2 vs 2 deaths, all outside that efficacy set. The per-protocol flag, Table 15 and the Table 10 subtraction give 14,287 vaccine participants. The Table 10 cell prints 14,297.
- Of 82,100 raw DV rows, 61 omitted in ADDV belong to 58 screening failures. Part A significant deviations can include screening issues and differ from the narrower major-deviation exclusion rule. Seven accidental-unblinding entries involve five participants. Stopping before their first recorded deviation leaves serious events and deaths unchanged.
- [Reporting check](../data/trial-integrity/reporting.json) · Code I12.01 means that site staff reported a serious event or event of special interest beyond the 24-hour limit. We counted Part A flags, then repeated the count requiring dates inside the blinded interval (28 vs 219 people). Some deviations tagged Part A fall outside its date boundaries. A COVID-19 AE in the same participant can suggest a timing check, but overlap cannot link that specific event to a late report. The deviation date is not a verified reporting timestamp.
- Among 1,921 vs 2,174 participants with missing assessment flags, 8 vs 1 died during blinded follow-up, compared with 8 vs 14 among all others. The first flag predated death by at least 28 days for 7 vs 1. These post-assignment subgroups were selected during exploration. They cannot establish a mortality effect or identify unrecorded deaths.
- The date sensitivity includes all undated AE records as potentially in-window, even if the term is blank. The main gross death count through 26 March is 21 vs 19, including a placebo death after study exit. Four additional death dates in the release give 24 vs 20 if all known dates are used without a common cutoff. No equal follow-up can be assumed. The broad post-unblinding outcomes describe available reports rather than a continued placebo contrast.

## AstraZeneca

[Aggregate checks](../data/trial-integrity/az_day0.json) · [Trial registry](https://clinicaltrials.gov/study/NCT04516746?tab=results) · [Six-month report](https://pmc.ncbi.nlm.nih.gov/articles/PMC9479753/) · [Tables 3, 5 and 9](https://www.jci.org/articles/view/160565/sd/pdf/render/3) · [Two-year follow-up](https://pmc.ncbi.nlm.nih.gov/articles/PMC11359581/)

The broadest available symptomatic comparison includes all 32,380 published dosed assignments regardless of serostatus. The source calls dose day Day 1. The published early band is less than 15 days. Individual day 0 outcomes, the excluded duplicate enrollment, individual censoring and post-exit outcomes cannot be reconstructed from totals. Four placebo assignments received vaccine, changing safety denominators. Unsolicited AE counts for the first 28 days and the two-year safety results have different observation periods. The 2 vs 5 fatal-event onsets in the early safety window cannot establish death dates. The 62 vs 33 deaths through study end include unblinded follow-up and outside vaccination.

The Table 9 crude reductions of 49.4% and 30.0% use people as denominators. The corresponding 53.8% and 60.5% rate reductions divide the published rounded incidence rates. They differ from the adjusted model estimates of 53.9% and 59.7%. Median follow-up after the second dose was 201 vs 82 days in the longer efficacy comparison. No person-time was imputed. In Table 5, 4,171 placebo participants divided by 1,470 person-years gives 2.84 per year, conflicting with 1.19. All four checked placebo rows conflict with that header. The cause and correct denominator are unresolved.

## Reproduce privately

Use Python 3.13 with the [clinical file requirements](../requirements-numbers-clinical.txt), the zstd command line tool and Poppler. From the research directory, point D to an access-restricted input directory. Use the FDA references and SHA-256 values in each aggregate result to match the release, never subject names. Use the filenames in the scripts. The Pfizer reader accepts multiple input directories. Moderna also searches the two named subdirectories in its load function. Keep raw data out of the web build.

```sh
python -m scripts.pfizer_day0 "$D" "$D/trial-integrity-20261229" "$D/pfizer-day0" > pfizer-check.json
python -m scripts.moderna_day0 "$D" > moderna-check.json
python -m scripts.trial_retention "$D" > follow-up-check.json
python -m scripts.moderna_reporting "$D" > reporting-check.json
python -m scripts.az_day0 "$AZ" --download
python -m unittest discover -s tests -p 'test*day0*.py'
```

AZ is an empty directory for public registry and journal files. The AstraZeneca script checks the PDF digests and regenerates the aggregate JSON. Leave off the download flag for local replay. Review any changed source before updating the snapshot. The site build uses only the five aggregate JSON files. No trial calculation runs in response to a web request.
