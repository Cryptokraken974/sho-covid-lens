# Architecture

The application separates the read-only benchmark built from [curated evidence](../data/benchmarks.json) from a local library of collected records. Python validates the benchmarks and runs their checks at build time. The browser receives a complete review with the source trail for each case. The library retrieves its index, individual snapshots and downloads on demand. A DOI or registry match links these views without changing the curated evidence.

## From evidence to screen

```text
data/benchmarks.json
    │
    ├── lens/model.py + schema.sql     validate in an isolated SQLite transaction
    ├── lens/rules.py                  evaluate structured facts and arm percentages
    └── lens/build.py                  compare expected states and assemble the review
             │
             ▼
    app/generated/review.json
             │
    app/report.ts ── app/contract.ts   validate at the TypeScript boundary with Zod
             ├── app/page.tsx          pass the typed review to the workspace
             └── GET /api/v1/review    expose the same static report to other readers
```

Run `npm run prepare:data` after changing inputs or checks. The development and production build scripts include this step. Edit the source bundle or the builder, never the generated JSON. The benchmark database is discarded after projection. Serving the collection requires the Python source and interpreter at runtime.

## Phase 1 collection

```text
Library / Reader → app/client.ts → /api/v1/corpus  (validated by app/corpus.ts)
                                          │
                                    stdin JSON
                                          ▼
CLI ────────────────────────────► lens/corpus.py
                                    ├─ publications.py / registry.py → transport.py
                                    ├─ extract.py → sections, tables, locators, warnings
                                    └─ archive.py → data/raw/corpus.sqlite
```

The [Node route](../app/api/v1/corpus/route.ts) validates the request, launches a short-lived Python process with a fixed argument list, and checks its response against [Zod schemas](../app/corpus.ts). Run it on loopback from the research directory. The app expects one trusted local user. Local host and origin checks do not provide authentication for public deployment.

| Request to `/api/v1/corpus` | Response |
| --- | --- |
| `GET` or `GET ?download=inventory` | Latest summary per PMID or NCT ID, optionally as a JSON attachment |
| `GET ?id=33031652&revision=1` | One record with its history and file references. Omit revision to read the latest |
| `GET ?id=33031652&revision=1&kind=article` | Verified download of a specific `article`, `citation` or `registry` file |
| `POST {"action":"search","query":"COVID-19","page":1}` | Provider matches without saving records |
| `POST {"action":"import","id":"33031652"}` | Import or refresh by PMID or NCT ID, returning the record and a change flag |

Network calls happen before the write transaction. A file lock limits concurrent provider requests from the CLI and app. The collector checks source identifiers before combining a citation and article. Each revision references raw objects by SHA-256 digest and stores an extraction, extractor version, summary and content fingerprint. The writer compares against the most recent revision under a SQLite write lock. An unchanged response adds a timestamp to the observation log. A different response appends a version. The archive verifies the raw digest on download. See [Collecting sources](COLLECTION.md) for what each provider supplies and how to interpret gaps.

## Identity and relationships

The [relational schema](../lens/schema.sql) keeps the research question, study, version and review task distinct. Each arrow below points from a parent to its potentially many children.

```text
studies ──► comparisons ◄── claims
                │
                ├──► cases ──► case_evidence
                │                   ▲
                └──► links ─────────┘
                       ▲  └──► results
                       │
                   documents ──► later versions
```

- A comparison binds a study to one question and endpoint role. Multiple comparisons may share a registry or claim. The two RECOVERY reports describe one comparison. ORCHID supplies another comparison for the same mortality question.
- A link assigns a document version a role in a comparison. Results and case evidence must refer to a valid pair. A correction notice and a corrected report have separate IDs. A notice points to its affected report via `notice_for_id`. The loader checks chronology and the shared comparison, and the rule checks the target ID. A DOI may persist across revisions. `supersedes_id` points backwards, and the loader rejects cycles and reversed publication dates.
- A result records a source locator, cutoff, denominators, event counts and the reported effect where available. Reported percentages survive arithmetic discrepancies. Missing values remain null. Primary checks currently assume at most one result per version for the comparison.
- A case selects one comparison and primary rule. Its ordered evidence entries carry source locators and curator paraphrases. Use `case.id` for selections, links and future annotations. Keep IDs stable across edits and avoid deriving them from labels, positions or study IDs.

## Contract for the interface

