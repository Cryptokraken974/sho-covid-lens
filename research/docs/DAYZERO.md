# All-cause mortality from day zero

Edition of 28 December 2026. Open `?view=dayzero` in COVID Lens or use the standalone HTML and PDF. This targeted historical analysis examines vaccination strategies and subsequent deaths. It cannot determine the cause of an individual death. An all-cause endpoint avoids having to choose between COVID and another underlying cause. It remains vulnerable to missing deaths, loss to follow-up and group selection.

## Study populations

**Placebo trials.** Use the assigned arm among eligible recipients of at least one injection. A person enters at the first injection and contributes one day on that date. Follow-up includes death day, ending at the earliest applicable death, study exit or blinded cutoff. See `scripts/dayzero_trials.py` for field and date handling. This is a recipient analysis. Assignment remains randomized at enrolment, but restricting to injected participants or subgroups need not preserve balance. The Moderna trial includes outside vaccination before some exits. The alternative censoring rule is available separately. A published adverse event starting before unblinding can end in death later. This analysis uses death dates.

* Pfizer C4591001 uses an absent COMBODFL flag (N) with documented nonobesity. The additional screen matters because the indicator alone can admit obese participants. The S1 and S6 releases are checked against one another. They represent one trial.
* Moderna P301 uses RISKGR1 equal to Not At Risk plus known BMI below 30. The BMI rule is our additional restriction. The published trial flags only sensitivity omits that restriction. Unknown BMI is not presumed normal.
* The baseline SARS-CoV-2 result is a proxy for prior infection. Negative tests can miss remote infections. Cells with fewer than 100 people at risk in either arm are withheld. A zero event count does not prove a zero rate.
* AstraZeneca AZD1222 provides aggregate counts and person-years. The reported counts without baseline conditions cannot identify deaths in that subgroup. Exposure outside the trial affects both arms. Subgroup bounds are logical limits only. No subject records were inferred.

