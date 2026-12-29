# Synthetic data checks

[Open the dashboard](https://djsho.eu/covid19/synthetic/) · [Reviewed file manifest](../data/synthetic/sources.json) · [Aggregate results](../data/synthetic/results.json)

## Scope and evidence

This is a selected audit of 38 distinct file hashes, including multiple editions of the same data. The selection includes government tables, figure workbooks, clinical extracts and an example already highlighted by [PubBug](https://github.com/dnncha/pubbug/blob/2a920174cba985c53de864f0df99a054b84fbd58/data/workbook-observations.json#L1784-L1823). The example informed development of the window test. This is a reproduction on the same underlying file, with an additional sensitivity analysis. It cannot measure clinical sensitivity, specificity or how common fabrication is.

### PLOS ONE study

The [study of 300 children with MIS-C](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0313843) describes retrospective data collection from medical records. The publisher's S1 File and the corresponding versioned PMC file have identical SHA-256 digests. We found no explanation of these sequences in the published methods. We did not examine original hospital records or interview the authors.

- In Sheet1, the initial 250 numeric albumin cells did not trigger a screen. Sliding 32-row windows produced 15 overlapping flags from AZ111 through AZ156, all on the same alignment. We count one lead.
- PubBug reported two transformations of the uniform draws from NumPy RandomState(42). The [replay](../scripts/synthetic_audit.py) uses 195 draws with zero-based slices. It rounds 1 + 2.5 × u[4:50] and 3.6 + 1.8 × u[50:195] to one decimal. The first 46 values and 133 of the next 145 match. The second segment falls below our automatic correlation threshold. The 12 residual differences remain in the denominator. The program does not amend the values.
- Holding the transformations, positions and lengths fixed, the largest alternative total was 19 matches among the other 125 seeds. This post-selection comparison is descriptive. It cannot recover how many configurations were tried before the original observation. The sequence alone cannot uniquely identify a software package.
- All 191 predictions preserve the classification at 3.5. We checked the IF formula in BA for all 300 rows and compared the classification with every cached BA cell. The sum agrees with [Table 3](https://doi.org/10.1371/journal.pone.0313843.t003). Crossing it with cardiovascular involvement in K reproduces [Table 5](https://doi.org/10.1371/journal.pone.0313843.t005). The abstract and the Results text disagree about the association.
- The crude odds ratio is (a × d) / (b × c) for counts of low and normal albumin with involvement, then low and normal without. The approximate 95% interval uses log(OR) ± 1.96 × √(1/a + 1/b + 1/c + 1/d). The CSV includes the two-sided uncorrected Pearson test of independence. Its p-value concerns the contingency table. It cannot establish how the values were generated.
- All 191 observations lie in the same comparison group. Removing the 179 matches alone leaves 121 rows. Removing both blocks leaves 109. Exclusions depend on the released numbers and disproportionately shrink one group. Treat both calculations as sensitivity analyses with selection bias. Even if the numeric values were substituted, the underlying categories could have been genuine. Resolving this requires confidential reconciliation with original laboratory records, the coding rules and a history of transformations.

## Screen one file offline

Use CPython 3.13 and Node 22.13 or later. Run inside the research directory in an isolated environment. Keep the input and detailed output outside all web and repository directories. The command accepts a local file only. It contacts no services, executes no spreadsheet formulas and needs no AI model.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-numbers.txt
.venv/bin/python -m unittest discover -s tests -p test_number_screen.py
.venv/bin/python -m lens.number_screen "$INPUT_FILE"
```

The optional `--prefix-only` skips the moving test. The scanner accepts XLSX, CSV and TSV up to 64 MiB with additional limits on expansion and cell counts. It reports file hashes, column letters, sheet numbers, row spans, generator settings, correlations and errors without observed values. Treat precise locations, scale and intercept as sensitive. Inspect private inputs for identifiers, prespecified randomisation, simulations, imputation and pseudonymisation before interpreting a match. The public website serves already reviewed aggregates and has no analysis endpoint.

## What was measured

1. **Formula search.** The reader scans worksheet cell formulas, including hidden worksheets, for RAND, RANDBETWEEN and RANDARRAY outside quoted text. Formula-like text in a delimited file is a separate signal. The scanner excludes Excel dates and cached formula outputs from numeric comparisons. It does not interpret named formulas, VBA, external workbooks, pasted values, or whether a particular branch actually executed. Trace potential dependencies using the existing [workbook review](FORENSICS.md).
2. **Column starts.** Use the first 250 available numeric values in file order or the entire numeric column if shorter. Skip starts with fewer than eight values or fewer than six distinct values among the first 60. A prefix can span missing rows. Counts of columns refer to columns with at least one usable value. The file expansion in the dashboard identifies selected clinical fields. Other workbooks can include administrative or derived numbers.
3. **Moving windows.** Test each contiguous group of 32 numeric rows with at least six distinct values. Do not bridge missing values. The test can detect a sequence that starts partway through a column. It will miss shorter internal runs. It is vertical only.
4. **Fixed reference library.** Use the 125 PubBug seeds and 5489, listed in results.json. Use offsets 0–4 inclusive for legacy NumPy normal, Python random, R runif and rnorm, and NumPy PCG64 uniform and standard normal. Use 0–24 for the legacy uniform and MATLAB-compatible normal references. MATLAB twister uniform and NumPy legacy uniform can share outputs. Count shared references once. This gives 10,080 settings per eligible window or start.
5. **Thresholds.** The highest positive Pearson correlation must reach 0.9999 for 8–11 numbers or 0.999 for longer sequences. The fitted slope and intercept describe scale and shift. The CLI distinguishes a maximum raw difference at most 1e-12 from a fit with maximum residual at most 1e-12 times the observed range and from correlation alone. The clinical replay separately requires equality after the stated rounding. Multiple comparisons and overlapping tests can create misleading high correlations.
6. **Coverage limits.** Other seeds, software, variable order, rounding, censoring, gaps, negative slopes, nonlinear transforms and different distributions can defeat the screen. The method cannot authenticate a file. Published population tables generally say little about the generation of individual records. A random formula may document an entirely appropriate study procedure.

## Reproduce the snapshot

Download the original files in the manifest only where permitted. Use the reviewed id and format to name each local file, e.g. `misc.xlsx` for the PLOS S1 File. Retain the source order. The manifest links to articles and trial records for individual-level sources. The trial file IDs and hashes correspond to the [existing release metadata](../data/dossiers/micro.json). Use restricted owner-only permissions for clinical inputs. This repository does not redistribute participant files.

For a focused reproduction, run the following in the same environment with INPUT_FILE set to the PLOS workbook. It checks the source hash before reading the classifications.

```sh
.venv/bin/python -c 'from scripts.synthetic_audit import replay; from pathlib import Path; import os,json; print(json.dumps(replay(Path(os.environ["INPUT_FILE"])), indent=2))'
```

For the complete snapshot install the extra readers and prepare all 38 files. Set INPUT_DIR and OUTPUT_FILE to private paths. A missing file, altered digest, unreviewed finding or unexpected pattern stops publication. The command writes only to the specified output and does not change the website.

```sh
.venv/bin/python -m pip install -r requirements-numbers-clinical.txt
.venv/bin/python -m scripts.synthetic_audit "$INPUT_DIR" "$OUTPUT_FILE"
```

The selected fields are AGE for the four XPT releases, baseline height, weight and derived BMI in the Moderna JMP file, and age in the Marseille workbook. Missing or redacted fields are omitted. Do not infer coverage of endpoints, other trial products or other sheets from these screens. Only the reviewed snapshot feeds the static site. Review any future match locally and update the code, manifest, tests and interpretation together.

## PubBug provenance

The [MIT notice](../vendor/pubbug/LICENSE) applies to both copied sections at revision `2a920174cba985c53de864f0df99a054b84fbd58`. The two files supply public reference sequences only. No clinical observations are sent to Node.

- [supplement.ts](https://github.com/dnncha/pubbug/blob/2a920174cba985c53de864f0df99a054b84fbd58/src/lib/forensics/supplement.ts) lines 10–26 and 64–368 plus the seed-list export. Upstream SHA-256 `8b9be266390a48c93a610372ca0e8c639c19ea128272418c201317812c8f86ff`.
- [matlab-ziggurat-prng.ts](https://github.com/dnncha/pubbug/blob/2a920174cba985c53de864f0df99a054b84fbd58/src/lib/forensics/matlab-ziggurat-prng.ts) lines 3 and 21–207. Upstream SHA-256 `f5b521ca12d797888b81156ebe65a0d4b06bf03d54e5350db9f288442144a537`.
- [Local reader and comparison code](../lens/number_screen.py) verifies the local file digests, adds the two PCG64 references, tests all specified settings and keeps the best fit per window. It does not run PubBug's full workbook pipeline. The [arithmetic adapter](PUBBUG.md) retains its own pin.
