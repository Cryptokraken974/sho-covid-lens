# COVID-19 and seasonal flu per 100,000 infections

[Open the dashboard](https://djsho.eu/covid19/flu/) · [All estimates as CSV](https://djsho.eu/covid19/flu/rates.csv) · [Study metadata and rows as JSON](https://djsho.eu/covid19/flu/rates.json)

The question is how often an infection leads to hospital care, intensive care or death. The denominator includes estimates of infections that never came to clinical attention. The [emergency-care analysis](https://djsho.eu/covid19/flu/emergency/) answers a separate question about people already seeking emergency care.

These are selected historical studies. The public sources include aggregate counts, surveillance series, surveys and fitted models. We have no linked, individual-level population file covering both viruses and all four requested filters. The estimates cannot establish a causal difference between viruses or predict an individual's current risk.

## Coverage

There are 324 estimates in 28 study periods, including multiple periods from the same studies. Of these, 143 have both event and infection counts, 11 have only infection counts and 170 are published rates without paired counts. Some counts are themselves estimates. The source inventory on the dashboard links the original tables for each period.

| Virus | Hospital admission | Intensive care | Death |
| --- | ---: | ---: | ---: |
| COVID-19 | 84 | 48 | 127 |
| Seasonal influenza | 33 | 3 combined ICU and high-dependency estimates | 29 |

Each column counts estimates, not patients. One person could be admitted to hospital, transferred to ICU and later die. Do not sum outcomes, age totals and subgroups, or overlapping periods.

| Question | Where to start | Limits |
| --- | --- | --- |
| How does risk change with age? | [Netherlands](https://djsho.eu/covid19/flu/) | Dutch flu age-only groups are approximate weighted combinations from a simulation. The COVID-19 study estimates excess deaths from all causes. Hospital admission policies also differ. |
| How does it change by period? | [Hong Kong](https://djsho.eu/covid19/flu/#covid=hk-omicron-2&flu=hk-h3n2-2-3&by=period&metric=death) | Two Omicron periods and three seasonal H3N2 antibody survey intervals. The flu study models excess events. Different eras entail different immunity and care. |
| What is available for the Gulf? | [Qatar](https://djsho.eu/covid19/flu/#covid=qatar-2020) and [UAE](https://djsho.eu/covid19/flu/#covid=uae-ifr-20210101&by=period&metric=death) | Qatar's national model covers all three outcomes by age through November 2020. A separate global model supplies four mortality snapshots for each country. The selected seasonal flu data are from elsewhere. |
| Can we compare sexes? | [Indiana](https://djsho.eu/covid19/flu/#covid=indiana-covid&age=18%2B&by=sex) | All three outcomes for adults. Spain and Denmark provide additional death estimates. No compatible sex-specific seasonal flu estimates were identified. |
| Can we compare people with and without medical conditions? | [Denmark](https://djsho.eu/covid19/flu/#covid=dk-covid-wave2&age=51%E2%80%9360&health=No+recorded+comorbidity&by=health&metric=death) and [Dutch flu](https://djsho.eu/covid19/flu/#age=65%E2%80%9369&health=Low+medical+risk&by=health) | Danish hospital diagnosis history and Dutch flu vaccine eligibility use different criteria. Neither can prove absence of all disease. German children also have estimates for the subgroup without recorded conditions. |
| What about ICU admission? | [Intensive care](https://djsho.eu/covid19/flu/#covid=qatar-2020&flu=eng-flu-2014&by=period&metric=icu) | England reports all-age seasonal influenza ICU **or** high-dependency admissions. The broader endpoint cannot give an ICU-only rate. |

## How to read or reuse the tables

1. Select the study and period for each virus. Choosing a new study can reset the filters to a group that study actually reports. Check the visible age, sex, medical risk and outcome after switching.
2. Each card uses its own linear scale. The chart below uses one shared scale. The optional log scale is available only when all points and bounds are positive. Choose a row to inspect the group, or the table view to see counts and uncertainty. Period rows keep each source's dates.
3. A comparison requires an exact match on the selected group labels. Matching labels alone cannot make studies equivalent. Separate sex and age margins cannot create a joint age-by-sex rate. Blank rates and dashes mean unavailable. A published zero can reflect rounding, sampling or limited follow-up.
4. Download the selection to keep the six card entries, including unavailable cells, followed by the rows for the chosen breakdown. The view column distinguishes those records. The complete CSV contains each available estimate once.

The key is the study-period ID with age, sex, health and outcome. The value, lower limit and upper limit are per 100,000 estimated infections. The kind field distinguishes confidence, credible, uncertainty and denominator-only intervals. Where justified we calculate 100,000 × events ÷ infections. Where source counts are rounded or rates are estimated jointly, we use the reported rate in common units. Missing event counts are never inferred from rates. The web display rounds for readability. Downloads retain the calculation precision.

## Source checks and reproduction

* [COVID-19 in Europe and Indiana](FLU_COVID.md) covers the original survey and surveillance tables, including the 26-death difference in Indiana's sex breakdown and the Dutch admission totals.
* [Qatar and the UAE](FLU_GULF.md) covers the national and global models, transfers and excluded hospital and confirmed-case cohorts.
* [Dutch and Hong Kong seasonal influenza](FLU_SEASONS.md) covers age weighting, the original surveillance CSV and why one weekly flu-like illness survey cannot supply the annual denominator used in a Welsh report.
* [Hong Kong Omicron and seasonal influenza in England](FLU_OBSERVATIONS.md) explains the supplementary infection table and the combined intensive care and high-dependency endpoint.

Run from the repository root with Python 3.11 or later. The Gulf and observations checks fetch public XML and DOCX tables and verify their hashes. The other two commands validate local inputs. The linked notes include full replay instructions for the original public files. These checks reproduce the extractions and conversions. They do not refit the studies' underlying infection models.

```sh
python3 research/scripts/flu_covid.py
python3 research/scripts/flu_gulf.py --check
python3 research/scripts/flu_observations.py --check
python3 research/scripts/flu_seasons.py --check
python3 website/build.py
node website/explorer.test.cjs
```

See the [build instructions](../../README.md#build-the-public-site) for the site dependencies. The [versioned files](../data/respiratory/) contain public aggregates. Source materials retain their own licences. To [challenge an estimate](https://djsho.eu/covid19/challenge/?finding=covid-mortality), include the study-period ID, outcome, subgroup, exact source table, proposed denominator and calculation.
