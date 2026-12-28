# Protocol review

Use a specific publication, trial arm and registration edition to ask what investigators planned, what they reported and what remains uncertain. Start by checking the population, intervention, comparison and time window. A platform registration may cover several diseases, cohorts or treatment arms.

## Reproduce a comparison

From the research directory, collect the [ORCHID publication](https://pubmed.ncbi.nlm.nih.gov/33165621/) and [registration](https://clinicaltrials.gov/study/NCT04332991). Skip the import if you want to preserve the existing collection unchanged. Install Poppler’s `pdftotext` on your PATH for optional plan extraction.

```sh
python3 -m lens.corpus import 33165621 NCT04332991
python3 -m lens.protocol index
python3 -m lens.plans NCT04332991
python3 -m lens.protocol save 33165621 NCT04332991
python3 -m lens.protocol view 33165621 NCT04332991
```

Links come from an NCT ID in the abstract or extracted article text, or a registry results citation when the article supplies no NCT ID. A mention can refer to another trial. Verify each candidate, especially when several IDs occur together.

For all saved registrations, run `python3 -m lens.plans` to collect supported documents. Run `python3 -m lens.protocol batch` to save comparisons for currently linked pairs using their latest local revisions. The batch runs offline and prints the PMID, NCT ID and report digest. It skips historical links and makes no earlier-edition comparison.

The [protocol PDF](https://cdn.clinicaltrials.gov/large-docs/91/NCT04332991/Prot_000.pdf) and [statistical analysis plan](https://cdn.clinicaltrials.gov/large-docs/91/NCT04332991/SAP_001.pdf) illustrate the difference between document dates and upload dates. Check signatures, amendments and the applicable arm. The collector accepts listed protocol and analysis plan PDFs up to 12 MiB, with up to 8 MiB of extracted text. There is no OCR. Up to three passages per topic per file are keyword matches with PDF page numbers. Check the original pages for context. The automated checks compare publication and registration fields. Plan passages support manual review.

In **Changes**, an explicit table of protocol versions, dates and primary endpoints can appear beside a page link. Extraction requires a recognized header and at least two unambiguous single-line rows. It retains footnote markers. Read the original definitions, particularly when the label stays the same. A table in a later document cannot establish when each earlier version was public. Scanned pages, wrapped rows and other table layouts need manual review.

## Compare dated editions

Inspect the [registry history](https://clinicaltrials.gov/study/NCT04332991?tab=history). The [current JSON download](https://clinicaltrials.gov/api/v2/studies/NCT04332991) describes the record available now. **First posted** dates the initial public record. **Last update posted** dates the selected edition. Submission, study start, completion and local capture dates have separate meanings.

History import is manual. Use a preserved [ClinicalTrials.gov v2](https://clinicaltrials.gov/data-api/about-api/study-data-structure) JSON file for one matching trial, up to 4 MiB. It must include a complete last update posting date and protocol content. Verify the file’s origin and date independently. The digest identifies its exact bytes.

```sh
python3 -m lens.history import NCT04332991 earlier.json
python3 -m lens.history list NCT04332991
python3 -m lens.history read NCT04332991 EARLIER_SHA256
python3 -m lens.protocol save 33165621 NCT04332991 --article 1 --registry 1 --selection v1 --baseline EARLIER_SHA256
python3 -m lens.protocol view 33165621 NCT04332991 --uid REPORT_SHA256
```

Replace the filenames, digests and local revision numbers with your own. The article and registry revisions pin the pairing and document inventory. The selection supplies the comparison fields. Both selection and baseline accept local registry revisions such as `v1` or imported file digests. The baseline must have a strictly earlier posting date. Local version numbers count captures. They cannot establish original registration order.

Check changes in outcome roles, timing, descriptions, masking and eligibility. Renaming or ambiguous matches can leave an outcome on only one side. A difference between editions cannot establish when investigators made a decision, what results they knew or why they changed the plan.

## Read and challenge the findings

| State | Interpretation |
| --- | --- |
| Aligned | The tested attributes agree. Verify the exact outcome, population and time origin. |
| Documented | A relevant passage describes a procedure. Confirm its implementation separately. |
| Needs review | Inspect the apparent difference or qualification and competing explanations. |
| Unclear | The available passages or rules cannot resolve the question. |

The rules recognize selected English-language declarations. They can miss composite outcomes, indirect descriptions and details outside available text. Distinguish study-day numbering from elapsed follow-up. Check who knew the assignment and when. A participant’s guess or a monitoring committee’s interim review alone cannot establish assessor unblinding. Separate eligibility screening, exclusions after assignment, missing assessments and imputation. Registry enrollment can span multiple comparisons.

Reviewer decisions append a reviewer name, rationale, timestamp and choice to one check in one saved comparison. Confirm the specific observation, dismiss it with an explanation or defer it for more evidence. Earlier entries remain visible. Identical reports share a digest. A changed report has separate decisions. Follow the [scientific charter](SCIENTIFIC_CHARTER.md) before sharing consequential findings.

Reports, imported files and reviewer notes stay in the [local archive](COLLECTION.md). Collection requests send identifiers to providers. Original files can include contact details. Keep private patient information out of imports and notes, restrict archive access and check reuse terms before distributing exports.
