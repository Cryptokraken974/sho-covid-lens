# Sho COVID Lens

A local workspace for tracing COVID-19 research claims to study comparisons, source documents and calculations. Start with **Integrity** to screen trial conduct against a registration, plan PDFs and a published report. The optional local model highlights role-specific masking passages. Each observation can be checked against its sources, reviewed and exported.

## Run locally

Use macOS or Linux with Node.js 22.12 or later, npm and Python 3.11 or later with SQLite support. The Python layer uses only the standard library. Run these commands from this directory. The optional analysis scripts have additional dependencies documented in their respective guides.

```sh
npm ci
npm run dev
```

Open [the review desk](http://127.0.0.1:3000). The app binds to the local machine. Fonts ship with the application. Outside links open the relevant publication or registry in a new tab.

### Data boundaries

This directory contains a local analysis application and precomputed findings. Keep the application on loopback. People who can use an instance can view its collection and modify reviewer decisions. Omit private information from these fields.

Running the app and its tests does not require the original participant files. The publication includes aggregate outputs and summaries of cited published case series. The scripts that originally calculated aggregates are provided for independent review. Some require separately obtained data. Where relevant, the guides describe the expected inputs. Use only inputs you are authorized to process, in a separate directory outside the checkout with owner-only permissions. Do not commit raw records, review notes, databases, access tokens or intermediate extracts. The source archives described in the guides are optional exports. They are not bundled with the code.

### Collect and inspect research

The optional command `npm run collect:benchmarks` fetches nine publications or notices and four trial registrations. Skip it to start with an empty library. The curated cases and previously saved sources work offline.

1. Open [Source library](http://127.0.0.1:3000/?view=library) and choose **Find research**. Search PubMed by topic, title or identifier, or paste a ClinicalTrials.gov NCT ID.
2. Select **Import** and open the saved record. Check coverage and publication status before using any extracted values. For example, [RECOVERY](http://127.0.0.1:3000/?view=library&source=33031652) includes tables when article XML is available.
3. Use **Sources** to verify a download against its SHA-256 digest. **Check for updates** fetches the provider’s current record. **History** lets you compare changes between saved versions.

The local collection lives in `data/raw/corpus.sqlite` and is excluded from Git. Back it up separately. See [Collecting sources](docs/COLLECTION.md) for batch imports, refreshes, rights and extraction limits.

### Audit the numbers

Open [Audits](http://127.0.0.1:3000/?view=audits) and choose **Run checks**. Select a result to compare the printed number with the calculation and inspect the highlighted source cell. Reopen earlier runs or export the evidence as JSON. The CLI equivalent for all current records with tables is `npm run audit:tables -- run --all`.

The [numerical audit guide](docs/NUMERICAL_AUDITS.md) explains percentage replay, p-value constraints, confidence interval checks, coverage gaps and reproduction. The [PubBug adapter](docs/PUBBUG.md) runs only the pinned numerical modules on explicit inputs.

### Review trial protocols

After collecting the examples, run the following from the research directory. The first command is optional. It downloads registry-listed protocols and statistical analysis plans and requires Poppler’s `pdftotext` on your PATH (on macOS, `brew install poppler`). The second works offline with whichever materials are available.

```sh
npm run collect:plans
npm run audit:protocols
```

Open [Protocols](http://127.0.0.1:3000/?view=protocols). Verify the trial link and select a check to compare excerpts on outcomes, masking, exclusions or the analysis population. **Documents** opens page text and original PDFs. **Changes** separates document dates from registration dates. **Versions** lets you save a comparison or import dated ClinicalTrials.gov v2 JSON for the same trial. The current record alone cannot establish outcome switching.

Use **Record decision** to confirm, dismiss or defer a specific observation with a reason. The local archive retains earlier decisions. **Export** includes the pinned comparison and its decision history. See the [protocol review guide](docs/PROTOCOL_REVIEW.md) for reproduction and limits.

### Screen for trial integrity

Open [Integrity](http://127.0.0.1:3000/?view=integrity) to preview checks for each linked paper. **Blinding** separates five trial roles, intervention appearance, treatment guesses, code release and design labels. **Allocation** focuses on enrollment and randomization. Open a row to compare the sources and any candidate plan excerpts.

Choose **Save checks** for a rules-only screen or **Run local AI** to include suggestions from an installed Ollama model. **Record decision** keeps your interpretation with the saved screen. Read [Trial integrity](docs/INTEGRITY.md) for the setup, rules, export format and limitations.

### Investigate data and figures

Open [Integrity → Forensics](http://127.0.0.1:3000/?view=integrity&mode=forensics) and run checks across saved papers. Inspect numerical discrepancies, repeated table blocks, shared accessions and similar image regions. Use **Figures** to see which referenced files were available. **Run with local AI** adds candidate source passages that may help explain a match.

[Private files](http://127.0.0.1:3000/?view=integrity&mode=forensics&private=1) checks CSV or TSV measurement profiles, traces random inputs in XLSX formulas and compares PNG or JPEG files locally in the browser. **Try synthetic data** demonstrates duplicated rows. See [Forensic screening](docs/FORENSICS.md) for reproduction, coverage and limitations.

### Compare evidence across studies

Open [Synthesis](http://127.0.0.1:3000/?view=synthesis). Choose one of five curated questions or select **New question** to compare a binary outcome from 2–12 independent registered trials in the library. You supply reviewed counts, denominators, exact source locations and reasons for combining the studies.

For the 28-day mortality example, select **As reported** to inspect the two original measures separately. Switch to **Risk ratio** or **Risk difference** to calculate from counts. Try dropping one trial in **Sensitivity** or restricting to primary outcomes in **Studies**. Save the analysis to assess **Certainty** and export its inputs, calculations and decisions. Changing a filter, measure or model saves a separate analysis.

```sh
npm run synthesis -- view hcq-mortality
npm run synthesis -- run hcq-mortality --metric rd --model random
npm run synthesis:batch
```

The batch saves the default analysis for each question. Repeating an identical run reuses its record. The [synthesis guide](docs/SYNTHESIS.md) describes the eligibility checks, calculations and limitations.

### Reconstruct a historical decision

Open [Timeline on June 15, 2020](http://127.0.0.1:3000/?view=timeline&claim=hcq-mortality&as_of=2020-06-15). Inspect the dated FDA action, the earlier trial announcement and the study reports under **Later changes**. Use **Appraise statement** to record fit, strength, sources, reasons and a counterpoint. Compare the same statement with later research, then inspect the separate entries in **Review history**.

The [timeline guide](docs/TIMELINE.md) explains how to add institutional statements, verify public release dates for library questions, replay a cutoff and validate an export. The 11 curated WHO and FDA statements are historical examples. This deliberately selected sample cannot establish what an institution knew or provide current medical advice.

### Explore the examples

1. Open **ACTIV-6**. Compare the original and corrected analyzed populations, then inspect the correction notice under **Sources**. The estimates shown are reported values.
2. Open **RECOVERY → Checks**. Compare the event counts at the two cutoffs. The arithmetic check can reproduce crude percentages. Reproducing the published mortality rate ratio requires additional time-to-event information.
3. Follow **Same question** to **ORCHID**. Note which population supplies the mortality denominators and whether the outcome was primary or secondary.
4. Use **Filter** to view the excluded reports. The same retraction rule applies to reports suggesting benefit or harm.

Search by intervention, study, DOI or trial ID. Use `/` to focus search, `Escape` to clear it and `j` or `k` to move between cases outside text fields. Bookmarks and theme preferences stay in your browser. The link icon copies the selected case and section. **Export data** downloads the entire review even when the list is filtered.

## Scope

Curators chose the benchmark sources, study links, locators, inputs, labels and explanatory notes. The checks run against those structured inputs. Journal names and article descriptions are abbreviated. The library stores provider responses separately. A shared DOI can link to several editions. A current capture cannot establish what an earlier edition said.

These examples test software behavior. They cannot establish clinical efficacy, misconduct or accuracy on unseen papers. Newly collected sources have no automatic review decision. Integrity, protocol, synthesis and timeline decisions stay in the local archive and reviewer names are self-reported. Pooled estimates are exploratory. Local AI can suggest masking and forensic context passages. Independent adjudication and automatic recovery of earlier registry editions remain future work.

## Reproduce the checks

| Command | What it verifies |
| --- | --- |
| `python3 -m unittest discover -s tests -v` | Relational validation, rule behavior, provider parsing, extraction, provenance and version handling |
| `npm run prepare:data` | Rebuilds the review from the curated records and fails if a primary decision differs from the benchmark |
| `npm test` | Runs Python tests including offline PubBug replay, generates the snapshot and type-checks TypeScript |
| `npm run format:check` | Checks UI and browser test formatting |
| `npm run build` | Produces the Next.js app, static review endpoint and local collection API |
| `npm run start` | Serves the production build on loopback |

After building, run `npx playwright install chromium` once and `npm run test:e2e` to exercise browser workflows. Playwright starts an isolated preview on port 4598. The default tests use disposable storage under `test-results/`. Set `LENS_TEST_URL` to test an existing local server, `LENS_CHROME` to select a compatible Chromium executable or `LENS_CAPTURE` to save example screenshots.

After collecting the examples, plans and comparisons, run `LENS_AUDIT_SEEDED=1 npm run test:e2e -- e2e/protocols.spec.ts e2e/audits.spec.ts` to check the saved examples. These assertions depend on the source editions and PDF page layout.

The optional live browser test uses real providers and adds a notice to the test library. Run it against a separate store after building.

```sh
export LENS_DATA_DIR="$(mktemp -d)"
LENS_LIVE=1 npm run test:e2e
unset LENS_DATA_DIR
```

## Source rights

This project distinguishes software from the sources it reviews. The software license does not grant rights to the underlying studies, published datasets, short attributed quotations, press materials or external files. Each is subject to its own terms. The [case-source notice](docs/CAUSES.md#attribution-for-published-case-observations) documents the factual selections and the licenses for the original autopsy articles. The [source collection guide](docs/COLLECTION.md#provenance-and-storage) covers the terms for provider material. The [PubBug notice](docs/PUBBUG.md#provenance-and-execution) records the source revision, modifications and [MIT license](vendor/pubbug/LICENSE) for vendored files.

## Development guide

- [Scientific charter](docs/SCIENTIFIC_CHARTER.md) covers neutrality, evidence quality and human review.
- [Audit rules](docs/AUDIT_RULES.md) defines the evidence and decision boundaries for each check.
- [Benchmarks](docs/BENCHMARKS.md) links to primary sources and defines the future evaluation on unseen reports.
- [Architecture](docs/ARCHITECTURE.md) traces one input through validation, the read model, UI and API.
- [Interface design](docs/INTERFACE.md) describes the review workflow and requirements for future screens.

Edit [the source bundle](data/benchmarks.json) and corresponding tests to add a benchmark. Run `npm run prepare:data` after changes during development. Generated JSON stays out of Git. The web app and `GET /api/v1/review` share a validated [contract](app/contract.ts) with a schema ID, rule version and curated-input hash.

## Vaccine audit

Open **Vaccines** to review the 27 December 2026 investigation. Filter the evidence by program, topic and result, inspect exclusions and case counts, and download the complete report. See [reproduction and coverage](docs/VACCINES.md).

## Real-world outcomes

Open **Vaccines → Real-world outcomes** at `?view=outcomes` for the historical comparison following the trial audit. Explore 170 estimates from ten studies, compare the original and corrected English mortality tables, and inspect 21 findings. See [coverage and reproduction](docs/OUTCOMES.md).

## Mortality by age and health history

Open **Mortality** at `?view=fatality` for infection fatality estimates, age and comorbidity comparisons, clinical reviews in children, cause-of-death records and the evidence audit. Download the PDF or the full JSON. See [study coverage, interpretation and reproduction](docs/MORTALITY.md).

## COVID-19 mortality and vaccine risks

Open [Mortality → Vaccine comparison](http://127.0.0.1:3000/?view=comparison). Compare infection fatality among people without recorded conditions with the available Pfizer, Moderna and AstraZeneca evidence. [First 14 days](http://127.0.0.1:3000/?view=comparison&section=early) retains the injection date where the paper permits. [Immunity & ADE](http://127.0.0.1:3000/?view=comparison&section=immunity) distinguishes disease severity from positive tests. See [coverage, definitions and reproduction](docs/COMPARISON.md).

## All-cause mortality from day zero

[Mortality → All-cause deaths](http://127.0.0.1:3000/?view=dayzero) compares blinded trial arms from the day of first injection and recalculates Czech person-time from two population releases. Check recorded health, prior infection, timing, matched strata and cause-of-death revisions independently. [Methods and reproducibility](docs/DAYZERO.md) explains the private inputs and public aggregate outputs.

[Follow-up at ages 77–101](http://127.0.0.1:3000/?view=dayzero&section=older) examines conflicting death weeks, type of test, vaccine, doses, birth cohorts and calendar periods. [Reproduction and limitations](docs/OLDER.md) covers the Czech file discrepancy and comparisons with England, Austria, Norway and the Netherlands.

[The DCCI audit at ages 87–101](http://127.0.0.1:3000/?view=dayzero&section=dcci) compares all six comorbidity scores and checks claims coverage, death reporting and sensitivity to hidden illness. [Methods and reproducibility](docs/DCCI.md) explains the Czech data and how to rebuild the 10,559 comparisons.

[Confirmed follow-up in 2022–23](http://127.0.0.1:3000/?view=dayzero&section=dcci&panel=Follow-up) traces dated events for the 87–101 DCCI zero cohort. [Verification and data requirements](docs/FOLLOWUP.md) explains why the restricted mortality ratio remains unavailable.

[Deaths after vaccination and ADE](http://127.0.0.1:3000/?view=dayzero&section=ade) shows early deaths, sensitivity to later doses, severity after a first recorded infection, Long COVID claims, and the immune, organ and manufacturing evidence. [Methods and reproducibility](docs/ADE.md) describes the two Czech analyses and their limits.

[Causes of death](http://127.0.0.1:3000/?view=dayzero&section=causes) investigates cardiac mortality, autopsies, neurological deaths and clotting. [Sources and reproducibility](docs/CAUSES.md) covers the 28-day Czech analysis, US reports and English workbook checks.

[Ioannidis & Raoult](http://127.0.0.1:3000/?view=dayzero&section=authors) compares the original and corrected Austrian mortality estimates with independent reanalyses of two IHU Marseille cohorts and 44 pre-vaccination surveys. Explore missing vaccination records by care setting, timing from dose to test and the hydroxychloroquine comparisons. [Methods, sources and reproduction](docs/AUTHORS.md) explains the distinct populations and endpoints.

## Public statements on COVID-19 vaccines

[Public statements](http://127.0.0.1:3000/?view=claims) checks what politicians, clinicians, health authorities, media outlets and manufacturers said about infection, transmission, illness, mortality, safety and persistence. [Key checks](http://127.0.0.1:3000/?view=claims&panel=Key+checks) opens twelve examples. [Follow-ups and rulings](http://127.0.0.1:3000/?view=claims&panel=Follow-ups+%26+rulings) collects clarifications, decisions and later official updates. Read the [methods and reproduction guide](docs/CLAIMS.md) for study definitions, selection and source limits.
