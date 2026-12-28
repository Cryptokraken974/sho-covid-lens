# Real-world outcomes

Open [Vaccines → Real-world outcomes](http://127.0.0.1:3000/?view=outcomes). The snapshot covers historical evidence for the original schedules. The report date is the review date. The last mortality month is May 2023.

The dashboard, portable HTML, evidence export and print report use the same components. The source archive is optional and stays local.

## Review paths

| Question | View |
| --- | --- |
| Do published case counts reproduce the primary trial estimates? | [Trial comparisons](http://127.0.0.1:3000/?view=outcomes&section=trials) |
| How did variant, timing, prior infection and the outcome definition matter? | [Study estimates](http://127.0.0.1:3000/?view=outcomes&section=estimates) |
| Which subgroup had more estimated excess myocarditis after a second Moderna dose than after a positive test? | [Safety](http://127.0.0.1:3000/?view=outcomes&section=safety) |
| Which monthly mortality comparisons changed after the correction? | [Mortality](http://127.0.0.1:3000/?view=outcomes&section=mortality&month=2022-11) |
| Do French age strata reconcile with the overall totals? | [Age breakdown](http://127.0.0.1:3000/?view=outcomes&section=findings&id=severe-fr-age-gap) |

## Scope and interpretation

This targeted review uses ten observational papers, the [ONS mortality series](https://www.ons.gov.uk/peoplepopulationandcommunity/birthsdeathsandmarriages/deaths/datasets/deathsbyvaccinationstatusengland/deathsoccurringbetween1april2021and31may2023) and selected Phase 1 sources. A paper, estimate or repeated observation never counts as an independent vote. The England cohorts overlap, as do the Qatari populations. Funding includes manufacturer support for the California study. The linked publications give full disclosures.

- The efficacy calculation uses the ratio of cases per unit of observed time. It checks arithmetic and does not recreate the randomized trials’ adjusted models.
- The [English study](https://pubmed.ncbi.nlm.nih.gov/35249272/) provides a test-negative comparison of symptomatic disease. The audit excludes two conflicting Pfizer first-dose Delta estimates. It retains the two-dose results with the appendix interval-label issue visible.
- [French matched cohorts](https://pubmed.ncbi.nlm.nih.gov/36936561/) provide admissions and COVID-19 deaths in hospital. Crude events per 100,000 enrolled during observed follow-up and adjusted hazard-based effectiveness are reported separately. Product-specific follow-up differs. The missing age breakdown does not prove participants were removed.
- [English myocarditis estimates](https://pubmed.ncbi.nlm.nih.gov/35993236/) and [clotting estimates](https://www.bmj.com/content/374/bmj.n1931) use different windows and endpoints. The report does not subtract risks across studies or recommend a schedule.
- The [ONS bulletin](https://www.ons.gov.uk/peoplepopulationandcommunity/birthsdeathsandmarriages/deaths/bulletins/deathsinvolvingcovid19byvaccinationstatusengland/deathsoccurringbetween1april2021and31may2023) and workbook versions are compared by row keys. The third-dose category excludes those who moved to the fourth-dose category. Age-standardised rates are taken from ONS. Crude rates use counts and rounded person-years, only when counts are numeric and time is positive. No suppressed count is inferred. Table 5 has a different population and is excluded.

## Reproduction

The runtime uses the aggregate files in `data/outcomes/`. The public source files are in the ignored local folders `data/raw/outcomes/` and `data/raw/dossiers/`. To use the local source archive in a separate checkout, extract its outcomes and dossiers directories under `data/raw/`. Its data directory contains the corresponding frozen JSON inputs. Rebuilding the app does not download sources or require PDF or workbook dependencies.

From the research directory, an offline curator with the source files, Python 3.11+, openpyxl 3.1.5 and Poppler can run the following checks.

```sh
python3 scripts/outcomes.py
python3 scripts/ons.py
python3 scripts/outcome_tables.py
python3 scripts/outcomes.py --archive /tmp/covid-lens-sources.zip
npm test
npm run build
npm run test:e2e
```

- `scripts/ons.py` regenerates the workbook comparison. Keys join sex, age, cause and vaccination status. Each array follows the 26 months in order. The eighth field, when present, holds the earlier row. The embedded column dictionary describes every field. The fourth-dose comparison sums exposure for one cause only.
- `scripts/outcome_tables.py` checks the frozen layouts in the Andrews, Bouillon and Stowe PDFs. It compares 36 published dose-two point estimates and intervals with the extraction, checks case and control counts across the main tables, and compares estimates with rounded odds ratios in appendix order. It also checks 43 severe-outcome rows. Other observational estimates are curated transcriptions.
- `scripts/outcomes.py` validates references and intervals, recomputes the three trial rate ratios and the French age gaps, and compares the assembled manifest with the snapshot. Use `--refresh` only when intentionally replacing an inspected edition. The study inputs contain 17 findings. Four more are computed or presented from the ONS comparison in `app/outcomes.ts`.
- `scripts/portable-vaccines.cjs` with `--outcomes` after the destination builds the HTML, JSON, PDF and previews. This optional exporter uses esbuild 0.27.4 and Playwright Chromium. Set `LENS_CHROME` to a local Chrome executable if needed. Copy the exported PDF to `public/static/real-world-outcomes.pdf` before building the app.

The evidence export carries source URLs, dates, locations, hashes, observation windows, model limitations and both mortality versions. It contains no participant-level records.
