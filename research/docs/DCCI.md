# DCCI and mortality at ages 87–101 in Czechia

28 December 2026 · [COVID Lens dashboard](http://127.0.0.1:3000/?view=dayzero&section=dcci)

## What the registers can establish

The [weekly COVID release](https://www.nzip.cz/data/2135-covid-19-prehled-populace) describes DCCI at positivity. The [methods, field 53 and section 7.5](https://www.nzip.cz/data/isin-covid/metodicke-popisy/Otevrena-data-NR-26-30-covid-19-prehled-populace-2024-01.pdf#page=12) describe selected diagnoses in five years of publicly reimbursed care. A computed zero indicates no points. No field distinguishes complete coverage without a qualifying diagnosis from insufficient claims. There is no documented rule for failed linkage. We exclude people without a recorded infection.

In the [independent annual series](https://www.nzip.cz/data/2418-polymorbidita-obyvatel-okres-bydliste-pricina-umrti-otevrena-data), insurance and a basic-register match are required. Among ages 90+ in 2020–23, all 49,056 annual zero-score records have 16 blank component fields, and all 294,433 positive scores have at least one positive component. Of 2,821 deaths at zero, 323 have one of five selected causes in DGP. The code groups are in diagnoses.json. This descriptive comparison cannot date the onset of illness. People may appear in multiple years, and the score may reflect diagnoses from the year of death. No records were joined between releases.

## Weekly comparison

1. Select the first recorded positive episode, known sex, birth bands 1920–34, a documented test type and a consistent initial dose sequence. Ages are those reached in 2021. Enter at the later of four weeks after the first positive and the first Monday of the calendar year following the ISO test year. Exclude earlier vaccination and deaths in either field before entry. The delay after infection limits use of diagnoses after vaccination and selects survivors.
2. Count time through the LPZ all-cause death week or the end of 2023. Unvaccinated time ends just before the first dose week. The whole injection week is exposed, including possible days before the dose. There is no post-dose waiting period. The file cannot order same-week events. All product analyses start with recipients of Pfizer, Moderna or AstraZeneca. First attributes later time to the first product. Current updates the product on each dose. The higher dose takes precedence in a tied week. Dose 5+ includes later doses.
3. Match within DCCI, five-year birth band, sex, calendar week and 13-week blocks of first positivity anchored on 21 December 2020. In each shared stratum let A and B be deaths during V vaccinated and U still-unvaccinated person-weeks. Sum AU/(V+U) and BV/(V+U) to obtain R and S. The Mantel–Haenszel rate ratio is R/S. Approximate log variance is the sum of (A+B) VU/(V+U)² divided by RS. Divide R and S by the sum of VU/(V+U) and multiply by 365.25 / 7 × 1,000 for the two weighted rates per 1,000 person-years.
4. The score-zero crude ratio among shared groups is 1.42. The matched ratio is 1.93 (nominal 95% interval 1.39–2.67). With the same overlap weights at every score the score-zero ratio is 1.85. The age split was explored after examining the data. Selection, frailty, residence and missing follow-up remain unresolved. The intervals omit those uncertainties and multiple comparisons. Results cannot establish a vaccine effect or compare vaccine safety head to head.
5. The separate surveillance field Umrti permits a limited completeness check. All 19 reports with known test type, score zero and an absent LPZ death date precede entry. None contributes to 1.93. Both systems could miss the same deaths. The bias calculator varies hypothetical death capture and hidden illness. The separate time correction removes a common fraction of U time, preserves a week per death at minimum, and recomputes weights. National rates in reference.json use Czech Statistical Office indicator 8817, sex, year and population weights by age. They describe the general population, including people with illness and different vaccination histories.

The working mirror has 12,597,668 rows versus 12,580,942 in the methods. The size, schema and sampled 35.7% of official uncompressed CSV bytes agreed. See data/raw/older/provenance/pv-verification.json. Remaining bytes and the reason for the 16,726 difference remain unresolved. Repeat episodes cannot enter this analysis, but earlier records might also have changed.

## Reading the outputs

DCCI-comparisons.csv decodes the first seven columns of the six JSON grids using analysis.json labels. Each row represents one combination of score, age, sex, half-year, attribution, product and current dose. Product and dose groups may reuse controls. Do not sum overlapping rows. vTime and uTime count matched person-weeks. lostTime and lostDeaths count vaccinated weeks and deaths lacking a comparator. weightedV and weightedU are rates per 1,000 person-years. crude pools matched totals. ratio uses R and S. low and high are nominal 95% limits. Blank estimates are undefined. Intervals require ten deaths per side and a positive finite ratio. Groups with fewer than 100 vaccinated person-weeks before matching are omitted.

## Reproduce

The archive contains aggregate results, public source documents, the exact analysis scripts and offline tests. To check the included results and regenerate the CSV without any individual records, run from the extracted directory.

```sh
shasum -a 256 -c SHA256SUMS
python3 -m unittest discover -s tests -p test_dcci.py
python3 scripts/dcci_archive.py ./export
```

For a complete rebuild, use Python 3.12 with DuckDB 2.0.1 and NumPy 2.5.5 plus 7zz or bsdtar with 7z support. Keep both person-level inputs outside the web root and repository in ~/.covid-lens-inputs with mode 0600. The weekly source URL, working copy URL and hash for cz-20241011.csv.gz are in analysis.json under source. The Ministry URL and hash for cz-insured.7z are in insured.json under sources[0]. These inputs are absent from the archive. Run the following in a fresh extracted copy.

```sh
umask 077
python3 scripts/dcci.py
python3 scripts/dcci_reference.py
python3 scripts/dcci_insured.py
python3 scripts/dcci_diagnoses.py
python3 -m unittest discover -s tests -p test_dcci.py
shasum -a 256 -c SHA256SUMS
python3 scripts/dcci_archive.py ./export
```
