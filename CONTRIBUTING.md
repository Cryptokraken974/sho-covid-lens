# Contributing to COVID Lens

## Suggest a study

1. [Search the library](https://djsho.eu/covid19/papers/) by title or identifier. **Assessed** means a source contributed to an assessment. It does not imply a full-text audit. **Cited** identifies other references.
2. If the study is missing, [check its identifier or public link](https://djsho.eu/covid19/papers/#submit). Prefer a DOI, PubMed ID, PMC ID or ClinicalTrials.gov number. A link should point directly to the source. No account is necessary.
3. Enter the title. You can also choose a report and explain which result the study might change, with a page or table number. Omit personal information, patient records, private links and confidential material.

A reviewer checks the submission privately. Only the citation and its report associations can appear in the library. Editors assess the methods and applicability before changing any published analysis. Include the old value, new value, reason and source when proposing a correction in a pull request.

## Software changes

Use an issue for reproducible software bugs and a pull request for a focused change. Include tests and follow the [scientific charter](research/docs/SCIENTIFIC_CHARTER.md). Use synthetic fixtures or properly attributed aggregate examples. Keep local configuration, logs, participant records, downloaded study files, credentials and submission data out of issues and commits.

Before contributing, run the checks in the README and inspect the staged diff. Verify distribution permissions for every new asset. Do not submit allegations about individuals based on numerical anomalies alone.
