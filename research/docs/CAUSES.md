# Causes of death after vaccination

[Dashboard](http://127.0.0.1:3000/?view=dayzero&section=causes) · 28 December 2026

This targeted investigation examines Pfizer, Moderna and AstraZeneca, counting the injection date as day 0 wherever the data permit. Days 0 through 27 contain 28 calendar dates. The estimates, clinical reports and Czech counts come from different populations. No individual linkage or pooling across studies was attempted. This investigation cannot quantify antibody-dependent enhancement. That would require infection and evidence about its mechanism.

## Attribution for published case observations

The case views use independently selected facts and condensed descriptions, with citations and source-table numbers. The authors of those publications did not prepare or endorse this analysis. Their article text, tables, figures and supplements are outside the project code license. Observe each source's terms for reuse of that material.

- [Cho et al. (2023), European Heart Journal, table 3](https://academic.oup.com/eurheartj/article/44/24/2234/7188747) © the authors. The article carries [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). COVID Lens extracted the timing and selected demographic and dose facts for eight reports from South Korea.
- [Schwab et al. (2022), Clinical Research in Cardiology, table 2](https://doi.org/10.1007/s00392-022-02129-5) © the authors. The article carries [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). COVID Lens condensed the reported timing and assessments in five cases from Heidelberg.
- [Dul-amnuay et al. (2023), The American Journal of Forensic Medicine and Pathology, table 3](https://doi.org/10.1097/PAF.0000000000000900) © the authors. The article carries [CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/). COVID Lens selected the 28 AstraZeneca cases for a timing check, retaining the original row numbers for verification.
- See the [neurological review](../data/causes/neuro.json) for the clinical publications and Japanese ministry reports behind the other case summaries.

The numbers refer to published rows and reports. The project makes no attempt to identify anyone. Do not combine these observations with identifying information.

## Controlled estimates and data checks

**US-VSD.csv** contains 24 published relative incidences and 95% confidence intervals from [Xu et al., table 5](https://stacks.cdc.gov/view/cdc/158686/cdc_158686_DS1.pdf#page=16). A modified self-controlled case series assessed doses one and two, with dose one ending at dose two. Days 0–13 and 0–27 are separate analyses with different comparison windows. The cardiac outcome requires an underlying cause in ICD-10 I00–I09, I11, I13 or I20–I51. Six sites supplied cause data. The all-cause model used eight. The smaller cardiac subgroup without prior cancer or heart disease may have other health conditions. Deaths in younger males were too sparse to settle the Florida signal.

**Florida.csv** contains 22 rows from [Florida’s report, tables 2–3, archived copy](https://physiciansforinformedconsent.org/fl-dept-health-cardiac-related-mortality-following-COVID-19-vaccination.pdf#page=6). Death certificates with I30–I52 anywhere on the certificate count. The analysis excluded COVID-associated deaths, documented infections and booster recipients. All cases received 25 weeks of observation starting on their last vaccination date. For each row, let A be deaths in days 0–27 and B be deaths in days 28–174.

- The expected thousands of person-days are (A + B) × 28 / 1000 and (A + B) × 147 / 1000. We tested the printed values within 0.005 thousand days, allowing half of the printed unit for rounding. The single flagged pair in table 3 matches after swapping the durations. This does not establish an error in the original model.
- The CSV crude ratio uses printed person-time, including its rounding and the flagged pair. For the age 18–39 dashboard check we used the exact scheduled durations, giving (A / 28) ÷ (B / 147). Neither crude calculation reproduces adjustment for seasonality.
- The published ratio for men aged 18–39 is 1.97 for all types, 1.84 for mRNA. Xu et al. page 3 quotes 1.97 for mRNA. The Florida estimate is sensitive to selection on the last dose. Its precision does not cover that uncertainty.

**England.csv** preserves the 88 cardiac rows from the [ONS reference workbook](https://www.ons.gov.uk/peoplepopulationandcommunity/birthsdeathsandmarriages/deaths/datasets/riskofdeathfollowingcovid19vaccinationorpositivesarscov2testinyoungpeopleengland) with sheet and row numbers. Cardiac means any mention of I30–I52. Table 7 gives weekly estimates and the full 12-week results. Weeks are as published, since the exposure date boundary is unclear. Never average the four weekly ratios to construct a 28-day estimate. Tables 8 and 9 stratify the longer interval. The 3.52 estimate relates to 15 deaths in females aged 12–29 after a first non-mRNA or unknown dose. The study also reported 1.88 for this subgroup, which [supplementary figure 5b](https://pmc-oa-opendata.s3.amazonaws.com/PMC10043280.1/41467_2023_36494_MOESM1_ESM.pdf#page=5) and workbook row 55 place after dose two. These groups differ in eligibility and underlying health.

## Clinical and autopsy reports

**Autopsies.csv** contains selected published facts including source row, age, sex, product, dose and timing. Findings are condensed from the authors’ descriptions. Three Bangkok records beyond day 27 are flagged. The 12-hour Heidelberg case preserves hours, with no inferred integer day. T3 and T2 denote the table numbers. The 38 displayed cases comprise different referral and adjudication processes. There is no common denominator. Do not divide any of these counts by Czech doses. The German autopsy registry may overlap the Heidelberg study.

The additional clinical reviews in **Evidence.json** distinguish event onset, discovery and death. The Japanese reports cannot establish cause, the Italian report contains conflicting timing for the man aged 50, and the UK VITT case series uses presentation dates. The Oregon review, Ontario comparison and German postmortem review use different definitions of unresolved deaths. **Sources.csv** contains the clinical and statistical references.

## Date-based audit

**Czech-days.csv** covers 27 December 2020 through 31 December 2022 and 4,372 overlapping selections. It contains all causes only. The dated release includes no diagnostic history or cause-of-death field for these analyses. It cannot verify continuous observation, residence or a healthy DCCI-zero cohort. Ages are those reached in 2021. Updated and pediatric products are included with the same manufacturer. Doses 5–7 are grouped. An individual may contribute before vaccination and subsequently to multiple doses. Each new dose resets exposure on its date. The last observed day includes the date of death or administrative cutoff.

The displayed counts add the matched and unmatched vaccinated columns. Reference counts represent still-unvaccinated people on matching days. Matched rates use birth year × sex × calendar day and weights V × U / (V + U) for person-days V and U, scaled per million. Intervals use nominal Mantel–Haenszel log variance. They omit systematic bias and multiple testing. At least 100 exposed person-days are required per cell and at least ten events in each matched group for an interval. **Czech-checks.csv** uses independent date differences for each product and injection number. Day zero is a partial day. Counts and relative incidence cannot determine causes or immediate protection.

**Czech-clock.csv** holds the same deaths fixed during 175 days starting with the first mRNA dose through 8 December 2021 as the last eligible first-dose date. The clock moves from dose one to the latest dose before or on the death date. Additional doses create more chances to qualify. The exercise only shows classification changes. It includes boosters, all causes and people with unknown infection status. It cannot estimate a Florida effect or correct it.

## Reproduce

The ZIP includes de-identified published facts, aggregates, analysis scripts, the ONS workbook, tests and checksums. It excludes Czech source records. The two published PDFs are referenced by URL and SHA-256 in scripts/causes_tables.py. In the complete project they are in data/raw/causes. To run independently place those exact copies there as vsd.pdf and florida.pdf. The archive source metadata under dates.json gives the expected Czech file, URL and hash. The rebuilding script reads that file in ~/.covid-lens-inputs with owner-only permissions. Python 3.12, openpyxl 3.1.5, DuckDB 2.0.1, NumPy 2.5.5, tar with xz support and Poppler pdftotext were used.

```sh
# Aggregate checks need no restricted inputs
shasum -a 256 -c SHA256SUMS
python3 -m unittest discover -s tests -p test_causes.py
# Rebuild with the original inputs
python3 scripts/causes_tables.py
python3 scripts/causes_dates.py
python3 -m unittest discover -s tests -p test_causes.py
python3 scripts/causes_archive.py ./exports
```

In the full application, use `node scripts/portable-vaccines.cjs ./exports --causes` with esbuild, Playwright and Chrome to generate the report and standalone dashboard.
