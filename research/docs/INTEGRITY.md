# Trial integrity

Start at **Integrity**. Select a linked article and verify the arm, registration and publication version before interpreting any row. Use **Protocols** to pin another edition or import a dated registry record. Its **Integrity screen** link keeps the selected saved comparison. The article and registry can describe different populations within one trial.

## What to check

| Question | Evidence and interpretation |
| --- | --- |
| Could enrollment staff predict treatment? | Compare the allocation method with the registry. Look for an alternating rule, a visible list, unsealed envelopes or a recruiter who knew the next assignment. Sequence generation, concealment until enrollment and subsequent masking are separate questions. |
| Who was supposed to be blinded? | Compare the structured roles and explicit registry descriptions with the paper. Review participants, treating staff, investigators, outcome assessors and analysts independently. The label “double blind” cannot identify which roles were masked. |
| Was an assignment disclosed? | Check whether disclosure preceded the relevant outcome, who was informed and whether an emergency or monitoring exception applied. Request code-break records if timing or authorization is unclear. The dispensing pharmacist can have a different role from the assessor. |
| Could participants infer their assignment? | Inspect intervention appearance, packaging, timing of side effects, guesses and survey completion by arm. Believing one received active treatment is distinct from knowing the assignment. Check whether a self-reported endpoint might be affected. |
| Did the public record change? | Compare the first public posting with actual study start. A delayed posting can reflect registry processing. A later edition cannot establish what was prespecified. Check earlier records, dated amendments and the analysis plan. |
| Who and what were analyzed? | Verify endpoint wording and windows, eligibility changes, exclusions after randomization, missing outcomes and analysis denominators. Follow the table link for numerical replays where available. |

These questions draw on [CONSORT 2025, particularly items 17–20b](https://www.bmj.com/content/389/bmj-2024-081124) and [Cochrane Handbook chapter 8](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-08). The app implements a limited reporting screen. It does not complete a formal risk-of-bias assessment.

**Review** marks a rule that needs interpretation. **Unclear** indicates insufficient evidence. **Documented** means the paper addresses a question. **Aligned** indicates agreement on the specific description. **AI lead** identifies a possible difference suggested by the model. Counts describe checks and can overlap. They cannot establish fraud, participant-level conduct, clinical efficacy or intent.

## Local review

The rules work without a model. After collecting public sources and optional protocol PDFs, use the app or run the commands below from the research directory.

```sh
npm run integrity -- view 32492293 NCT04308668
npm run audit:integrity
```

For AI suggestions, start Ollama on the application host. If needed, install the model with `ollama pull gemma4:e4b`. Use **Run local AI** in the app, or run one of the following.

```sh
npm run integrity -- run 32492293 NCT04308668 --ai
npm run audit:integrity -- --ai
```

The batch saves one screen per current article and registration pair. Identical results reuse their existing ID. AI runs use only the host's loopback Ollama service on port 11434. They reject remote model metadata and redirects. A failed AI run leaves rule previews available. No reviewer notes go into the prompt.

English rules search selected sections and abstracts. Long sentences, OCR gaps, implicit references, complex negation, other languages and unstored supplements can hide evidence. Up to two candidate excerpts per rule are checked against the saved PDF page text. Verify the actual PDF and the plan date. For each of five roles, the local model receives a bounded selection of paper and plan passages and returns references and labels using [structured outputs](https://docs.ollama.com/capabilities/structured-outputs). The input limit is 18 passages per source type, with up to 5,300 characters of article text and 4,200 characters of plan text. The model never reads an entire trial archive. A verifier rejects invalid indices, filters unsupported classifications and downgrades unsupported timing. Even accepted suggestions can be wrong.

## Evidence history

- Opening a current pair previews the checks or restores a saved screen for that source comparison. Running from a pinned page keeps its evidence. Use **Check current sources** to start from the latest editions.
- A saved screen contains the protocol comparison, source fingerprints, rule results, excerpts and any available numerical audit summary. Later numerical audits do not rewrite it. Run the screen again to capture a newer summary.
- AI screens also save the candidate inputs, model digest, prompt hash, validated labels and count of discarded selections. Passage IDs start at 1. Zero means no supported selection. The AI cannot change rule states or reviewer decisions.
- **Record decision** appends a self-reported reviewer name, decision, reason and timestamp. Confirm only the specific observation. Request further evidence where appropriate. People using the same instance can read the decisions.
- **Export JSON** includes the saved report and decision history. Verify the screen ID with `sha256(lens.archive.encode(report).encode()).hexdigest()`. Decisions are stored separately from the report hash.

The HTTP contract is in [app/integrity.ts](../app/integrity.ts). The bridge accepts a linked PMID and NCT pair, pinned hashes and constrained review fields. The browser cannot supply model instructions, endpoints or arbitrary file paths. Unit tests use synthetic sources and mocked model calls. No accuracy or fraud-detection performance has been established on an independently labeled corpus.
