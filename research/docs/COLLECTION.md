# Collecting sources

Use the local archive to preserve what a provider returned and see which material can be inspected. Imports stay separate from the [curated benchmarks](BENCHMARKS.md). A saved record has no automatic clinical verdict or audit decision.

## Collect and revisit a record

Run these commands from the research directory with Python 3.11 or later on macOS or Linux. The collector uses the standard library, including SQLite and POSIX file locking.

```sh
python3 -m lens.corpus search 'hydroxychloroquine AND COVID-19' --page 1
python3 -m lens.corpus import 36807465 38754014 NCT04885530
python3 -m lens.corpus import '10.1056/NEJMoa2022926'
python3 -m lens.corpus list
python3 -m lens.corpus read 36807465 --revision 1
python3 -m lens.corpus refresh
```

Search returns candidates without adding them to the collection. Use a numeric PMID for an exact publication, or an NCT ID for a trial registration. DOI and PMCID lookups must resolve to a single PubMed citation before import. A correction notice has its own PMID. Import the original and notice separately to inspect both.

Run `python3 -m lens.corpus seed` to collect the starter publications, notices and registrations. This fetches current provider records. It cannot reconstruct earlier editions or the separate RECOVERY preprint. Batch operations keep successful imports and return a nonzero exit code if any import fails. Rerun individual IDs to retry. Refresh checks all saved IDs on demand.

## Coverage and sources

| Record | What to check |
| --- | --- |
| [PubMed E-utilities](https://www.ncbi.nlm.nih.gov/sites/books/NBK25499/) | Search uses relevance ranking, 10 hits per page and a limit of 1,000 pages. The hit count can include book chapters that the article importer skips. A citation has `metadata` or `abstract` coverage unless a body was also extracted. Publication dates use the indexed article date when present, then the issue date at available precision. |
| [PubMed Central OAI-PMH](https://pmc.ncbi.nlm.nih.gov/tools/oai/) | A PMCID triggers a request for reusable article XML. The importer validates identifiers and requires body text for `full_text`. The PubMed abstract and article abstract remain separate because they may differ. Check the warnings if only citation data is available. |
| [ClinicalTrials.gov API v2](https://clinicaltrials.gov/data-api/api) | `registry` covers [selected current fields](https://clinicaltrials.gov/data-api/about-api/study-data-structure), including design, masking, eligibility and outcome time frames. The publication date denotes first posting. Check the timeline for later updates. Earlier registry editions, results tables and attached files are outside this import. |

The separate [protocol review workflow](PROTOCOL_REVIEW.md) can download supported PDFs listed in a saved registration from `cdn.clinicaltrials.gov`. It stores original bytes, extractor version, page text and hashes. The study record remains unchanged. Import dated registry JSON separately to compare editions.

Full-text extraction preserves section locators, figure captions and readable table cells. Check merged cells against the original. The collector lists detected supplement references without downloading the files. It does not read figure images or PDF scans. An absent extracted value can reflect a coverage gap.

PubMed status and related PMIDs come from indexing and linked notices. An article marked `retracted` and its `retraction` notice are distinct records. An `updated` label alone cannot tell you which numbers changed. Verify the cited material before revising a case.

## Provenance and storage

- The default store is `data/raw/corpus.sqlite`, excluded from Git. Set `LENS_DATA_DIR` to the same private directory for all processes sharing a collection. The database contains source text and raw files.
- Each new revision retains the retrieved bytes, provider URLs, SHA-256 digests, extraction and UTC capture time. Raw reads verify the digest. The archive compares citation bytes, the article XML inside the OAI envelope and normalized registry JSON. Identical consecutive content adds a check time without replacing the snapshot. Changes can reflect metadata alone.
- Revisions count local observations of changed content. They do not prove a publisher's revision number, a change date or what was public at an earlier time. If full text becomes unavailable and the citation is unchanged, the refresh reports an error and keeps the previous revision. If the citation changed, the library saves the new citation on its own so a correction or retraction remains visible. The earlier full text stays in History.
- Search terms and identifiers go to the relevant provider. Never submit private patient information. The transport restricts requests to four HTTPS hosts, rejects redirects, caps responses at 12 MiB and spaces requests sharing the same store. No arbitrary file or URL crawler is enabled.

Consult [NCBI’s usage policies, disclaimer and copyright notice](https://www.ncbi.nlm.nih.gov/home/about/policies/), each article’s license and the [ClinicalTrials.gov terms](https://clinicaltrials.gov/terms-conditions) before reuse or distribution. Keep provider attribution and distinguish local extraction from the original records.
