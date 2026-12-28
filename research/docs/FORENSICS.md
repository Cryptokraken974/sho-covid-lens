# Investigate data and figures

Open **Integrity → Forensics** to screen the shared public archive. Use **Private files** for a browser-only analysis of de-identified source files. A finding identifies a reproducible pattern. Establishing fabrication or intent requires further evidence, including original records. An apparently clean report cannot establish authenticity.

## Shared archive

1. Check **Papers** for the publication editions and status. The comparison uses up to 80 most recently captured research papers. It includes retracted papers for historical investigation and excludes registry entries, corrections and retraction notices. Abstract-only editions can supply identifiers but lack article tables and images.
2. Check **Figures** for each source reference. Fetching is optional and uses the named raster file in a matching PMC edition through the [PMC AWS distribution service](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/). A referenced file can be missing from the package. Consult the license of the original source before sharing. Only JPEG and PNG files up to 4 MiB and 24 megapixels are supported. The library stores original bytes, URL, time and SHA-256. A warning in the original article extraction describes that extraction step. Forensic run coverage appears separately.
3. Choose **Run checks** or **Run with local AI**. The second option runs the same checks and asks the locally installed Ollama model to select a possible explanation from bounded excerpts. The model can abstain. It receives no local uploads or reviewer notes. Up to eight leads receive up to six candidate passages each within an overall limit of 8,800 passage characters. Inspect the selected passage before drawing any inference. It can be irrelevant, and it cannot change the measured results.
4. **Review** highlights discrepancies for verification. **Context** identifies similarities that can reflect common samples or other legitimate reuse. Check whether a repeated block is an overall analysis and its subgroup, an amended table, a shared control or a genuinely independent sample. **Record decision** appends a self-reported name and rationale. Confirm only the specific observation. Historical decisions remain attached to their saved report.
5. Export the JSON to preserve the evidence, model identity and decisions. Rerunning on the same inputs and producing identical output reuses the saved ID. A new source edition or collected figure changes the input fingerprint. Saved reports stay available through the history menu. Decisions are outside the report digest.

### What the checks measure

| Check | Evidence and limits |
| --- | --- |
| Arithmetic | Replays supported percentages with the pinned PubBug calculator. Also tests p-value and confidence interval bounds. Check footnotes, denominators, precision and double rounding. Unassessed candidates are counted separately. |
| Statistical consistency | Compares identically labeled variables in tables that divide an apparently equal population into groups with explicit sample sizes. Requires at least two overlapping labels. Checks summed counts, weighted means and pooled SD ranges including within-group and between-group variation. Both sample and population SD conventions and displayed precision are allowed. A shared total does not guarantee identical participants or missingness. |
| Integer means | On explicitly recognized counts or integer scales, checks whether the rounding interval for the mean multiplied by the group size contains a whole number. Includes ties. This limited check draws on [Brown and Heathers, GRIM](https://doi.org/10.1177/1948550616673876). Averaged items, weights or a differing denominator can invalidate the premise. |
| Data reuse | Looks for distinctive contiguous six-cell numerical blocks across or within tables. Reports identical values under conflicting group sizes or one differing result under matching labels. Also compares four time-aligned control fractions in the same paper. Low-information cells, arbitrary row permutations and differently organized tables may hide matches. The table comparison count includes eligible within-table searches. |
| Study links | Identifies shared NCT registrations and selected dataset accessions in the saved text. A reference can be a citation to prior work. Check enrollment, sites and data provenance separately. |
| Figures | Uses the same pixel comparison module for public and local images. Screens up to 12 raster figures per run, scaled to at most 640 pixels per side. Compares full panels under reflection and quarter-turns, high luminance correlation and local textured patches. Marks matched areas in analysis coordinates. Blank images, small edits, extensive compression, rescaled regions and non-duplicate manipulations can escape detection. Standard layouts or repeated controls can produce benign matches. See [ORI forensic image samples](https://ori.hhs.gov/samples). |

Counts measure different units and should not be combined into a score. A search cap or skipped low-information input is identified in the coverage section. The image screen does not assess edits to individual chart points, biological authenticity or whether a historical correction was warranted.

### Reproduction

Run these commands after importing articles. The figure collection step makes public network requests. It keeps successful downloads and returns a nonzero exit code when a listed figure cannot be retrieved. Screening works offline with available sources. The AI option requires the same local setup as [Trial integrity](INTEGRITY.md).

```sh
npm run collect:figures
npm run audit:forensics
npm run audit:forensics -- --ai
npm run forensics -- view
```

Verify a downloaded report in the research directory.

```sh
python3 -c 'import json,sys; from lens.synthesis import digest; x=json.load(sys.stdin); assert digest(x["report"])==x["uid"]' < report.json
```

Deployment includes `lens/figures.mjs`, `app/pixel-analysis.ts` and the locked Sharp dependency. The Python bridge invokes Node for bounded image decoding and comparison. It never accepts a user-supplied path, model prompt or arbitrary URL. The application stores reports, source media and decisions in separate append-only tables.

## Private files

Private files are processed on the device running the browser. Results are separate from the shared archive. Select the appropriate mode, choose files together, and click **Analyze locally**. The optional JSON download contains anonymous file positions, aggregate results, locations and interpretation prompts. Keep your own mapping from file numbers to original files. Treat even aggregate reports as sensitive. Do not include identifiable records or data you lack permission to process.

- **Patient records** accepts up to eight UTF-8 CSV or TSV files, 8 MB total, with a header, up to 128 columns and 50,000 records each. Total limits are 100,000 records and 500,000 fields. It compares repeated complete numeric profiles and blocks, related columns, cycles and terminal digit concentration. Numeric header matching and identifier exclusion are heuristic. Repeated visits, rounding, scoring rules and unit conversion can produce matches. Rows include the header and columns start at one. Exporting a workbook as CSV can discard the underlying formulas.
- **Workbook formulas** reads up to eight macro-free XLSX workbooks, 16 MiB combined, with limits on decompression, XML and formula count. It looks for random functions and follows supported A1 references and ranges without evaluating formulas. Sheet numbers follow workbook order. A reference shows a possible dependency. Check for legitimate allocation, simulation or imputation and verify which output was used. Dynamic, external, named, shared and spilled references can limit coverage. This mode does not treat cached workbook values as observed patient measurements.
- **Figure comparison** accepts up to 12 PNG or JPEG files totaling 32 MiB. Compare suspected individual panels for best sensitivity. The file names and rendered images stay out of JSON exports.

The synthetic example uses invented rows and labels its report accordingly. Regression fixtures establish software behavior, with no measured clinical sensitivity, specificity or fraud detection rate.
