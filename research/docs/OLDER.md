# All-cause mortality at ages 77–101

28 December 2026 · COVID Lens · [Interactive report](http://127.0.0.1:3000/?view=dayzero&section=older)

## Why the estimate changes

The original 1.53 describes a stratified incidence rate ratio. In 8,562 eligible Czech first-infection records, 377 deaths over 525,806 vaccinated person-weeks and 256 over 375,856 still-unvaccinated person-weeks give a crude ratio of 1.053. Conditioning separately on calendar week, five-year birth band, sex and a 13-week first-positive block yields 1.535 (nominal 95% CI 1.263–1.865). Two independent calculations agree, using interval histograms and an explicit row for each eligible week in SQL. Both rely on the same recorded dates.

The LPZ field is missing through 2023 for 205 records where a separate death field precedes entry. One other record has a later LPZ date. Neither field proves the cause of death. Excluding the 206 conflicts gives 1.384 (1.137–1.685). Using the earliest death field for eligibility and follow-up gives 1.380 (1.134–1.680). Requiring a known test type in addition to excluding conflicts gives 1.160 (0.947–1.421). A missing test type can reflect documentation. This last analysis estimates a narrower population and cannot establish that the overall association disappears.

The age split was examined after the results were seen. In the narrower group, 87–101 gives 1.93 (1.39–2.67), compared with 0.77 (0.59–1.01) at 77–86. These intervals omit multiplicity, selection and linkage uncertainty. Independent confirmation requires prior specification of these age bands and criteria, full vital status, residence, frailty, care setting and vaccination histories. None of the four other countries reviewed identifies this same subgroup.

## Design

1. Count only infection number 1. Require known sex and birth years 1920–44. Ages are those reached in 2021. Deyo–Charlson score zero covers selected diagnoses in the lookback through the first-positive year. Absence of coding can be ambiguous. Exclude no-infection placeholders with uniformly zero scores. The population file has no shared identity across episodes to validate death linkage.
2. Enter at the later of four week numbers after the first positive and the first Monday of the calendar year after the test ISO year. Exclude people already vaccinated, dead before entry by LPZ, or with missing or inconsistent first-dose order. End at LPZ death week inclusive or 31 December 2023. No grace period applies. The entire injection week counts as exposed, including possible days before the injection. Each week is assigned to the half-year of its Monday.
3. Before dose one all time is unvaccinated. Track the first manufacturer across later switches. The current dose count increases in the week of each injection. The separate current-product table attributes time to the product received at the latest dose. In weeks-since-dose tables each interval ends before the next dose. Doses 5 and 6 are combined in the 5+ group. One sixth dose used the same product as dose five. Later dose recipients must live to reach the next appointment. Comparisons across these groups cannot estimate a causal effect of adding a dose.
4. Only retain strata with both types of exposure. Control counts overlap across brands, doses and time-since-dose windows. In each stratum A and B deaths occur in V and U person-weeks. Sum AU/(V+U) to obtain R and BV/(V+U) to obtain S. Report R/S. Sum (A+B) VU/(V+U)² and divide by RS for approximate log variance. Show a 95% interval with at least ten deaths in each group and a finite positive ratio. Omit Czech explorer cells with fewer than 100 exposed weeks before matching. Never substitute zero for an undefined ratio.
5. The landmark analyses classify only survivors already enrolled on the specified Monday and hold vaccination group fixed for up to 26 weeks, even across later starts. The week containing the Monday counts in full. These checks complement the primary time-varying classification. They cannot ensure medical comparability.
6. The documentation gives 12,580,942 rows. The working CSV gives 12,597,668. A fixed roster and unchanged historical records would allow each repeat infection after the listed cutoff to add one row while first infections replace placeholders. Since 31 August is a Saturday, including all versus none of week 35 bounds the hypothetical late additions. The 17 Ministry ranges cluster in the first 40% of the file. The archived verification document contains digests and offsets. Removing IDs above the stated size is an artificial stress test. Record IDs do not encode release history. A dated earlier snapshot or revision log is required to distinguish additions from replacements.
7. For the Czech and English comparison, use the daily release and ONS Table 4 from April 2021 through December 2022 and match by calendar month, sex and age 80–89 or 90+. Include all vaccine brands and count exposure from first vaccination day. Czech age uses year reached with a July birthday sensitivity. ONS age uses month start. Suppressed English cells and their time are omitted with sensitivity bounds. No shared infection or health restriction is possible. Dutch person-days are rounded. Norwegian and Austrian models are published results. The source links and precise group definitions appear in external.json and literature.json.

## Reproduce

The analysis archive contains original public tables, scripts, aggregate estimates, tests and a checksum list. The Dutch and Czech methods PDFs, English workbook, and Norwegian supplement remain in their original formats. See the [Austrian journal article](https://www.sciencedirect.com/science/article/pii/S016344532500091X) for Tables 1 and 2. That paper is linked only. The original Czech inputs stay outside the archive. File names, hashes, addresses and download locations appear in the sources entries in data/dayzero/weekly.json and daily.json. Use the original private directory under ~/.covid-lens-inputs and a private temporary directory. Reproduction requires Python 3.12, uv, Poppler pdftotext and tar.

Run in an extracted copy of the archive. Public-only checks need just Python and the supplied aggregates.

```sh
python3 -m unittest discover -s tests -p test_older.py
uv run --python 3.12 --with openpyxl python scripts/older_external.py
uv run --python 3.12 --with duckdb==2.0.1 python scripts/older_provenance.py
uv run --python 3.12 --with duckdb==2.0.1 --with numpy==2.5.5 python scripts/older.py
python3 -m unittest discover -s tests -p test_older.py
shasum -a 256 -c SHA256SUMS
```

The provenance script rechecks the CSV against the frozen digests of the downloaded ranges. It does not retrieve the Ministry file again. Only the original Czech inputs are required for the last two extraction scripts. In the full application, use the existing Node 22 environment with Playwright, Chrome and esbuild 0.27.4. Set LENS_CHROME to the Chrome executable and run `node scripts/portable-vaccines.cjs out/older --older`. The app serves aggregates only.
