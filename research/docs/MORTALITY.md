# COVID-19 mortality by age and health history

This targeted review covers historical periods from 2020 through March 2024. The dashboard uses public aggregate tables with traceable definitions of death, population, time and exposure. It has 3,194 observations in 68 series, 22 findings and 31 source files. Repeated rows, alternative analyses, supplements and different formats of the same article are not independent studies.

Open **Mortality** at `?view=fatality`. The app imports the aggregate JSON only when the workspace loads. The same view runs offline in the exported HTML. **Findings** links to sources and individual data series. **All data** contains the complete tables, filters and record locations. Exported JSON includes all series, source identifiers, file checksums and findings, regardless of the current selection. The printable report summarises selected results.

| Question | Link parameters | What the denominator includes |
| --- | --- | --- |
| What did the international pre-vaccine model estimate at age 30? | `?view=fatality&age=30` | All estimated infections, fit across settings for ages 1–100 |
| How did risk change for people aged 75+ in England? | `?view=fatality&section=time&group=75%2B` | Survey-based infections with a 60-day death definition. UKHSA's later study has a different rule |
| What was the pattern by age and medical history? | `?view=fatality&section=health&wave=2&days=30` | Danish antibody-based infection estimates. Separate grids cover detected cases |
| Does the association change with adjustment? | `?view=fatality&section=diagnoses&search=hypertension` | Registered adults, positive testers or diagnosed cases, depending on study |
| What was counted in children? | `?view=fatality&section=children` | English and German data on clinically assessed deaths, with each denominator labelled |
| Which deaths had a recorded prior condition? | `?view=fatality&section=records` | Underlying causes, any mention, classifiable certificates and hospital deaths each use their own denominator |

## Interpretation

An infection fatality ratio uses the total estimated infections. Infections are episodes, and a person can experience more than one. A positive-test cohort misses undetected infections and can include deaths unrelated to infection. Surveillance rules can count deaths within a set interval even without clinical evidence that infection contributed. A certificate can list a contributing condition while identifying a different underlying cause. These measures answer different questions.

Preserve each study's geography, dates, age groups, sex, follow-up, death definition and adjustment model. Reported percentages are on a 0–100 scale. HR and OR are relative measures. Fully adjusted estimates should be read alongside the comparators and model terms. Neither an unadjusted share of deaths nor a hazard ratio identifies absolute risk after infection in a named disease subgroup. The review does not infer a missing age-by-diagnosis rate by multiplying different studies' estimates. It cannot establish a particular person's risk today, the intent behind an inconsistency, or the causal effect of a vaccine or variant.

A zero can be a rounded value. Danish Figure 3 also uses 0 for an empty cell. The transcribed value is retained under `reported`, with the estimate marked null for those cells. Other nulls represent suppression, a missing denominator, an invalid interval or an unavailable estimate. The note, source table and available bound distinguish these cases. Death counts and denominator-based intervals can understate sampling uncertainty with rare events.

## Verify and rebuild

The standard app tests require no source downloads. To reproduce the extraction use the private analysis ZIP, which includes the original bytes under `data/raw/fatality`, the aggregate JSON in `data/fatality` and the scripts. Keep the unmodified originals local and respect source licences. The publisher's landing page for a supplement may require following its download link. Hashes refer to the archived bytes, including any publisher metadata.

With Python 3.11 or later, Poppler's `pdftotext`, `openpyxl` and `lxml` installed, run the following in a fresh extracted copy.

```sh
python3 scripts/fatality.py --check
for module in age denmark conditions certificates germany hospital
do
  python3 "scripts/fatality_${module}.py" || exit 1
done
python3 scripts/fatality.py --check --archive ../reproduced.zip
```

The check validates the series and references, available count identities, rounding tolerances, intervals and SHA-256 values. Compare the rebuilt JSON against the original JSON as well. The extracts include manually checked figures, metadata and findings. Review them against new source editions before any refresh. To record new file hashes intentionally, use `python3 scripts/fatality.py` without `--check` after reviewing the changes.

In the app checkout, run `npm test`, `npm run build` and `npm run test:e2e`. To render the offline report, install esbuild in a temporary directory, use Playwright Chromium or set `LENS_CHROME` to a Chrome executable and run the exporter.

```sh
tools_dir=$(mktemp -d)
npm install --prefix "$tools_dir" esbuild
NODE_PATH="$tools_dir/node_modules" node scripts/portable-vaccines.cjs out/mortality --fatality
cp out/mortality/COVID-mortality.pdf public/static/covid-mortality.pdf
```

Test both the local root and an alternate base path. The print stylesheet targets A4. Verify 15 pages, the in-page source links, page numbers and absence of clipped columns. Update the deployed static PDF together with the app build.
