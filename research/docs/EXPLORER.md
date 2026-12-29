# Comparing all-cause mortality

[Open the explorer](https://djsho.eu/covid19/mortality/) · [Injection day alone](https://djsho.eu/covid19/mortality/#source=daily&window=0) · [Trial filters](https://djsho.eu/covid19/mortality/#source=trials) · [COVID-19 and seasonal flu](FLU.md)

The outcome is death from any cause. The default counts time from the date of each injection, including that date, and resets at the next dose. Unvaccinated time ends before the first dose. Someone may contribute to both groups at different times. Illness can delay a vaccination appointment and people have to survive to receive a later dose. An unusually low or high rate close to a dose cannot establish a causal effect. Even the daily records have no within-day ordering.

## Choose a population

| Source | Time resolution | Available comparisons | Important gaps |
| --- | --- | --- | --- |
| [Czech dated records](https://github.com/PalackyUniversity/uzis-data-analysis/tree/main/data) | Day, 27 Dec 2020 through 31 Dec 2022 | Vaccinated and still unvaccinated within birth year, sex and calendar day | Missing clinical history and infection status. Demographic counts supplement this extract. |
| [Czech population overview](https://www.nzip.cz/data/2135-covid-19-prehled-populace) | ISO week, 2021–23 | Prior positive, DCCI score 0–5+, sex, age, calendar period, vaccine and dose | A dose week may contain pre-dose days. No exact day-zero estimate. No continuously observed population can be isolated. |
| [Pfizer and Moderna trials](EXPLORER_TRIALS.md) | Day, blinded follow-up in 2020–21 | Vaccine versus placebo assignment by age, sex, trial risk screen, baseline test, product, dose, period and time since injection | Negative baseline tests can miss remote infections. Trial definitions differ. Some participants received outside vaccination. Few deaths and no equivalent AstraZeneca participant grid. |

The browser selects a published aggregate for each combination. The sources have separate populations, and there is no record linkage across them. Displayed ages in the Czech data refer to 2021. Period means time under observation, so an injection can precede the selected period. H1 runs through June and H2 starts in July. The daily 2021 H1 group includes 27–31 December 2020. A weekly interval belongs to its Monday's half-year.

### Daily records

The [earlier report](DAYZERO.md) describes the 10,225,461-record cohort. This explorer uses the [broader formulation codes](../scripts/ade_inputs.py) from the [timing audit](ADE.md) for Pfizer, Moderna and AstraZeneca, including paediatric and updated formulations. Any product ends unvaccinated time. Other products contribute no vaccinated time to the current-dose comparison.

* **Any dose** (Latest in CSV) assigns each day to the most recent product and restarts elapsed time on every dose. Numbers 5 through 7 are combined for the Dose 5+ display. The matched day-zero row counts 61 deaths and 18,157,417 person-days. One additional exposed person-day has no match. The full days 0–13 window includes all 61.
* **From first dose** (First) keeps the first product and time origin across later doses. There were 19 deaths on the first injection date. This is a different question from the one covering every dose.
* **Dose 1**, for example, ends before dose 2. Selecting day zero means only the dose date. The days 0–6 and 0–13 windows include it. Selected windows and marginal groups overlap, and unvaccinated comparators recur across rows. Do not add rows together.

### Weekly records

Only the first reported positive episode is eligible. We require a known test type, a consistent initial dose sequence, survival by both death fields and no vaccination before entry. Entry is the later of four weeks after positivity and the first Monday of the calendar year after the ISO year of positivity. This wait is before vaccination. There is no delay after injection. The LPZ death-certificate week ends observation. The entire injection week is assigned to exposed time. A later dose in the same week takes precedence for numbered doses.

The [DCCI analysis](DCCI.md) describes the diagnosis score, source checks and unresolved 16,726-row discrepancy. A score of zero can reflect incomplete care records. Eligibility here spans ages 7–101 and first vaccinations with one of the three original product codes. First continues across later products. Numbered doses use the product at that dose with the [weekly product mapping](../scripts/older.py), stopping before the next dose. This explorer shows weekly doses 1–5 separately. The earlier DCCI analysis groups doses 5 and later. The same calendar week, sex, five-year birth band, DCCI and 13-week first-positive block must be shared.

No Czech source here proves continuous residence, insurance or observation. The [follow-up audit](https://djsho.eu/covid19/reports/dcci-follow-up/) explains why mortality restricted to confirmed follow-up remains unknown. No medical-contact proxy was applied.

## Rates and uncertainty

In each shared stratum let A and B be vaccinated and unvaccinated deaths and V and U the respective person-times. The raw counts and times are sums over shared strata. Unmatched vaccinated deaths and time are disclosed separately. Registry comparisons require at least 100 vaccinated person-time units before matching. The trial grid requires 100 contributors on each side. Missing, unmatched and zero-event cells have different meanings.

For matched rates, calculate R = Σ AU/(V+U), S = Σ BV/(V+U) and W = Σ VU/(V+U). The two rates are R/W and S/W. The Mantel–Haenszel rate ratio is R/S. For crude rates use ΣA/ΣV and ΣB/ΣU in the same shared strata. Multiply daily rates by 365,250 or weekly rates by 365,250/7 for deaths per 1,000 person-years. The unit standardises different amounts of observation. It does not predict the chance of dying over a year.

Intervals are nominal 95% limits. For register rows with 10 or more events per group, multiply or divide the ratio by exp(1.96 × SE). The matched log variance is Σ[(A+B) VU/(V+U)²] / (RS). The crude Poisson approximation uses 1/ΣA + 1/ΣB. For trials use the exact conditional interval described in [the day-zero methods](DAYZERO.md). Zero comparator deaths leave the ratio undefined. The intervals cannot account for selection, incomplete follow-up, all correlations or the many comparisons explored.

## Reproduce

From the research directory run the offline tests against the published aggregate tables.

```sh
python3 -m unittest discover -s tests -p 'test_explorer*.py'
```

To rebuild, set CVL_INPUTS to a protected directory outside the repository containing the independently obtained archives listed in [the source inventory](../data/dayzero/manifest.json). The script checks permissions and the hashes in [dayzero_czech.py](../scripts/dayzero_czech.py). The [trial instructions](EXPLORER_TRIALS.md) cover the other input files.

```sh
umask 077
uv run --python 3.12 --with duckdb==2.0.1 --with numpy==2.5.5 python scripts/explorer_registers.py daily
uv run --python 3.12 --with duckdb==2.0.1 --with numpy==2.5.5 python scripts/explorer_registers.py weekly
```

The tests compare overlapping cells with independent timing calculations and earlier DCCI and trial tables. The website generator reads only the named aggregate grids and encodes labels by index. The address fragment stores filters for sharing. A CSV contains the selected comparison first and the full breakdown next, including the selected row when it belongs to that breakdown.
