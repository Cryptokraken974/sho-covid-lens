# Benchmark plan

The [starter data](../data/benchmarks.json) test whether the same curated inputs produce the intended audit decisions. Six cases exercise distinct failure modes. They were selected because the answers are known. Passing them demonstrates regression coverage only. No blind evaluation or comprehensive review has been performed.

## What the six cases should demonstrate

| Case | Expected decision | Source check |
| --- | --- | --- |
| `activ-6` | `CORRECTION` → `corrected` | The [original abstract](https://pubmed.ncbi.nlm.nih.gov/36807465/) reports 1,206 participants in the analysis. The [notice](https://pmc.ncbi.nlm.nih.gov/articles/PMC11099833/) confirms 226 mistaken exclusions. The [corrected report](https://pmc.ncbi.nlm.nih.gov/articles/PMC9941969/) reports 1,432. The recovery hazard ratio stays at 1.02. Count one comparison. |
| `recovery` | `FOLLOW_UP` → `review` | Deaths change from 418 and 788 in the [preprint](https://www.medrxiv.org/content/10.1101/2020.07.15.20151852v1.full) to 421 and 790 in the [journal article](https://pmc.ncbi.nlm.nih.gov/articles/PMC7556338/). Cutoffs differ. The exact reasons for individual changes cannot be inferred. |
| `orchid` | `DENOMINATOR` → `review` | [ORCHID](https://jamanetwork.com/journals/jama/fullarticle/2772922) assigned 242 participants to hydroxychloroquine (HCQ) and 237 to placebo. Day-28 mortality uses 241 and 236 with confirmed vital status. The paper explains the difference. Preserve the secondary outcome designation. |
| `boulware` | `ELIGIBILITY` → `outside_scope` | This [prevention trial](https://pubmed.ncbi.nlm.nih.gov/32492293/) concerns illness after exposure. Keep it available for prevention questions. |
| `gautret` | `RETRACTION` → `excluded` | Keep the [retraction notice](https://pubmed.ncbi.nlm.nih.gov/39730229/) for a paper that reported a favorable viral outcome. |
| `mehra` | `RETRACTION` → `excluded` | Apply the same rule to the [retracted registry analysis](https://pubmed.ncbi.nlm.nih.gov/32511943/) that reported increased mortality. |

For `hcq-mortality`, the starter set contains two relevant comparisons, RECOVERY and ORCHID. A common question alone does not make their reported effect measures interchangeable. The two retracted papers probe consistency across directions of effect. Their outcomes differ.

## Regression checks

- Compare the computed decision against `expected` for every case. The expected label, titles and explanations are test references or display text. A decision must be derived from structured evidence.
- Check percentages separately from the six case decisions. For ORCHID, 25 of 241 rounds to 10.4% and 25 of 236 to 10.6%. A test copy with 10.5% for the first arm should trigger review. Keep artificial changes out of the published records.
- Test missing evidence, broken links and altered inputs. Invalid input should fail validation. Unavailable information must never count as a successful reproduction. Review changes to fixtures alongside source locators, the rule version and reasons for any label revision.

## Later validation on unseen reports

1. Freeze a protocol and sample roughly 30–50 HCQ and ivermectin publications for an initial evaluation. Include ordinary reports, benign discrepancies and documented problems. Keep all versions and dependent reports of a study together when separating development and evaluation sets. Report sampling strata separately.
2. Define eligible checks and evidence requirements in advance. Two reviewers independently label the same comparison, result, source versions and rule before seeing system output. Retain their reasons and resolve disagreements with a third reviewer. Count unresolved cases separately.
3. Give the system only information available for the task. Finding an existing correction and detecting a problem before a correction are different tasks. For the latter, withhold later notices, replacement text, labels and related metadata. Record any possible model exposure to published answers.
4. Match alerts to adjudicated issues one-to-one by rule, result and source versions. Review unmatched alerts before scoring. Report raw counts and uncertainty by rule and direction of effect. Preserve the corpus snapshot, system version and adjudication log.

| Measure | Numerator | Denominator |
| --- | --- | --- |
| Precision | Alerts matched to confirmed issues | All adjudicated alerts |
| Recall | Confirmed issues detected | All confirmed issues with sufficient evidence, including those missed through abstention |
| False alerts per report | Adjudicated false alerts | All reports screened, including those with no alerts |
| Evidence coverage | Checks with sufficient source evidence | All eligible checks |
| Execution coverage | Checks completed on sufficient evidence | All checks with sufficient evidence |

Show zero-denominator measures as unavailable. Publish missed cases and examples of false alerts. Do not extrapolate performance from an enriched sample to all COVID-19 papers.
