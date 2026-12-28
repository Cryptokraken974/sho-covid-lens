# Follow-up in the Czech DCCI 0 cohort

28 December 2026 · [Open the audit](http://127.0.0.1:3000/?view=dayzero&section=dcci&panel=Follow-up)

## Decision

The target is an all-cause mortality comparison limited to time with verified survival up to death or censoring, residence, uninterrupted medical observation and reliable death reporting. No record can be verified on all criteria. The restricted person-time, death counts and rate ratio are unknown. A zero in confirmedRecords indicates that the public release cannot certify any records. It makes no claim about how many people in fact qualified.

The [official Czech methods](https://www.nzip.cz/data/isin-covid/metodicke-popisy/Otevrena-data-NR-26-30-covid-19-prehled-populace-2024-01.pdf#page=2) describe one row per infection. The random row identifier on page 4 cannot link an individual across files. The [weekly dictionary](https://data.mzcr.cz/data/schemata/402/Otevrena-data-NR-26-30-COVID-19-prehled-populace-2024-01.csv-metadata.json) has 53 fields. The [separate insured series](https://www.nzip.cz/data/2418-polymorbidita-obyvatel-okres-bydliste-pricina-umrti-otevrena-data) cannot supply continuous residence or linked insurance histories for these records.

## Design

1. Reconstruct the prior 1,387 first-infection records with DCCI zero, born in 1920–34, sex, positive week and test type known. Enter at the later of four weeks after first positivity or the first Monday of the calendar year following the ISO test year. Exclude prior deaths in either field, earlier vaccination and inconsistent initial dose order. The original follow-up includes the LPZ death week. The whole first injection week counts as vaccinated for Pfizer, Moderna and AstraZeneca. Stop unvaccinated time for any first dose, including other products. Use Mondays 3 January 2022 through 25 December 2023 inclusive. The first two days of 2022 belong to the preceding Monday week.
2. Keep the 566 initially unvaccinated and 466 initially vaccinated records separate from later entrants. Among those initially unvaccinated, 15 started vaccination, 69 died before a dose, and 482 had neither event by year-end. Of these 482, 19 have an LPZ death in 2024. The remaining 463 have no later recorded death, dose, hospitalization field or Long COVID claim. A missing event cannot establish loss to follow-up. Neither medical contact nor recovery is used to qualify any week.
3. For each year-end use those assumed to survive the final week. Classify later entries once in order of death, dose, and then hospital field or Long COVID claim alone. Later fields are documentary checks only. The strict result cannot be obtained by conditioning on the outcome or requiring future survival. More vaccinations and deaths mechanically increase later event counts.
4. For the main person-week audit, match as before on week, five-year birth band, sex and 13-week first-positive block anchored on 21 December 2020. Separate each original week by death that week, later LPZ, later dose without LPZ or neither. These are counts of recorded evidence. Follow-up remains unverified even when a later date exists. The last-week matched cohort differs from the opening cohort and from those ever matched. Counts in the two years change as people enter, die or receive a dose.
5. The [NZIP catalogue](https://www.nzip.cz/data/2135-covid-19-prehled-populace) lists coverage through 31 August 2024. The weekly copy contains some later events. A separate count stops after 2024-W34, ending 25 August. It leaves 18 of 19 later deaths in the initial undosed survivor group. The mirror has 16,726 more rows than documented. The schema, file length and 35.7% of official CSV bytes were checked. See the included provenance file. The cause of the discrepancy is unresolved.

## Verification and further data

The two implementations separately rebuild risk sets from the original CSV with NumPy masks and DuckDB date expansion. Totals for every year, arm and matching status must agree. The previous unrestricted estimates are used as internal checks only. This archive does not contain any individual records.

```sh
shasum -a 256 -c SHA256SUMS
python3 -m unittest discover -s tests -p test_followup.py
```

To rebuild, use Python 3.12 with DuckDB 2.0.1 and NumPy 2.5.5. The source URL, working mirror and digest are in data/dcci/analysis.json under source. Place the existing private compressed input in ~/.covid-lens-inputs/cz-20241011.csv.gz with mode 0600. Run in an extracted copy.

```sh
umask 077
python3 scripts/followup.py
python3 -m unittest discover -s tests -p test_followup.py
shasum -a 256 -c SHA256SUMS
python3 scripts/followup_archive.py ./export
```

The [NZIP request service](https://www.nzip.cz/zadosti-o-data) accepts one-off aggregate requests. Further assessment would require the data holder to verify residence, migration, insurance history across insurers, actual availability of linked medical records and vital status. The reanalysis requires aggregate sums for the original weighting procedure. The ability to provide all fields still needs confirmation.
