# Deaths after vaccination and antibody-dependent enhancement

[Dashboard](http://127.0.0.1:3000/?view=dayzero&section=ade) · 28 December 2026

The report asks when deaths occurred, whether severe illness was more common among first detected infections, and which adverse events have clinical evidence. Antibody-dependent enhancement (ADE) would require an infection and evidence that antibodies worsened it. These population data cannot measure the mechanism. Neither extract verifies continuous residence or observation. The counts describe recorded events. They cannot resolve mortality among continuously observed people aged 87–101 with DCCI zero.

## Dates and denominators

- [Dated Czech records](https://github.com/PalackyUniversity/uzis-data-analysis/tree/main/data) cover the analysis from 27 December 2020 through 31 December 2022. We retained 10,225,461 records with known sex, birth by 2016, no prior recorded death and no subsequent dose without a first dose. All ages includes people older than 101. Ages refer to the year 2021. These records lack the diagnoses needed for DCCI.
- [NZIP population overview](https://www.nzip.cz/data/2135-covid-19-prehled-populace) records weeks. We used the archived mirror identified under `source` in cases.json. The copy has 16,726 more rows than documented. The earlier audit matched its decompressed size, schema and the available official prefix (35.7% by byte count). The complete official file could not be compared. See the included method, schema and verification files. We did not attempt linkage across releases.
- Product families include pediatric and updated formulations in the extracts. See `CODES` in scripts/ade_inputs.py for the mapping. Other products end undosed time and can end a dose interval. They do not enter the three-product exposed totals.

## Reading the exports

**Timing.csv** contains elapsed days including both bounds. We counted a death on an injection date in that dose's day zero. Hour and order are unknown. The delta between dates does not measure completed 24-hour periods. A death ends time after its calendar day. Undosed time ends before the first dose. Under the main rule the next dose resets the clock on its date. The sensitivity analysis keeps following the original first-dose group regardless of additional doses. It uses the original product and time origin. The two analyses share people. Do not sum them.

The deaths and days columns describe exposed time with a comparison, and uDeaths and uDays describe the corresponding still-unvaccinated records. Add noMatchDeaths and noMatchDays respectively for the full counts. The crude rate includes unmatched time. The table rates use common weights for calendar day, exact birth year and sex. Units are deaths per million person-days. There are 18,157,418 indexed administrations including 61 same-date deaths. The 4,373 deaths in days 0–13 include those 61. The SQL checks use direct date differences independently of the daily curve. Intervals overlap, and combined groups repeat their component rows. The daily series beyond day zero is available for all ages and 87–101 with both sexes combined. Cells require at least 100 exposed person-days.

The very low day-zero rate is especially vulnerable to shorter observation on that day and deferral of vaccination during illness. At ages 87–101 the days 28–55 first-dose ratio changed from 1.26 when stopping at another dose to 0.57 when continuing. Stopping removed 76.7% of available person-time. Neither rule isolates a causal effect. Motivation for postponement is unknown.

**Cases.csv** uses first reported PCR or antigen positives in weeks 2021-W01 to 2023-W49 with known sex, birth bands 1920–2014 and no earlier death on either death field. Group by positive week, sex, birth band and test type. Fix exposure at the test week. Same-week dose and test order is unknown. That row is separate from the pooled earlier-dose estimate. Controls can be vaccinated later. We counted first ICU starts with COVID as the primary admission reason, and separately all-cause deaths from the LPZ death-certificate field, during the positive week and three more weeks. An ICU admission before the test is outside this definition.

The v and u counts are matched. The lost columns count exposed records with no comparison. Cells require 100 exposed cases before matching. Rates are per 1,000 detected cases. Controls recur across products and lags. Pool records before weighting. Testing, unrecognized prior infection, calendar changes, conditioning on detected infection, underlying health and missing outcomes all limit interpretation. These data cannot prove or rule out ADE in a particular patient.

**Long-COVID.csv** allows earlier positive tests and requires a recorded Long COVID claim at least 12 weeks after first positivity. The first subsequent dose must occur in a later week, with room for 13 calendar weeks by the end of 2023 and no earlier recorded death. The counts stop before another dose, after death or at the end of week 12. Week zero includes days before vaccination. Of 18,301 records, one death occurred in the dose week and one in the next. The 54 cumulative deaths include both. The claim does not prove active symptoms. No untreated control group was defined. The 337 deaths counted from claim week in the separate 48,241-record analysis use a different clock. These groups overlap and cannot be compared as exposed and unexposed.

**Sources.csv** indexes the targeted clinical and regulatory review in the four evidence files. Each card includes an interpretation, observations, limits and links. Review scope is selective. Regulatory reports, clinical diagnoses, tissue measurements and laboratory experiments answer different questions. Do not pool overlapping reports or extrapolate a detection to organ injury, cancer or continuous protein production.

## Statistical checks

Within each shared stratum let V and U be denominators, A and B be events and N = V + U. Sum R = A × U/N, S = B × V/N and W = U × V/N over eligible strata. The two standardized rates are R/W and S/W times the reporting scale. The ratio is R/S. For time-based comparisons the variance of log(R/S) uses the sum of (A + B) × U × V/N² divided by R × S. For case risks subtract A × B/N in each summand before division. Intervals use ±1.96 standard errors on the log scale. Blank intervals indicate fewer than ten events in either matched group or an undefined calculation. They are nominal and omit multiple testing, shared observations, measurement error and unmeasured confounding.

## Reproduction

The archive contains aggregate results, source metadata, tests and analysis scripts. Each source record gives the download URL, file name and expected hashes. Keep the two original files outside the repository at `~/.covid-lens-inputs/` with owner-only permissions. The scripts reject unexpected hashes and use temporary private projections. Python 3.12, tar with xz support, DuckDB 2.0.1 and NumPy 2.5.5 were used.

```sh
python3 -m unittest discover -s tests -p test_ade.py
shasum -a 256 -c SHA256SUMS
# Rebuild with the private inputs and installed analysis dependencies
python3 scripts/ade_days.py
python3 scripts/ade_cases.py
python3 -m unittest discover -s tests -p test_ade.py
python3 scripts/ade_archive.py ./exports
```

In the full application, run `node scripts/portable-vaccines.cjs ./exports --ade` with esbuild, Playwright and Chrome available to export the interactive HTML, evidence JSON and printable report.
