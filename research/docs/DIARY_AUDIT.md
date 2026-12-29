# Pfizer diary audit and hospital comparisons

[Open the dashboard](https://djsho.eu/covid19/diary-audit/) · [Download all Pfizer filter combinations](https://djsho.eu/covid19/diary-audit/diaries.csv) · [Earlier missed-assessment audit](MISSING_ASSESSMENTS.md)

## Result and what remains unknown

In C4591001 S1, 935 vaccination weeks had seven days of explicitly missed symptom and temperature checks. For 686 of them the weekly clinical event file recorded 11 negative answers. For the other 249 it recorded 11 incomplete assessments. The first 686 belonged to 649 participants. None of the 935 contributed a dose to the [FDA review, Tables 26–29](https://www.fda.gov/media/152256/download#page=59). A different week for the same person may qualify.

We found two separate data decisions.

- **Source summaries.** Pfizer's [submission guide](https://phmpt.org/wp-content/uploads/2022/05/125742_S1_M5_c4591001-S-csdrg.pdf#page=21) describes the scheduled and additional records used to summarize reactions. No dated unscheduled symptom or temperature assessment was found inside the 935 windows. A later negative answer about medication for fever or pain appeared in 685 of 686 negative weeks and 3 of 249 weeks marked incomplete. Seven of the 685 responses came after blinded follow-up. Medication use is a separate question. These four exceptions prevent a simple one-to-one explanation. The protocol-deviation qualifiers describe classification and visit, without giving an individual cause. The [FDA's nonbinding guidance](https://www.fda.gov/media/112581/download#page=5) recommends null occurrence in its flat reporting model when data are missing and no day is positive. We could not verify an agreed alternative or a source rule explaining the negative codes. Reconciliation needs the upstream CE transformation, original transfer status, site forms and query history.
- **Analysis eligibility.** The [six-month plan](https://phmpt.org/wp-content/uploads/2022/07/125742_S1_M5_5351_c4591001-interim-mth6-sap.pdf#page=48) excludes entirely missing weeks by dose. The [analysis guide](https://phmpt.org/wp-content/uploads/2022/03/125742_S1_M5_c4591001-A-adrg.pdf#page=38) requires known values. All 7,546 negative ADCEVD records for these weeks carried KNOWVFL=N. ADFACEVD likewise gave no eligible reaction data. The ADCEVD code starts with existing CE records. The later assignment of a severity of none in the table programs runs after the known-data filter. These findings do not establish how the original CE field was created.

[Denominator code](../scripts/pfizer_derivation.py) · [All 96 numerators and eight denominators](../data/trial-integrity/pfizer_derivation.json). For the FDA comparison use the original safety criteria, eligible age and phase, recorded product, unblinding and known-response flags. Of 686, 54 fall outside the age rule, 54 outside the HIV rule, 578 meet the participant rules and 577 the arm and dose rules. Zero pass the final known-value test. We reproduced the table totals from released analysis flags. This does not independently establish each original response, severity or date.

## Independent calculator

[Source code](../scripts/pfizer_diaries.py) · [Public results](../data/trial-integrity/pfizer_diaries.json). Use first-enrollment phase 2/3 participants with a dose date and planned assignment. The calculator includes adolescents and follows the original arm, unlike the specific published table check. The filters use recorded AGE, SEX and injection number. Combined rows count weeks. Only the people column deduplicates members of the 686 across doses. Do not treat repeated observations as statistically independent.

| Definition | Numerator | Denominator |
| --- | --- | --- |
| Known diary | At least one weekly positive for the selected symptom or group | Dose weeks with any symptom or temperature observation |
| Scheduled daily | At least one matching FACE occurrence or VS temperature ≥38 °C for fever | Same known weeks |
| Hypothetical negative | Same weekly positive count as known | Known plus the all-negative weeks without observations |
| Complete | Weekly positives among fully observed weeks | All 70 symptom and seven temperature items answered |
| Extreme range | Observed weekly positives through those positives plus every incomplete week with no recorded positive | All monitored weeks |

Each symptom contributes at most once to its dose-specific rate. Any reaction is the union of three local and eight systemic symptoms, excluding medication. Unscheduled observations can appear in the summaries. Across all dose–symptom pairs we found eleven additional weekly positives and no loss of scheduled daily positives. Nominal study days can be entered late. We use the seven scheduled positions with recorded dates through blinded end. Three abbreviated weeks with no recorded response are outside the 935 completely missed weeks. A separate sensitivity counts seven-position weeks with at least one fully missed symptom day and at least ten answered symptom items. All 11 summaries were negative for 3,488 of these 9,124 weeks. We cannot observe what happened on unanswered days. Neither complete-case selection nor the hypothetical negative rule estimates a corrected causal risk.

### Separate AE file

Use dated AE records in the ADVERSE EVENT category on calendar days 0 through 6 after each injection, limited by blinded follow-up. Omit medication errors, the separate REACTOGENICITY category and undated onsets. Forty-nine records in the monitored cohort lack a complete onset date across follow-up. For all dosed participants the secondary time check removes documented onsets before injection on the same day. One participant outside the monitored group had a six-day interval between injections. The two dose-specific denominators are separate.

Among the 686 negative weeks, the AE file contains 84 entries across 38 distinct people and weeks. Four of 39 day-zero entries had uncertain order. No documented earlier onset was found in that subset. We matched 11 prespecified symptom terms by exact coded AE name, retaining the original events. A matching term supports follow-up, without proving that the diary definition or severity was met. AE timing, relatedness, severity and regulatory seriousness are different fields. The reporting process for people without diaries can differ from the one used for diary participants. A separate report must never be treated as an extra independent diary event or a replacement for a missing answer.

## Cross-trial and hospital evidence

- [Moderna code](../scripts/moderna_diaries.py) · [Results and sources](../data/trial-integrity/moderna_diaries.json). Group P301 S3 safety doses by actual treatment. Reconcile home entries, the 30-minute clinic check and investigator assessments with the worst-grade summary. Use the dose-specific solicited set for recorded rates and separately show the subset with 77 home responses. An empty home diary can coexist with clinic evidence. This differs from Pfizer's clinical event and analysis flags.
- [AstraZeneca and England code](../scripts/az_diaries.py) · [Results and sources](../data/trial-integrity/az_diaries.json). Use D8110C00001 dose-specific substudy totals from Figure 2 and the US and EU numerators and analyzed denominators. The extreme assumptions concern recipients outside an analysis denominator. People with partial records may still have been analyzed. Published aggregates cannot link a missing week to a summary.
- [Korean hospital survey](https://eymj.org/DOIx.php?id=10.3349/ymj.2021.62.12.1162). We transcribed selected seven-day outcomes from Tables 1–2 and divided by responding staff. Dose-two fever grades of 332, 96, 25 and 1 sum to 454 of 1,840. The discussion instead gives 16.0%. The table defines fever from 38 °C. We used the internally reconcilable counts. Response, employment, age, sex, grading and the lack of placebo restrict comparison.
- [English linked records](https://doi.org/10.1161/CIRCULATIONAHA.122.059970). Use Tables 3 and 4 for first myocarditis admission or death involving myocarditis, days 1–28. The exposure windows are compared with baseline times within the same cases. Day zero is modeled separately but its counts were omitted. Table 4 reports absolute estimates for significant increases. A missing estimate must never be read as zero. Positive test groups in this vaccinated population do not represent all infections. The hospital data cannot identify symptoms or hospitalizations in the trial diary subgroup.

## Reproduction

Use the [day-zero environment](TRIAL_DAY_ZERO.md), Poppler and zstd, from the research directory. Keep source records owner-only outside the repository. Use S1 ADSL, FACE, CE, VS, DV, SUPPDV, AE, ADCEVD and ADFACEVD for Pfizer. Moderna uses the [prior assessment inputs](MISSING_ASSESSMENTS.md) and ADARSUM. File references, hashes and source table locations are included in the scripts and outputs. The AstraZeneca script downloads public documents and writes its aggregate to the trial-integrity directory. Omit its download option for an existing input cache.

```sh
python -m scripts.pfizer_diaries "$INPUT" > pfizer_diaries.json
python -m scripts.pfizer_derivation "$INPUT" > pfizer_derivation.json
python -m scripts.moderna_diaries "$INPUT" > moderna_diaries.json
python -m scripts.az_diaries "$DOCUMENTS" --download
python -m unittest discover -s tests -p 'test*diaries*.py'
python -m unittest discover -s tests -p 'test_pfizer_derivation.py'
```

Compare outputs with the [public aggregate files](../data/trial-integrity/). Rebuild the website from the repository root with `python3 website/build.py`. The filters operate on precomputed aggregate rows locally in the browser.
