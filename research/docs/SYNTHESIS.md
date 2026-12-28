# Evidence synthesis

Phase 4 compares results for one question at a time. The [analysis plan](../data/synthesis.json) selects results from the [curated benchmarks](../data/benchmarks.json). This small, deliberately selected collection supports exploratory calculations. The search is incomplete and cannot support treatment recommendations.

## Check what enters the plot

Start with the population, intervention, comparator, outcome and follow-up window. Select a study and check the cited table, denominator and endpoint role. **As reported** estimates retain the authors’ measures and interval types. The software never pools these estimates.

| Question | Evidence and limits |
| --- | --- |
| `hcq-mortality` | [RECOVERY](https://www.nejm.org/doi/full/10.1056/NEJMoa2022926) reports a mortality rate ratio from a log-rank analysis. [ORCHID](https://jamanetwork.com/journals/jama/fullarticle/2772922) reports an adjusted odds ratio. Both supply 28-day death counts. Pooling crude risks assumes that usual care and placebo are suitable controls for the same question. Mortality was primary in RECOVERY and secondary in ORCHID. |
| `hcq-prevention` | [Boulware et al.](https://pubmed.ncbi.nlm.nih.gov/32492293/) counted confirmed or compatible illness after exposure. The published difference uses percentage points. Multiply by 10 to express a percentage-point difference per 1,000 people. |
| `ivermectin-recovery` | [Corrected ACTIV-6](https://pmc.ncbi.nlm.nih.gov/articles/PMC9941969/) reports a hazard ratio with a 95% credible interval. Higher ratios indicate faster recovery. The [correction](https://doi.org/10.1001/jama.2024.8712) and original analysis belong to the same comparison. A hazard ratio alone cannot supply binary counts. |
| `hcq-clearance` and `registry-mortality` | The [Gautret](https://pubmed.ncbi.nlm.nih.gov/39730229/) and [Mehra](https://pubmed.ncbi.nlm.nih.gov/32511943/) retraction notices remain accessible. Neither report contributes an estimate. |

The [selection rules](../lens/synthesis.py) require a single current or corrected report, its selected result and a curated participant family. A family groups comparisons that could share participants or controls. Before optional exclusions, the engine blocks otherwise eligible rows that share a family, study, registration, report ID or DOI within the question. Distinct identifiers alone cannot prove independence. Check recruitment and shared controls as described in [Cochrane Handbook chapter 5](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-05).

Library records matched by DOI supply version and status checks. Multiple matches, a retraction or an update awaiting a corrected selection can block inclusion. The benchmark supplies the numbers even without a local match. Importing papers does not automatically add them to the analysis.

## Build a question from the library

1. Save trial reports and the linked ClinicalTrials.gov registrations in **Source library**. Inspect link evidence in **Protocols**. Candidate papers need an indexed abstract or full text and a current registration link. An abstract may lack the outcome definition or counts you need.
2. Choose **Synthesis → New question**. Specify one intervention, population, binary outcome, follow-up and which direction is favorable. Select 2–12 independent randomized comparisons. Check the publication, registration and recruitment history before accepting a link, especially when multiple trials appear in the same paper.
3. For each comparison, enter its study name, comparator, outcome role, event counts, analyzed denominators and a precise locator such as a table, row and column. The form requires an event and a non-event in each arm. It uses aggregate counts only. Avoid crossover, clustered, repeated-measures or shared-control data that violate the independent-arm calculation.
4. Explain the decision to combine these studies and confirm the extraction. The server verifies source hashes and rejects repeated papers, registrations, study names and ambiguous DOI matches. A person still needs to confirm the counts, design, comparability and independence. Enter only information appropriate for everyone using this instance.
5. Select **Create question** to save the extraction and its first analysis. These questions offer crude risks only. Missing-outcome scenarios require randomized totals, which this form does not collect. If an article or registry version changes, open the archived analysis to inspect the original. Current calculations exclude the affected comparison. Create a fresh question after reviewing the new evidence.

## Reproduce the calculations

Run from the research directory with Python 3.11 or later. These commands work offline. To try them in a separate empty archive, first set `export LENS_DATA_DIR="$(mktemp -d)"` in a fresh shell. That archive has no local DOI matches.

```sh
python3 -m lens.synthesis view hcq-mortality
python3 -m lens.synthesis run hcq-mortality --metric rr --model common
python3 -m lens.synthesis run hcq-mortality --metric rd --model random
python3 -m lens.synthesis run hcq-mortality --primary
python3 -m lens.synthesis run hcq-mortality --omit recovery
python3 -m lens.synthesis run ivermectin-recovery --metric reported
python3 -m lens.synthesis batch
```

`view` previews the current default. `run` saves a report. `batch` saves each default and prints the question ID, included count and report digest. Reopen a saved report with `python3 -m lens.synthesis view hcq-mortality --uid DIGEST`, substituting its full SHA-256. Identical reports share a digest. The digest covers the canonical report JSON, including inputs, settings, exclusions and sensitivity results. Later reviewer entries accompany exports separately. A changed evidence basis marks prior reports stale.

## Read the estimates

Each square marks one estimate. Its area reflects weight when weights are shown. The line spans the 95% interval. A diamond shows the pooled estimate and its interval. Ratios use a logarithmic axis. Check the direction labels because recovery and death have opposite meanings. An interval crossing the null cannot establish equivalence.

For treatment events `a` among `n` participants and control events `b` among `m`, let `p = a/n` and `r = b/m`. The [calculator](../lens/effects.py) uses independent binomial arms and observed denominators. It skips invalid counts and arms with zero or all events, with a reason. It applies no continuity correction.

| Measure | Analysis value θ | Estimated variance v | Null on the plot |
| --- | --- | --- | --- |
| Crude risk ratio (`rr`) | `ln(p/r)` | `1/a − 1/n + 1/b − 1/m` | 1 |
| Risk difference per 1,000 (`rd`) | `1000 × (p − r)` | `1000² × [p(1 − p)/n + r(1 − r)/m]` | 0 |

Each 95% confidence interval uses `θ ± 1.96 × √v` with the full normal quantile in code. For ratios, exponentiate the center and limits. Standard errors remain on the analysis scale. The crude estimates omit adjustment and event timing, so they can differ from the published results. See [Cochrane Handbook chapter 6](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-06).

With at least two usable comparisons, the common-effect model uses weights `w = 1/v`. The weighted mean is `μ = Σ(wθ)/Σw` with variance `1/Σw`. The plot shows each weight as a percentage of the total.

- Both models calculate `Q = Σw(θ − μ)²` using common-effect weights, with `df = studies − 1`.
- If `Q ≤ df`, both I² and τ² are zero. Otherwise `I² = 100 × (Q − df)/Q` percent and DerSimonian–Laird `τ² = (Q − df)/(Σw − Σ(w²)/Σw)` in squared analysis units.
- Random effects use `1/(v + τ²)` for the mean and its variance. Both models use normal intervals. With few studies these can be too narrow, and zero estimated heterogeneity gives weak reassurance. Avoid this approach for rare events. See [Cochrane Handbook chapter 10](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-10).

## Challenge the result

For multiple binary comparisons, inspect each leave-one-out result and the alternative model. Restricting to primary endpoints removes ORCHID from the mortality example. A single remaining estimate has no pooled diamond.

Where randomized totals exceed observed denominators, the two missing-outcome scenarios restore the randomized totals. Each assigns every missing participant in one arm an event and every missing participant in the other arm no event, then reverses those assumptions. ORCHID observed 25/241 and 25/236. The scenarios use 25/242 versus 26/237 and 26/242 versus 25/237. These extreme assignments bound the possible arm counts given those totals. They cannot establish actual outcomes or guarantee bounds on a reweighted pooled estimate.

## Record certainty

Use **Add assessment** on a saved, current analysis with included evidence. Judge risk of bias, inconsistency, indirectness, imprecision and publication bias. Choose no serious concern, serious, very serious or unclear in each domain and give a reason. Supply a reviewer name, an overall judgment of high, moderate, low or very low certainty, and its rationale. The reviewer determines the level. The tool does no automatic scoring. A formal GRADE assessment requires a wider review process. See [Cochrane Handbook chapter 14](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-14).

Ratings append to the local archive for that exact report. Earlier judgments remain visible. Names are self-reported, and everyone using the same instance can read the notes. Keep private information out of entries and follow the [scientific charter](SCIENTIFIC_CHARTER.md) before sharing findings.