[The builder](../lens/build.py) nests study, claim, comparison, sources, results and evidence in each case. This intentional duplication keeps the workspace independent of SQL joins. Both the page and API import [one validated report](../app/report.ts). The page avoids an HTTP request to itself.

Keep calculation and classification in [the rules](../lens/rules.py). The workspace owns presentation, filtering and navigation. Show reported estimates alongside their measure and interval type. Preserve the difference between case state, a single arithmetic check and a document's publication status. A check with missing inputs stays unassessed. The benchmark's expected label is withheld from the evaluator and omitted from the public case. A mismatch fails generation.

The report records the contract identifier `covid-lens/review-v1`, ruleset version and SHA-256 of the reserialized input with sorted object keys and preserved array order. This digest identifies the curated bundle. It cannot authenticate linked articles. Change the ruleset version for behavior changes. For breaking response changes, introduce a new schema identifier and API version together. Verify changes with `npm test`, the production build and the browser tests.

## Phase 2 execution

The [audit route](../app/api/v1/audits/route.ts) uses the [same local bridge](../app/server.ts) and its own [typed contract](../app/audit.ts). The UI requests a specific source and revision. It cannot supply counts, formulas, file paths or scripts. Python loads the version, verifies its original files, reconstructs the table grid and checks equality with the saved extraction.

```text
lens/audit.py ──┬─ candidates.py → decimal percentage replay → pubbug.py → pinned Node calculator
               ├─ bounds.py → p-value and confidence interval constraints
               └─ numerical_runs → summary index, detailed view and JSON download
```

Each row in `numerical_runs` references the corresponding version using its composite key. Its ID is the SHA-256 of the canonical result including the timestamp. A database index supports selection by source, version and time. Summaries load without reading article bodies. A saved report includes the actual numeric proofs and checker returns. Changing the numerical rules requires a new version. A replay always appends a run. The older benchmark schema and rules remain independent.

| Request to `/api/v1/audits` | Response |
| --- | --- |
| `GET` | Summary for each current source version with its latest run, if present |
| `POST {"action":"run","id":"33031652","revision":1}` | Run against exactly this local version and return its saved report and history |
| `GET ?id=33031652&revision=1` | Latest run for that version plus history across versions |
| `GET ?id=33031652&revision=1&uid=DIGEST&download=1` | A pinned JSON export. Omit download for the interactive view |

See [numerical audits](NUMERICAL_AUDITS.md) and [PubBug execution](PUBBUG.md) for reproduction and coverage limits.

## Phase 3 protocol review

The [protocol route](../app/api/v1/protocols/route.ts) validates local commands with the [protocol contract](../app/protocol.ts). [Python](../lens/protocol.py) resolves candidate links and checks the selected article and registry fields. The registry revision pins the list of available attachments. The selected edition supplies the registration fields and can be an imported record. A baseline, when supplied, must have an earlier posting date. The [protocol guide](PROTOCOL_REVIEW.md) describes the evidence requirements.

| Request to `/api/v1/protocols` | Response |
| --- | --- |
| `GET` | Candidate publication and registration pairs, saved review identifiers and missing registrations |
| `GET ?pmid=33165621&nct=NCT04332991` | Latest review, available revisions, attachments and reviewer decisions. Supply `uid` for a specific report and add `download=1` for JSON export |
| `GET ?kind=pages&nct=NCT04332991&registry=1&filename=Prot_000.pdf` | Extracted pages and file hash. Choose `kind=pdf` to download the original |
| `GET ?kind=file&nct=NCT04332991&digest=SHA256` | Imported registry JSON. Locally collected registrations use the corpus route |
| `POST` with `action` set to `history`, `collect`, `save` or `decide` | Import dated JSON, acquire a listed PDF, save a comparison or append a review decision |

The local archive stores PDFs in `objects` and extracted pages in `study_plans`. Reports in `protocol_reviews` use the SHA-256 of the canonical report JSON. This includes rule versions, evidence locators, source hashes and the first capture time for each revision. Checking an unchanged source again preserves the report ID. Each entry in `protocol_decisions` refers to a report ID and a one-based check number. Decisions append separately so an export can include later decisions without changing the report ID. Reviewer identity is self-reported on this single-user instance.

## Phase 4 evidence synthesis

