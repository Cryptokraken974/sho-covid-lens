# Hong Kong Omicron and seasonal influenza in England

The [aggregate file](../data/respiratory/observations.json) contains 47 published model estimates converted to outcomes per 100,000 infections. Each period retains its own population, definition and interval type. The source tables do not give paired event and infection counts for these cells. Both count fields are blank. A cross-country ratio from these two studies would be misleading because they cover different outcomes.

## Hong Kong in 2022

[Deng et al., Journal of Infection (2023)](https://doi.org/10.1016/j.jinf.2023.02.033) divided reported hospital admissions and deaths associated with Omicron by estimated total infections. Their age-specific transmission model allowed case detection to change with testing and isolation policies. The [supplementary DOCX, Table S5](https://pmc-oa-opendata.s3.amazonaws.com/PMC9970655.1/mmc1.docx) gives ten age bands plus all ages. Each mean and 95% confidence limit is a percentage, multiplied here by 1,000. Table S4 uses detected cases and is excluded.

| Period | Hospital admissions per 100,000 infections (95% CI) | Deaths per 100,000 infections (95% CI) |
| --- | ---: | ---: |
| 1 Jan – 30 May 2022 | 1,506.3 (1,185.7–1,980.5) | 274.8 (216.4–361.4) |
| 1 Jun – 22 Oct 2022 | 981.1 (786.3–1,378.8) | 33.9 (27.2–47.7) |

We kept the authors’ period boundaries, which leave 31 May outside both labels. The article describes the youngest group as ages 0–3. Table S5 specifies under 3 and then 3–11, so we use the table’s non-overlapping labels. The second period’s fatality estimate for ages 12–19 and both limits are printed as 0.0000%. Zero at this precision cannot establish absence of risk. Policy changes, vaccination, prior infections and admission practices complicate a comparison over time. Table S5 supplies no ICU breakdown.

## Seasonal influenza in England

[Corbella et al., BMC Public Health (2018), Table 3](https://pmc.ncbi.nlm.nih.gov/articles/PMC6020250/#Tab3) fitted an epidemic model to weekly admissions of people with laboratory-confirmed influenza A or B to intensive care or high-dependency units. The endpoint combines ICU and HDU. It covers a broader range of care than ICU alone. It cannot provide an estimate of all hospital admissions.

The retrospective analysis used uninformative priors. Table 3 scales the conditional probability of ICU/HDU admission given infection by 10,000. Multiplying the reported median and limits by 10 gives rates per 100,000 infections.

| Season | Published scaled median | ICU/HDU admissions per 100,000 infections (95% credible interval) |
| --- | ---: | ---: |
| 2012/13 | 0.841 | 8.41 (4.58–16.14) |
| 2013/14 | 0.713 | 7.13 (4.19–13.38) |
| 2014/15 | 1.749 | 17.49 (8.48–37.45) |

The estimates are all-age posterior medians. The same admissions used to fit the model help identify the number of infections. The denominator therefore relies on modelling assumptions and the intervals are wide. The authors make the underlying surveillance data available on request. We used the [published XML](https://pmc-oa-opendata.s3.amazonaws.com/PMC6020250.1/PMC6020250.1.xml) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) and changed the units and labels.

## Reproduction

From the research directory, run the standard-library extractor against the two pinned source tables.

```sh
python3 scripts/flu_observations.py --check
```

For offline use, save the Hong Kong document as `hk-sup.docx` and the England article as `uk2.xml` in a directory and supply it with `--folder`. The [publisher copy](https://ars.els-cdn.com/content/image/1-s2.0-S0163445323001184-mmc1.docx) and the National Library of Medicine copy of Table S5 have identical SHA-256 digests. The script checks source hashes, table structure, age labels, all-age estimates and intervals. Omitting `--check` regenerates the JSON. No model is refitted.
