# COVID Lens

[Explore the reports](https://djsho.eu/covid19/) · [Check public statements](https://djsho.eu/covid19/statements/) · [Search the library](https://djsho.eu/covid19/papers/) · [Suggest a study](https://djsho.eu/covid19/papers/#submit)

COVID Lens is an independent, AI-assisted project for checking COVID-19 research and public claims. Follow a result from a report to the cited evidence, inspect the analysis and suggest new studies. The dashboard includes 12 research reports, 41 chart views, a mortality explorer and 82 statement checks.

These investigations are selected examples. They cannot establish how common errors are, prove anyone’s intent or replace individual medical advice. They have not undergone full independent peer review. Read the [scientific charter](research/docs/SCIENTIFIC_CHARTER.md) and [assessment guide](research/docs/CLAIMS.md) before interpreting them.

## Explore the evidence

[Reconstruct FDA request 45](https://djsho.eu/covid19/request-45/). Inspect the 29 second-dose records absent from Moderna’s reply, compare selection rules and follow the regulatory correspondence. [Methods](research/docs/REQUEST_45.md).

[Investigate 13 heart attacks](https://djsho.eu/covid19/mi-followup/). Compare Moderna dose 2 with placebo, follow Pfizer and Moderna crossover, and reproduce the discrepancy in the response to FDA request 45. [Methods](research/docs/MI_FOLLOWUP.md).

[Compare heart attacks from day 0](https://djsho.eu/covid19/heart-attacks/). Inspect the two hospitalizations, timing after each dose, original assignments, crossover and registry discrepancies. [Reproduction guide](research/docs/HEART_ATTACKS.md).

[Trace Pfizer’s 84 adverse events](https://djsho.eu/covid19/pfizer-events/). Compare symptoms, timing and severity, verify the safety listings and repeat published participant counts with the 84 records removed. [Reproduction guide](research/docs/PFIZER_EVENTS.md).

[Audit Pfizer’s missing diaries](https://djsho.eu/covid19/diary-audit/). Follow negative summaries into the analysis datasets, check FDA counts, change denominator rules and explore hospital records. [Reproduction guide](research/docs/DIARY_AUDIT.md).

[Trace missed assessments and deaths](https://djsho.eu/covid19/missing-assessments/). Explore diary gaps, missing samples, cause and timing of death and the limits of comparing three trials. See [methods and reproduction steps](research/docs/MISSING_ASSESSMENTS.md).

[Recalculate trial outcomes from day 0](https://djsho.eu/covid19/trial-day-zero/). Compare all dosed participants, those included and those excluded. Inspect adverse events, deaths, protocol deviations and how observation ended. The [methods and reproduction steps](research/docs/TRIAL_DAY_ZERO.md) distinguish individual record checks from aggregate calculations.

[Review vaccine trial data](https://djsho.eu/covid19/trial-data/). Compare clinical measurements, adverse-event counts, case definitions and deaths for Pfizer, Moderna and AstraZeneca. The [file inventory](https://djsho.eu/covid19/trial-data/#files) distinguishes testable data from unavailable or unreviewed sources. The [reproduction guide](research/docs/TRIAL_NUMBERS.md) describes the checks and gaps.

[Inspect synthetic data checks](https://djsho.eu/covid19/synthetic/) across 38 files. Follow one seeded sequence through the published albumin tables, compare alternative seeds and test how much the result depends on the selected rows. The [offline screening instructions](research/docs/SYNTHETIC.md) explain the checks and limits.

[Review Anthony Fauci’s COVID-19 statements](https://djsho.eu/covid19/fauci/) in a separate collection of 19 checks. Compare each quotation with what was known at the time and what emerged later. [Reproduce the CDC mortality comparison](research/scripts/fauci_mortality.py) using the two archived exports described in the script.

[Compare COVID-19 and seasonal flu](https://djsho.eu/covid19/flu/) per 100,000 estimated infections. Explore hospital admission, intensive care and death by age, sex, medical risk and study period where the data allow. The [methods and source tables](research/docs/RESPIRATORY.md) explain the infection estimates, uncertainty and missing groups.

[Compare all-cause mortality](https://djsho.eu/covid19/mortality/) from injection day or view the [Stockholm emergency patients](https://djsho.eu/covid19/flu/emergency/). The [mortality methods](research/docs/EXPLORER.md) explain the three data sources, separate filter options and follow-up limits. The [emergency study notes](research/docs/FLU.md) show how the counts were verified.

Press **/** to search reports, statements and individual sources by title or identifier. Open **Report sources** or **Explorer sources** to search the documents used on a page. **Open in library** keeps the search and filters. Choose **All sources** to widen the search, or **Copy view link** to share a filtered selection. The library includes new editorial citations alongside the references in the published snapshots. Open a report and choose a measure above its chart. Use the arrow keys to inspect points and the table button to read the values. Download the current view as CSV with its population, time window, source and limitations. The address bar keeps the selected view for sharing.

The [visual summaries](website/visuals.py) use the versioned data in [research/data](research/data/). The [trial](website/charts_trials.py), [mortality](website/charts_mortality.py) and [safety](website/charts_safety.py) adapters select the source rows and units. The overview compares two releases of the same official series. The statement breakdown describes only the selected records.

## Two ways to use the project

- [Public website](website/) generates individual pages, searchable indexes, PDF links and portable dashboards. The library distinguishes sources used in an assessment from other citations. Visitors can check an identifier or link and suggest a missing study without creating an account. New submissions are private until an editor publishes a citation.
- [Research application](research/) contains the local review desk, analysis code, source references, tests, aggregate tables and report snapshots. The [research README](research/README.md) explains how to inspect papers, protocols and calculations. Run this application on loopback only.

## Build the public site

Use Node.js 22.12 or later, npm, Python 3.11 or later and PHP 8.2 or later with PDO SQLite. From the repository root run

```sh
npm ci --prefix research
python3 website/build.py
CVL_PAPERS_DIR="$(mktemp -d)" php -S 127.0.0.1:8080 -t dist
```

Open [the local website](http://127.0.0.1:8080/covid19/). Use a disposable store when testing. The PHP development server is intended for local use only. The build replaces `dist/covid19/`. It generates statement pages from the curated records, rebuilds the interactive dashboards from source and copies the reviewed PDF snapshots. Regenerate and review the PDFs separately when data change.

For a hosted installation serve only the contents of `dist/covid19/` under `/covid19/`. Configure the origin and base in the generator and client if hosting elsewhere. The live library and intake API require PHP. The public build contains no admin page or management API. The [paper inbox guide](website/api/README.md) covers the separate identity-protected workspace for manual review. Keep the database, command line tools and development files outside the document root.

## Verify the release

```sh
python3 website/api/test_api.py -v
python3 -m unittest discover -s website -p test_catalogue.py
(cd research && python3 -m unittest discover -s tests -p test_intake.py)
npm --prefix research exec -- playwright install chromium
node website/browser.test.cjs
node website/explorer.test.cjs
node website/admin.test.cjs
npm --prefix research test
npm --prefix research run build
npm --prefix research run test:e2e
```

The website browser test starts a temporary server and isolated submission database. Set `LENS_CHROME` to an installed Chromium executable as an alternative to installing the Playwright browser. The research tests cover curated inputs and code behavior. One original-document test skips when the local source archive is absent.

## Reproducibility and contributions

The repository includes aggregate outputs and cited summaries of published material. Some full recalculations require independently obtained source data, permissions and additional Python dependencies described in the [analysis guides](research/docs/). Clinical records and working libraries are excluded. A successful build does not independently validate the medical conclusions.

Read [how to contribute](CONTRIBUTING.md) to suggest a study, propose a methodological improvement or report a software issue. Editors review new studies manually. Neither visitors nor editors can start research jobs from the website. Changes to the analysis require editorial review and a separate versioned release.

## License

The [MIT license](LICENSE) covers the original software and its software documentation. Scientific reports, data, quotations and third-party material have separate attribution and reuse conditions. No rights to third-party material are granted by the software license. See [notices](NOTICE.md).
