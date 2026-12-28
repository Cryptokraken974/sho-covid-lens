# Interface design

The reviewer’s first task is to see what changed, then decide whether the evidence supports an explanation. The reader should be able to repeat the check without opening a second tool.

## Working surfaces

| Surface | Primary action | Data boundary |
| --- | --- | --- |
| Review desk | Select a case, compare versions and inspect the reviewer note | Case ID, comparison, study and ordered results |
| Sources | Find the precise record and location behind a statement | Document version, coverage, date, evidence locator and source URL |
| Checks | Compare a reported value with a calculation and its inputs | Versioned rule, denominator, numerator and check state |
| Source library | Discover publications, import a match and filter saved records by coverage | Search candidates, latest local summaries and separate benchmark references |
| Document reader | Inspect text, tables, original files, related notices and version changes | PMID or NCT ID, local revision, locators, warnings and hashes |
| Audits | Inspect coverage and rerun checks on specific saved tables | Source ID, revision, run digest and one-based check index |
| Protocols | Compare reported methods and outcomes, inspect dated changes, read plans and record decisions | PMID, trial ID, article and registry revisions, edition hashes, review digest and check number |
| Synthesis | Inspect a forest plot, select trials, test assumptions and record certainty | Question, outcome, source revisions, settings, report digest and reviewer rationale |
| Timeline | Choose a public date, review an institutional statement and compare later changes | Question, release dates, selected editions, decision series, snapshot digest and retrospective appraisals |
| Methods | Understand assumptions and limits | Rule definitions, release version and input fingerprint |

Keep the review queue visible next to the selected case on large screens. On small screens the list and details alternate, with an explicit return action and the existing search preserved. A case URL identifies the case and, where relevant, a specific section. Filters and bookmarks are personal navigation aids and never change the exported evidence.

## Library navigation

The library keeps search candidates separate from saved sources. Importing one match opens access to a local copy. Return to the list to resume the same search or filter. A link such as `?view=library&source=33031652` opens the latest capture. Add `&v=1` to pin the first revision. A refresh keeps pinned versions in place. The reader shows the latest local retraction status when viewing an earlier version.

Coverage describes the material available to read. A full article can be retracted. Missing text can reflect access limitations. A DOI match connects a case to a current citation without establishing edition identity. Compare versions by inspecting the flagged fields and locations, then verify the source files. A relocated section may appear as two changes.

## Numerical results

The queue shows a source count separately from cell counts. Unavailable tables stay visible. A source opens with the highest priority finding first. Each selected result shows its reported value, applicable calculation, limits, original cells and links back to the highlighted table location. The reader preserves the same source revision when returning to the audit. On narrow screens the list and evidence stack, with a return control for keyboard and touch users.

## Comparing studies

The synthesis view keeps a selected study below the plot. A deep link preserves the question, selected study, active tab and saved analysis. **Studies** shows denominators, excluded versions and source paths. **Sensitivity** lists alternative estimates with the number of participants. **Certainty** keeps a history for the selected analysis. **New question** links each entered result to both its paper and trial record. A changed source makes the old report read-only.

## Reading rules

- Give the study name, status and comparison enough prominence to disambiguate a result. The same report can support several questions.
- Compare versions in chronological order. Label data cutoffs separately from publication dates. Show units, interval type, denominator and endpoint when relevant. Retain the source’s precision when available.
- Use bars with a common zero baseline for counts. Retain an equivalent table or adjacent text and preserve values in the export. Never suggest that a longer bar means better evidence.
- Keep publication status, case decision and individual check result separate. Include words with every status. Reserve red for excluded reports or errors, amber for open review and teal for selection and documented changes. None implies an overall judgment about a treatment.
- Put curated interpretation in its own labeled area. A future model suggestion needs its own attribution, version and review state. Never silently replace a curator’s note.
- Support keyboard focus, touch, light and dark surfaces. Required explanations cannot depend on hover. Keep charts and source text legible at narrow widths.

## Extending the workspace

Use stable IDs for links, selections and annotations. Add new projections at the API boundary and derive view types from schemas. Keep scientific rules in the Python layer. Presentation can format totals and relative widths. A change to a scientific rule must reach every surface through the same snapshot.

When the library grows, split the list from the case detail, page through lightweight summaries and preserve list position on return. Fetch full text and large supplements on demand. Carry the revision ID across requests and prevent stale responses from replacing the active case. Show unavailable, pending, partial and failed states independently from a successful check.

For a new screen, test keyboard-only selection, narrow phones, desktop, missing evidence, mixed interval types and direct links. Verify the case ID and evidence locator after filtering, browser navigation and export. Add a regression test for any case where a reviewer could mistake missing data for a passing check.
