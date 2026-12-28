# COVID-19 vaccine audit

Open `?view=vaccines` in COVID Lens. A stable finding link uses `?view=vaccines&entry=pfizer-imbalance`. Sections are available by name, e.g. `?view=vaccines&section=math`. The report is a dated editorial review with reproducible aggregate checks. It has no write access to reviews or synthesis. The real-world comparison is a separate project stage.

## Evidence and privacy

* `data/dossiers/{pfizer,moderna,az,registry,micro}.json` hold findings, original URLs, dates and physical page addresses. Source IDs join across these files. The archive has 72 document files including a ZIP and the PDF extracted from it. Electronic registry versions and multiple views of a trial belong to one evidentiary record. Dates are document dates, meeting dates, public production dates or registry updates. They are distinct from data cutoffs.
* `data/raw/dossiers` holds local originals. Preserve versions when fetching newer records. Each copy must match its SHA-256 in `scan.json`. The portable package includes a separate source index and a ZIP with only these files.
* Five public FDA disclosures obtained from PHMPT production archives were matched against FDA Box file metadata and should be stored in a separate `~/.covid-lens-inputs` directory. They are excluded from the downloadable package and web app. Never put participant rows in the site, logs or version control. The separate JMP file has been hashed only. Source links, archive members and digests are recorded in `micro.json`.
* The site imports public aggregate JSON at build time. An update to the findings requires rebuilding the downloadable PDF, the offline report and the web app. `aggregates.json` contains only totals and aggregate diagnostics. The deidentified files can be analyzed locally using the checks below. No row contents are needed to build or serve the report.

## Reproduction

Run these commands from the research directory with the archived versions in the paths above. The PDF scan needs Poppler and a Python environment with NumPy, Pillow and pypdfium2. For a fresh review, use an empty private scratch directory as the optional final argument for image contact sheets. The script replaces the derived scan results. Preserve the frozen results when testing a different corpus.

```sh
uv run --python 3.12 --with pypdfium2 --with pillow --with numpy python -m lens.vaccine_scan
uv run --python 3.12 --with pyreadstat --with pandas python lens/vaccine_subjects.py > /tmp/lens-subject-check.json
diff data/dossiers/aggregates.json /tmp/lens-subject-check.json
npm test
npm run build
npm run test:e2e
```

The event replay uses an earlier infection as a censoring proxy. Primary risk and person-time checks use crude ratios. The reported models can differ because of stratification, censoring, endpoint definitions or rounding. The procedure does not reconstruct encrypted randomization, authenticate individual observations or infer motive.

The document scanner compares fractions with their displayed precision, including European decimal dots and upper bounds. It allows decimals in parentheses without a percent sign on the same line. This can capture another unit, as in the early Moderna briefing. Image analysis compares decoded RGB objects and textured grayscale reductions under eight rotations and reflections. A matching PDF object can be clipped differently on each page. The comparison log includes layout and decoration. Resolve candidates against rendered pages and their captions.

For the portable report, use a temporary esbuild installation and the project Playwright browser. Set `LENS_CHROME` to an installed Chrome executable if needed.

```sh
exportTools=$(mktemp -d)
npm install --prefix "$exportTools" --ignore-scripts --no-audit --no-fund esbuild@0.27.4
NODE_PATH="$exportTools/node_modules" node scripts/portable-vaccines.cjs out/vaccines
cp out/vaccines/Vaccine-audit.pdf public/static/vaccine-audit-2026-12-27.pdf
npm run build
```

The export includes an offline interactive HTML file with fonts and data embedded, a PDF with source links, a JSON evidence bundle and screen previews. The source documents and restricted datasets remain separate.
