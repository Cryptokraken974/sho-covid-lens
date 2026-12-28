# Numerical audits

Phase 2 checks selected values in extracted article tables. Start with **Audits** to see how much of the library can be inspected. A source without tables has no eligible input. A table with zero recognized cells remains unassessed. A retracted publication can still be inspected for historical purposes.

## Review a result

1. Choose **Run checks** for current sources with tables awaiting a run, or open a single source and run it there. When all eligible current versions have results, the queue offers to run them again. The batch covers eligible sources across the library, independent of list filters. Keep the queue open during the batch. Each completed run is saved separately.
2. Select a source and filter by **Needs review**, **Unassessed** or **Consistent**. Search by row, column, reported value or table. A value can pass one specific constraint even if its underlying analysis is invalid.
3. Inspect the reported value, calculation, precision and cited cells. **View cell** opens the precise saved version and highlights the value in its table. Read the caption, footnotes and surrounding rows. Verify merged cells and group sizes against the original article. One-based row and column numbers refer to the extracted grid including blank placeholders.
4. Use **Run history** to switch runs. A new source revision needs a fresh audit. A link to a selected check includes the source ID, local version, run digest and one-based check number within that saved run. It works in a workspace with that archive.
5. Download **Export run** to keep the result, engine versions, file hashes, inputs and outputs. The export can include source text. Review rights before sharing it. **Run details and original files** links to the XML downloads.

## Rules and limits

| Rule | Tested condition | Limits |
| --- | --- | --- |
| Percentage | Compute 100 × numerator ÷ denominator using decimal arithmetic and round half up once to the printed number of places. Compare with the printed value. Replay the same numeric inputs with [PubBug](PUBBUG.md). | The denominator may come from the cell, adjacent fraction or a single aligned group heading. Check exclusions, subgroups, missing data and weighting. Repeated events can exceed person counts. Verify the unit before treating a flag as an error. |
| P-value | In an explicitly labelled column, check that a value or inequality admits a probability in the unit interval. | A printed zero may be rounded. Missing values and ambiguous formats are unassessed. The original hypothesis test, assumptions and multiplicity adjustments are outside this calculation. |
| Confidence interval | In a labelled column, check limit order and whether the displayed estimate lies between them. | A flag prompts inspection of the interval method, scale, placement and rounding. The calculation does not estimate standard errors, recompute limits or compare treatment effects. |

Recognizable percentage patterns include an inline fraction with a percentage, a fraction beside a percent column, and counts with a clear percentage convention and an aligned group size. The parser accepts up to 12 digits for counts and six decimal places for percentages. It preserves the original cell, including middle-dot decimal separators. It never solves for a denominator that makes the printed result fit. Conflicting bases and recognized non-crude contexts prompt inspection. Unsupported formats may go undetected. The unassessed count includes only recognized candidates.

**Consistent** means a particular local arithmetic or bounds check passed. **Needs review** means a rule flagged a discrepancy or a checker disagreed. **Unassessed** means the available information could not support that check. PubBug failures appear separately from the local result. Even perfect agreement cannot validate an extracted denominator, underlying observations, study design or medical claim. Follow the [human review policy](SCIENTIFIC_CHARTER.md#human-review-and-corrections).

**Rounding example.** The saved [retracted report, Table 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC7255293/#tbl2) shows 54,403 and 67.1% against a control group of 81,144. The fraction gives approximately 67.04500641%. Direct rounding gives 67.0%. Rounding first to 67.05% and then to 67.1% reproduces the displayed value. This is a possible explanation. The table alone cannot establish which steps the authors took. See the [retraction notice](https://pubmed.ncbi.nlm.nih.gov/32511943/) separately.

## Reproduce locally

The audit commands use the same local collection as the app and require no network access. A single-source command defaults to the latest revision. The HTTP API requires an explicit revision.

```sh
npm run audit:tables -- index
npm run audit:tables -- run --all
python3 -m lens.audit run 33031652 --revision 1
python3 -m lens.audit view 33031652 --revision 1
```

Append `--uid DIGEST` to the view command to select an earlier run by its full digest. The batch skips sources without extracted tables. It keeps successful runs if another source fails. Each run verifies the raw file hashes and re-extracts the article tables before checking cells. A changed extraction blocks a new run against the older grid. Existing reports remain readable.

The system limits each run to 2,000 candidates in table order, with percentages before bounds within each table. Runs that reach the cap with more candidates are marked partial. A report above 16 MiB is rejected before storage. Exact source data, results and timestamps are stored locally in the Git-ignored library database. SQLite triggers block updates and deletions through the application. An operator with filesystem access can alter a local database. A digest alone does not establish authorship.

Verify a downloaded run by hashing the canonical JSON of its report. Substitute the exported filename in this command.

```sh
python3 -c 'import json,sys; from lens.archive import encode; from lens.audit import digest; data=json.load(open(sys.argv[1])); sys.exit(0 if digest(encode(data["report"]))==data["uid"] else 1)' audit.json
```

## Validation

The default browser tests run against a disposable store and synthetic XML. The optional saved-paper regression test expects the starter records and a completed batch with the example above. Provider records can change. If the test fails, inspect the saved source version before revising expectations.

```sh
npm run build
npm run test:e2e
LENS_AUDIT_SEEDED=1 npm run test:e2e -- e2e/audits.spec.ts
```
