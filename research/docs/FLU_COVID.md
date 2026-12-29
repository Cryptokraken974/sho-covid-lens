# Infection-based COVID-19 estimates

The [aggregate file](../data/respiratory/covid.json) contains 177 estimates across ten study periods. Each rate is expressed per 100,000 estimated infections, including estimated infections that never came to clinical attention. Hospital, intensive care and death outcomes overlap. Do not add them. Differences in immunity, age, access to care, timing, outcome definitions and denominator estimation can matter even when the units match.

An age, sex or health filter selects a published group. It cannot turn two separate breakdowns into a joint estimate. Missing event counts stay blank. A zero is retained only when the source reports zero or supplies a zero event count. A zero does not establish absence of risk.

## Netherlands

[De Boer et al.](https://doi.org/10.1111/irv.13174) linked population-level estimates from the longitudinal PIENTER Corona serosurveys with national hospital data and estimates of excess deaths. The [supplement, Tables S1–S3](https://pmc-oa-opendata.s3.amazonaws.com/PMC10444602.1/IRV-17-e13174-s001.docx) gives infections in thousands, admissions and estimated all-cause excess deaths. We multiply the published percentages and confidence limits by 1,000. Recomputing from rounded infection counts would introduce avoidable error.

| Period | Estimated infections | Hospital admissions | ICU admissions | Estimated excess deaths |
| --- | ---: | ---: | ---: | ---: |
| Late Feb to mid-Jun 2020 | 789,000 | 12,220 | 2,836 | 9,585 |
| Mid-Jun 2020 to mid-Feb 2021 | 1,462,000 | 31,382 | 5,230 | 12,223 |
| Mid-Feb to late Jun 2021 | 1,306,000 | 22,471 | 4,537 | 2,512 |

These are independently published national totals. The decade-specific hospital counts add to seven fewer admissions in the first period. ICU breakdowns only start at age 20. The mortality model combines ages below 50. Its age estimates do not add to the national estimate. **Excess deaths include indirect effects** and can be offset by fewer deaths from other causes. They are unsuitable for a direct causal comparison with certified flu deaths. Positive tests or CT-confirmed disease qualified for the hospital registry, so some stays may have been for other reasons. Few people aged 80 or over participated in each survey round.

## Germany

[Sorg et al., Tables 1–2](https://doi.org/10.1007/s00431-022-04587-5) estimated infections through May 2021 from a 10.8% antibody prevalence in paediatric hospital patients applied to all child age groups. We extract the [machine-readable tables](https://pmc-oa-opendata.s3.amazonaws.com/PMC9374569.2/PMC9374569.2.xml) and divide events by the estimated infections, multiplying by 100,000. Each result agrees with the published rate per 10,000 within rounding. The ranges vary only the infection denominator over its reported 95% limits while holding event counts fixed.

Admission required treatment for COVID-19. Hospital and ICU counts include a correction for underreporting. The national count of 14 deaths was attributed to COVID-19 by reporting physicians. The population share with no relevant condition, 71.2%, was inferred from a hospital registry. This may poorly represent children in the community. The subgroup is part of the total. Subtraction is unsafe as deaths came from different surveillance populations. We exclude separate PIMS-TS outcomes.

## Indiana, United States

[Menachemi et al., Tables 1–2](https://scholarworks.indianapolis.iu.edu/server/api/core/bitstreams/315235b6-9146-4655-9980-8e9da57d15a3/content#page=11) report statewide counts by 30 April 2020 and infections inferred from random PCR and antibody testing. We use the explicit denominator from the methods and footnotes 3 and 4, adding recorded deaths to the prevalence-based estimate. We calculate all three endpoints from Table 1. The death rate is our additional calculation. Its cutoff does not allow full follow-up of recent infections.

| Group | Survey infections | Hospital | ICU | Death | Denominator used |
| --- | ---: | ---: | ---: | ---: | ---: |
| Age 18–39 | 107,588 | 424 | 59 | 14 | 107,602 |
| Age 40–59 | 52,973 | 1,235 | 239 | 81 | 53,054 |
| Age 60+ | 24,377 | 2,347 | 655 | 1,004 | 25,381 |
| Male | 108,199 | 2,071 | 527 | 493 | 108,692 |
| Female | 82,259 | 1,935 | 426 | 580 | 82,839 |
| Overall | 187,829 | 4,006 | 953 | 1,099 | 188,928 |

The published sex-specific deaths sum to 1,073, leaving 26 of the overall deaths unallocated in this breakdown. Survey margins also differ from the overall estimate. We use the source's separate margins and do not infer missing cells. The overall ICU calculation is 953 / 188,928, or 0.5044%, whereas Table 2 reports 0.51%. The alternative denominator of 187,829 would round to 0.51%. The source does not establish why the estimates differ. We retain the explicit formula for consistency.

The 95% denominator range varies only the random survey estimate by its confidence limits. For example, the statewide denominator varies from 134,644 + 1,099 to 249,092 + 1,099. The source focuses on adults and its sampling frame excluded institutionalised residents. The hospital and death counts may include people outside that frame. These crude ratios are especially sensitive to those differences in older adults.

## Denmark

[Kaspersen et al., supplementary Tables 2–4](https://academic.oup.com/jid/article/225/2/219/6426172#327012006) report a 30-day fatality definition for weeks 11–42 of 2020 and week 43 of 2020 through week 6 of 2021. Blood donor seroprevalence adjusted for assay performance was applied to both comorbidity groups within age and region. Recorded conditions required hospital contact for one of 25 groups of diagnoses over five years. Primary care diagnoses may be missed. The cross-classification by age and sex covers only ages 51–69 without a recorded condition. The authors withheld some small estimates and published only upper limits. Those cells have no plotted point. Zero-width intervals at zero have been omitted.

[Erikstrup et al., Table 3](https://pmc-oa-opendata.s3.amazonaws.com/PMC9355516.2/PMC9355516.2.pdf#page=7) estimated Omicron-period infections using changes in donor antibodies from a November 2021 baseline. The death endpoint uses positive PCR tests from 5 January to 15 March 2022 and 30-day follow-up. This study screened for 12 groups of conditions and included people aged 17–72 without recorded comorbidity. Its sex breakdown covers that entire range. Age-specific results combine both sexes.

The [Danish extraction](../scripts/fatality_denmark.py) stores published estimates as percentages. We convert the infection-fatality estimates back to rates per 100,000, exclude case-fatality estimates and never infer suppressed counts. Deaths after testing may include unrelated causes.

## Spain

[Pastor-Barriuso et al., Table 1](https://www.bmj.com/content/371/bmj.m4509) report confirmed deaths through 15 July 2020 and estimated infections from the ENE-COVID serosurvey. They excluded nursing-home deaths to match the community survey. We recalculate the point estimate from deaths and rounded infections from the [age tables](../data/fatality/age.json). This avoids displaying a rounded 0.00% for groups with observed deaths. Confidence limits remain as published, scaled by 1,000.

## England

[UKHSA's corrected winter report, Tables 1–2 and national estimates](https://www.gov.uk/government/statistics/winter-coronavirus-covid-19-infection-study-estimates-of-epidemiological-characteristics-england-and-scotland-2023-to-2024/winter-coronavirus-covid-19-infection-study-estimates-of-infection-hospitalisation-and-fatality-risk-30-may-2024) covers 14 November 2023 to 3 March 2024. The study modelled incidence using community tests weighted by age, sex and geography. The survey starts at age three. The first hospital band starts at age six. Admission counts include diagnoses during a hospital stay. The death definition includes a COVID-19 cause on a certificate or death within 43 days of a positive test. We scale Table 1 hospital percentages and the [Table 2 mortality extraction](../scripts/fatality_age.py) by 1,000. Limits are Bayesian credible intervals.

## Reproduction

Run from the research directory. Python 3.11+ is sufficient for the offline validation. The full replay needs curl and Poppler pdftotext and reads three public aggregate files in memory. The script checks the downloaded files against pinned SHA-256 digests and rejects changed inputs. For offline replay supply the same three files as nl.docx, germany.xml and indiana.pdf with the raw option. No individual health records are needed.

```sh
python3 scripts/flu_covid.py
python3 scripts/flu_covid.py --fetch
python3 scripts/flu_covid.py --raw /path/to/aggregate-tables
```

The Danish and Spanish series and English death estimates use versioned tables from the existing project. English admission percentages and limits are transcribed in the script. The replay checks every complete interval, uniqueness within a period, each Dutch wave total, both sets of German age sums, the Indiana denominators and the expected study and row counts.
