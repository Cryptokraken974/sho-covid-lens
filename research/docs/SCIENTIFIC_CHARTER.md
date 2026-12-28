# Scientific charter

COVID Lens investigates what a specific source says, whether a result can be reproduced and how much that result supports a claim. A defensible review can end with an open question. The platform provides evidence for research and critical appraisal. Individual treatment decisions lie outside its scope.

Phase 0 uses selected, manually curated examples. This charter also sets the standards for later ingestion, automated checks, reviews and publication. The examples cannot establish a treatment effect, the prevalence of errors in the literature or the accuracy of an automated reviewer.

## Commit to the question before evaluating results

1. Define the population and setting, intervention or exposure, comparator, outcome, time origin, follow-up, study designs and date of interest. State whether the question concerns assignment, actual treatment or another effect.
2. Record eligibility, search sources and dates, exclusions, planned analyses and the smallest effect that would matter for this question. Document who chose that threshold and why. Preserve later changes with dates and reasons. Label exploratory analyses.
3. Use the same criteria for findings of benefit, harm and little or no difference. Seek disconfirming evidence for both the claim and any challenge to it. Disclose funding and competing interests of authors and reviewers. Funding alone cannot resolve a scientific question.
4. Report the search and selection process, including unavailable and unpublished results. Use [PRISMA 2020](https://www.prisma-statement.org/prisma-2020) when reporting a systematic review. Identify convenience samples plainly.

## Separate four judgments

| Question | Appropriate evidence | Limit |
| --- | --- | --- |
| What was reported? | Source version, exact location, wording, units and population | An abstract can omit a relevant qualification. |
| What can we reproduce? | Inputs, assumptions, method, rounding and replayable calculation | Matching percentages cannot authenticate underlying observations. |
| What might bias this result? | Design, implementation, missingness, measurement and selection of reported analyses | Assess each relevant result. A single paper score obscures these distinctions. |
| What does the body of evidence support? | Independent comparisons, effect sizes, uncertainty, applicability and sensitivity analyses | Precision, risk of bias and relevance affect interpretation in different ways. |

Use [RoB 2](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-08) for formal assessments of randomized trial results and an appropriate design-specific method for other studies. Use [GRADE](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-14) for certainty across the evidence for each outcome. Name the method and version, record domain judgments and give reasons. Reserve these labels for completed assessments.

## Preserve the evidence trail

- Connect each reported value to its source and locator. Distinguish source values, software calculations and reviewer interpretations. Show which sections and supplements were checked, unavailable or unreadable. A missing source leaves its dependent check unassessed.
- [Link reports about the same study](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-05). Identify overlapping participants, shared controls and follow-up reports. Resolve uncertain overlap or show its impact before combining results.
- Preserve publication date, data cutoff, date first publicly available and retrieval date separately. In a historical review use only versions verifiably public by the chosen date. Display later corrections separately. An unknown release date leaves historical eligibility uncertain.
- Keep original and amended records. For a current review, use the applicable corrected result and trace its effect on dependent summaries. Exclude retracted results from current primary syntheses, retain the notice and history, and review expressions of concern individually. A correction or retraction alone establishes neither intent nor the opposite clinical conclusion.

## Communicate uncertainty

Show absolute effects with their baseline risk and follow-up when supported, alongside relative effects and intervals. Identify confidence and credible intervals by type and level. Compare compatible effects directly. Crossing a significance threshold in only one study cannot establish disagreement. A wide interval can leave meaningful benefit and harm unresolved.

Different questions require different checks. Distinguish infection fatality from case fatality and excess mortality. Separate variant comparisons by period, immunity, testing and outcome. For vaccine safety, distinguish reports following vaccination from comparative risk estimates. [VAERS reports alone](https://vaers.hhs.gov/faq.html) cannot establish incidence or causality. Record background rates, population denominators, risk windows and ascertainment when estimating risk.

## Human review and corrections

1. Software may suggest a discrepancy, link or explanation. Record the version of each tool or model used, its inputs where permitted and its output. Agreement between models provides no independent evidence about a study.
2. Before releasing a consequential finding, a reviewer checks the cited material, reconstructs the calculation where feasible and records the strongest alternative explanation. A second qualified reviewer independently examines results that could change a clinical interpretation or imply a serious integrity concern. Reviewers with material conflicts recuse themselves.
3. Record the decision, reasons, reviewer, date and remaining disagreement. Seek adjudication if needed. Keep unresolved points visible. Describe observed discrepancies in neutral terms. Attribute formal misconduct determinations to a verifiable responsible authority. Never infer intent from a flag.
4. Provide a way to challenge a published finding with evidence. Link any revision to its predecessor and explain what changed, when, why and which conclusions were affected. Reopen dependent reviews when a source changes.

Use public, permitted material for shared examples. Respect licensing and access restrictions. Keep identifiable patient records, restricted source files and secrets out of the repository, logs and external model requests. Review data-handling arrangements before adding new sources or services.

See the [audit rules](AUDIT_RULES.md) and [benchmark plan](BENCHMARKS.md) for practical tests of these principles.
