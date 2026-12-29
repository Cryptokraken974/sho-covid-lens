# COVID-19 and seasonal influenza in emergency care

The charts use the main 2021–22 cohorts in [Hedberg et al., Clinical Infectious Diseases 78, 900–907 (2024)](https://doi.org/10.1093/cid/ciad660). The comparison starts at an emergency visit. It is separate from the vaccination analysis, so its counts do not change with vaccine or dose filters.

## Who is counted

Six hospitals in Stockholm County, Sweden, contributed adults with a qualifying respiratory illness and a positive PCR test from 14 days before through one day after the visit. The authors retained the first qualifying visit per patient and excluded people positive for multiple viruses. The flu group entered from 1 August 2021 and the COVID-19 group from 27 December 2021, when Omicron predominated. Both groups ended enrolment on 15 September 2022. The variant classification was based on calendar time.

The charts compare intensive care admission and death from any cause within 30 days of the emergency visit. Intensive care is an indicator of severe illness subject to clinical decisions and capacity. A patient could have both outcomes, so adding them could count a patient twice. The 30-day death count includes causes unrelated to the infection.

## Counts and checks

[Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC11006100/#ciad660-T1) supplies the denominators. [Table 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC11006100/#ciad660-T2) supplies the totals. Each bar is 100 times the count divided by all emergency patients in that virus and age group, rounded to one decimal place.

| Outcome | COVID-19 | Seasonal flu |
| --- | ---: | ---: |
| Intensive care admission | 140 / 4,833 | 11 / 1,099 |
| Death within 30 days | 381 / 4,833 | 28 / 1,099 |

The age counts come from [Figure 4](https://pmc.ncbi.nlm.nih.gov/articles/PMC11006100/#ciad660-F4). In the 2021–22 flu column, the populated age cells account for all 11 intensive care admissions (1 + 1 + 3 + 6) and all 28 deaths (1 + 1 + 26). This leaves zero intensive care admissions at 45–54 and zero deaths at both 18–44 and 45–54. The 18–44 flu intensive care cell displays 0% after rounding to a whole percent, but its numerator is one. The chart uses 1 / 453, or 0.2%. The build checks that all five age groups exactly reproduce both sets of cohort totals and published overall percentages.

## Interpretation

These are historical, unadjusted percentages among emergency patients. They cannot estimate the risk per infection in the community, the risk today, or vaccine effects. The COVID-19 group was older (median 70 years versus 56) and differed in underlying health. There were few flu events in some age bands. A zero count can occur even when the underlying risk is positive.

For comparison, the authors' models in Table 2 adjusted for age, sex, birthplace, education and comorbidities. For COVID-19 compared with 2021–22 flu they reported a hazard ratio of 2.49 (95% CI 1.34–4.63) for intensive care and an odds ratio of 2.36 (1.60–3.62) for 30-day death. These are distinct measures. Neither is used as a risk ratio or as a multiplier for the bars.