The [synthesis route](../app/api/v1/synthesis/route.ts) validates local commands and responses with the [typed contract](../app/synthesis.ts). [Selection and history](../lens/synthesis.py) use the curated plan and [reviewer extractions](../lens/questions.py). The [calculator](../lens/effects.py) accepts independent binary comparisons and returns effects, exclusions, weights and heterogeneity. The browser renders these results without recomputing estimates. See the [synthesis guide](SYNTHESIS.md) for formulas.

| Request to `/api/v1/synthesis` | Behavior |
| --- | --- |
| `GET` | List questions and preview the current default for `claim`, initially `hcq-mortality`. Add `uid` for a stored report and `download=1` for canonical JSON with its separate ratings. |
| `GET ?sources=1` | Return candidate publication and registration pairs, including revisions, hashes and coverage. |
| `POST` with `action` set to `create` | Verify a `question`, pin the chosen source editions and save the extraction and first analysis together. |
| `POST` with `action` set to `run` | Require the selected `claim`, current `basis` digest and complete `settings`. Save an immutable analysis and return the updated view. |
| `POST` with `action` set to `rate` | Validate a five-domain `rating` against a saved, current `claim` and `uid` with eligible evidence. |

The archive protects `synthesis_questions`, `syntheses` and `synthesis_ratings` against updates and deletes. Each analysis digest covers the exact report including selected source revisions, settings, excluded studies and scenarios. Later ratings reference that digest. Verify it from the download with SHA-256 over `archive.encode(payload["report"]).encode("utf-8")` in Python. Use the download endpoint for this check because the interactive JSON view passes through JavaScript number serialization.

## Phase 5 historical analysis

The [timeline route](../app/api/v1/timeline/route.ts) validates local requests against the [contract](../app/timeline.ts). The [chronology module](../lens/chronology.py) reconstructs the editions available at the cutoff without applying present-day benchmark status to earlier dates. The [archive operations](../lens/timeline.py) separate immutable statement records, verified library dates, dated snapshots and subsequent appraisals. See the [timeline guide](TIMELINE.md) for examples and the selection rules.

| Request to `/api/v1/timeline` | Behavior |
| --- | --- |
| `GET` | Supply `claim` and optionally `as_of` as YYYY-MM-DD or a saved `uid`. Defaults to the latest dated event. The historical projection lives under `report`. Later events, editor choices, sources awaiting verification and review history remain outside it. |
| `GET ?claim=…&uid=…&download=1` | Export a saved report and its separate retrospective appraisals, preserving canonical JSON. |
| `POST` with `action` set to `add` or `date` | Append a dated institutional statement or a release attestation for a pinned, reviewer-entered comparison. |
| `POST` with `action` set to `save` or `appraise` | Require the question, cutoff and current SHA-256 `basis`. Check the digest in the write transaction. An appraisal also requires a visible statement and a valid judgment using only eligible records. |

The archive protects `timeline_statements`, `timeline_dates`, `timeline_snapshots` and `timeline_appraisals` from updates and deletes. One snapshot digest identifies the same evidence and rules at the same cutoff. Downloads remain available independently of later catalog revisions. A stored citation links to an external source whose contents may subsequently change.

## Growth path

Future work includes reviewed findings and provenance across study families.

1. **Acquisition and provenance.** Connect individual benchmark locators to verified captures, distinguish first public availability from the local capture time and data cutoff, and acquire historical registry versions where available. Extend the curated participant families and reviewer checks to explicit cohort and shared-control relationships across questions.
2. **Execution and review.** The separate curated benchmark’s empty `source_snapshots`, `audit_runs`, `findings` and `reviewer_decisions` tables reserve an append-only history. SQLite triggers in the loader protect these records from updates and deletes. A persistent implementation will need database permissions, migrations and tested equivalent constraints. Human decisions should cite evidence and supersede earlier decisions without overwriting them.
3. **Larger collections.** Move persistent storage to PostgreSQL and serve projections through FastAPI. Replace the snapshot reader behind the typed contract. Keep the v1 export available for reproducibility. Add a lightweight paged case list, case detail by stable ID and lazy document access. Use indexed filters, deterministic ordering with an ID tie-breaker, and cursors bound to one review revision so updates cannot shift results mid-review. Index the active query patterns and measure them before adding another database.

See the [scientific charter](SCIENTIFIC_CHARTER.md), [rule definitions](AUDIT_RULES.md) and [benchmark plan](BENCHMARKS.md) for interpretation and release criteria.