**Czech daily file.** The [Palacký University copy](https://github.com/PalackyUniversity/uzis-data-analysis/tree/main/data) contains 11,028,372 rows. We retain known sex, birth by 2016, survival to 27 December 2020 and no later dose without a first date. The last observed death date is 31 December 2022. Doses after that date confer no exposed time. Birth year gives age reached in 2021. The source supplements administrative data with demographic counts. It cannot measure clinical history, residence changes, prior infection or within-day order.

**Czech weekly file.** The [Ministry’s CSV](https://data.mzcr.cz/data/distribuce/402/Otevrena-data-NR-26-30-COVID-19-prehled-populace-2024-01.csv) has one record per reported infection or an uninfected placeholder. No person identifier links episodes. The direct transfer stopped after 181,799,248 bytes. The local [compressed copy](https://github.com/skirsch/KCOR/tree/main/data/Czech) matched those bytes, the full declared uncompressed length 1,417,858,285 and the [schema](https://data.mzcr.cz/data/schemata/402/Otevrena-data-NR-26-30-COVID-19-prehled-populace-2024-01.csv-metadata.json). No full official digest was available. The [technical PDF](https://www.nzip.cz/data/isin-covid/metodicke-popisy/Otevrena-data-NR-26-30-covid-19-prehled-populace-2024-01.pdf) describes 12,580,942 rows. The copy has 12,597,668. Whether these reflect different versions is unresolved.

Use only Infekce = 1, known sex, birth bands 1920–2014, known first positivity and zero Deyo–Charlson score (DCCI) at that infection. No positive record means a default zero in every such row. The code therefore excludes this group. A measured zero also cannot exclude all illness. Primary entry is the later of four ISO week numbers after the first positive and the first Monday of the calendar year after its ISO year. This reduces the risk of selecting on health care later in the year of infection. Entry requires survival without a first dose in a prior week and consistent dose order. Follow-up ends 31 December 2023 using LPZ death weeks. Missing LPZ dates are not automatically replaced with surveillance dates. Later infection records cannot be linked to check missing outcomes on earlier ones.

The earlier-entry sensitivity uses only the four-week-number gap, so the lookback may include care after vaccination. The pre-rollout sensitivity restricts the primary analysis to tests before 21 December 2020. These analyses are exploratory and overlap. Vaccine time starts in the entire injection week, which can include days before the dose. Two ISO weeks cannot recover an exact fortnight.

## Mathematics

* Trial incidence is deaths divided by observed days. Multiply by 365,250 for display per 1,000 person-years. The ratio divides the two unrounded rates. For A and B deaths with V and U time, condition on A+B and invert the binomial distribution for an equal-tailed 95% interval. Transform endpoints p to (p/(1-p)) × U/V. A zero denominator event count can give an unbounded interval. With no events in either arm there is no estimate.
* For Czech records allocate each time unit to one vaccination state using integer, half-open time ranges. Unvaccinated time stops before the first dose. First follows the first product across subsequent doses. Dose 1 through Dose 4 follow the current product until the next dose. All three means Pfizer, Moderna and AstraZeneca only. An earlier unvaccinated period may contribute to more than one comparison. No time after another first product is assigned to the unvaccinated group.
* The comparison tables retain strata with both exposed and unvaccinated time. The daily key is date × birth year × sex. Weekly keys use ISO week, five-year birth group, sex and a 13-week first-positive block. Half-years describe observation time, with the December 2020 tail folded into 2021 H1. Weeks are assigned by Monday. Reported ages are anchored in 2021. Rows with under 100 vaccinated person-time units before overlap restriction are withheld.
* Within each stratum let A,B denote deaths and V,U person-time in vaccinated and unvaccinated states. The [Mantel–Haenszel rate ratio](https://jhanley.biostat.mcgill.ca/c634/stratified/R1986_12Stratified%20Analysis.pdf) is R/S with R = Σ AU/(V+U) and S = Σ BV/(V+U). Approximate log variance = Σ[(A+B) VU/(V+U)²] / (RS). Display an interval when each event count is at least ten. The aggregate files include all three components, plus excluded exposed events and time. The estimate can differ markedly from the pooled crude ratio. Different brands need not have the same control set.
* No model corrects for healthy vaccinee selection, frailty, treatment, differential coding, residence or all aspects of testing. Ratios in the first few days are an important check for selection. Appointment survival and deferral during acute illness can suppress early rates. Analyses of many strata create chance signals. The oldest group was investigated after reviewing the data. Nominal intervals do not account for that selection.

## Revised causes

Use comparable releases with the same reporting or registration basis. German RKI reporting weeks and final Destatis underlying causes count different quantities. Net changes cannot recover a transition matrix. The Munich article’s Crossref abstract is archived, with its case example and breakdown checked against the online article. The Minnesota review records disagreement in both directions. Massachusetts changed surveillance rules. Canadian coverage changed. No reclassification percentage from a separate system is applied to an all-cause comparison.

## Reproduction and privacy

The downloadable archive contains processing scripts, aggregate datasets, input hashes, source metadata, calculation code, tests and 32 public snapshots. Six deidentified source files stay under `~/.covid-lens-inputs` with private file permissions. The private file names and SHA-256 digests are in `data/dayzero/manifest.json`. The two population URLs and CSV hashes are in daily.json and weekly.json. Trial metadata, original production archive addresses and member names are in trials.json. Keep individual records and temporary files off the web server and out of version control. The package does not provide authorized access to AstraZeneca participant records.

From the archive or the research directory validate the public files and aggregates using Python 3.12.

```sh
python3 scripts/dayzero.py --check
python3 -m unittest discover -s tests -p test_dayzero.py
```

With the six original inputs present, Poppler pdftotext and uv installed, run the complete extraction in a fresh copy. The packages are local analysis dependencies. The scripts do not send records over the network.

```sh
python3 scripts/dayzero.py --check --private
uv run --python 3.12 --with pyreadstat==1.3.9 --with pandas==3.1.2 --with jmp-convert==0.1.0 python scripts/dayzero_trials.py
uv run --python 3.12 --with duckdb==2.0.1 --with numpy==2.5.5 python scripts/dayzero_czech.py
python3 scripts/dayzero_az.py
uv run --python 3.12 --with openpyxl --with lxml python scripts/dayzero_germany.py
python3 scripts/dayzero_revisions.py
python3 scripts/dayzero.py --check --private --archive Sources-and-analysis.zip
python3 -m unittest discover -s tests -p test_dayzero.py
```

In the full application repository, use Node 22, Playwright, esbuild and LENS_CHROME. Run `node scripts/portable-vaccines.cjs out/dayzero --dayzero` and copy Day-zero-mortality.pdf to public/static/day-zero-mortality.pdf before the production build. Use `npm test`, `npm run build` and `npm run test:e2e`. Only aggregates are served.
