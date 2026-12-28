# COVID-19 mortality and vaccine risks

This is a targeted review of historical populations. It is not a comprehensive search, an individual medical risk calculator or an estimate for current variants. The published aggregates cannot supply a net mortality estimate matched on all requested characteristics.

## How to read the report

Open `?view=comparison` in COVID Lens or use the standalone HTML. The main chart selects a published age band and follows that study's death definition. Its bars show both sexes. If a sex-specific result is unavailable the text explicitly identifies the combined estimate. Under 18, the German study used physician attribution. Adult Danish estimates used deaths following a positive test and a serological estimate of infections. Underlying conditions are those detectable by each study. A blank record does not rule out illness.

The two settings in the last columns apply to the vaccine panels. A prior infection means a previously documented infection as defined by each paper. It does not measure immune protection. The US age bands overlap the selected infection age band. The English prior-infection analysis pools ages 16–39 and both sexes. No subgroup is manufactured by multiplying separate model coefficients.

| Question | View | Key constraint |
| --- | --- | --- |
| Who had no recorded conditions? | Compare | Denmark, Germany and the late French mortality analysis use distinct definitions. Age-specific infection estimates in this subset end at 72. |
| Where did days 0–13 go? | First 14 days | France reports two separate weeks after dose one. Later-dose windows overlap. US death models pool days 0–13. Each crude French value per million is events divided by people entering that window, multiplied by one million. It ignores censoring. |
| What safety signals are visible? | Adverse events | Observed cases, estimated excess admissions and spontaneous reports have different meanings. Serious events include myocarditis, pericarditis and thrombosis with thrombocytopenia. Coverage is selective. |
| Are the outcomes comparable within a cohort? | Mortality | OpenSAFELY follows matched pairs from assignment. It excludes clinical vulnerability, allows other diagnoses and rounds small counts. The French all-cause subgroup begins at month six. Young adults in England have separate self-controlled analyses. |
| What happened in South Korea? | South Korea | Eight sudden deaths have death timing. The 13 fatal fulminant cases have onset timing. Numbers in this report cannot determine the incidence of every vaccine-attributable death. |
| Did antibodies make subsequent disease worse? | Immunity & ADE | Severe outcomes are a clinical test of enhancement. Mechanism and absolute ADE incidence remain unresolved. The US severity study excludes early and partial vaccination. Qatar uses a combined severity endpoint. |
| Why do dose associations differ? | Cleveland & IFR | Employee test positivity, death after a positive test and pre-vaccine population IFR answer different questions. Days 0–6 after the current employee dose were assigned to the comparator by the publications. |
| Can I verify a result? | Evidence | Select Rows, Findings or Sources. Use the exact source addresses, source-specific limitations, original estimates, checksums and JSON export. |

## Evidence model

The four files in `data/comparison/` are separate extractions. Each source has a stable ID. A series defines study, geography, dates, event, population, denominator, method, unit and interval. A row adds the exact published stratum and locator. An empty estimate stays null. Some rows have only an upper limit. Control counts refer to the reference group in that series. Windows are in days unless otherwise stated. For Korean individual case tables consult the endpoint for the time origin. Counts in source reports can overlap.

Ratios compare a hazard (HR), risk (RR) or incidence rate (IRR) with a reference of 1. Values in percent are on the 0–100 scale. Published percentages become rates per million by multiplying by 10,000. Risk differences in the English pediatric study are per million people after multiplying the source by 100. Intervals describe statistical uncertainty under the study's assumptions. They need not capture selection, missing cases, confounding, or measurement error.

The review retains source anomalies with specific alternatives to investigate. It makes no determination of intent. It uses no patient-level linkage or newly inferred vaccination dates. A future matched analysis would need comparable people eligible on the same calendar date, follow-up from day zero including the first fortnight, prior infections, comorbidity lookback, dose dates and products, infection, clinical outcomes, adjudicated causes and complete person-time. Document switching, missingness and competing causes of death before interpreting absolute differences.

## Reproduce the extraction

From the repository or the unpacked source ZIP, run these commands where `scripts/` and `data/` are visible. Verification and tests use Python 3.10+ and its standard library. Rebuilding the extracts also uses lxml and Poppler's pdftotext. Inputs are local. Prefer a fresh copy for re-extraction.

```sh
python3 scripts/comparison.py --check
python3 -m unittest discover -s tests -p 'test_comparison.py'
python3 scripts/comparison_named.py
python3 scripts/comparison_early.py
python3 scripts/comparison_korea.py
python3 scripts/comparison_review.py
python3 scripts/comparison.py --check --archive Sources-and-analysis.zip
```

The archive holds 46 source snapshots, two frozen inputs from the mortality review, four datasets, a SHA-256 manifest, scripts, tests and this guide. The Denmark and Germany extracts are checked against the frozen inputs. The earlier mortality module documents their original extraction. Some numbers are transcribed, with source checks varying by table. In particular, the [2024 Cleveland Clinic paper](https://doi.org/10.1093/cid/ciae132) has metadata and an abstract in the archive. Its Table 2 was transcribed from the published PDF. The abstract only verifies the two current-vaccine estimates independently. Reproducing the JSON does not validate the underlying study.

In the full application repository, use Node 22, Playwright, esbuild and a Chromium executable selected via LENS_CHROME. Run `node scripts/portable-vaccines.cjs out/comparison --comparison`. Copy the PDF to `public/static/covid-vaccine-comparison.pdf` before building. Run `npm test`, `npm run build` and `npm run test:e2e`. Only the report, JSON export and public PDF are needed to view the dashboard. Raw files stay outside the web root.
