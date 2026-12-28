# Ioannidis and Raoult · Evidence audit

Open [Mortality → All-cause deaths → Ioannidis & Raoult](http://127.0.0.1:3000/?view=dayzero&section=authors). This targeted review covers papers involving John P. A. Ioannidis and Didier Raoult’s team at IHU Méditerranée Infection. It does not cover every paper from either group. Cohorts from the same site or country may overlap. We have no cross-study identifiers and never add their participants or deaths together.

## Which records measure the first two weeks?

| Source | Time starts at | What we can check |
| --- | --- | --- |
| [Riedmann et al.](https://doi.org/10.1016/j.jinf.2025.106497) and [corrigendum](https://doi.org/10.1016/j.jinf.2025.106522) | Injection date | Original and corrected two-week mortality table among previously infected adults in Austria |
| [Chalupka et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC11475503/) | Injection date for all deaths, seven days later for COVID endpoints | Published estimates comparing fourth and third doses |
| [Fournier et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC8803903/) | Latest dose to positive test | Individual cases with death, hospital and ICU flags, no death dates |
| [Houhamdi et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC9015264/) | Latest dose to diagnosis, if recorded | Published timing distribution among diagnosed cases |
| [Brouqui et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC10651676/) | IHU admission per codebook | Six-week death after presentation with COVID-19. No vaccination date |
| [Pezzullo et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC9613797/) and [Axfors and Ioannidis](https://pmc.ncbi.nlm.nih.gov/articles/PMC8934243/) | Pre-vaccination survey period | Deaths per estimated infection |

Only the first study has a dose-specific two-week comparison starting on injection day. Matching used index date, age group, sex and nursing home residence. The replacement Table 3 gives matched crude hazard ratios of 0.33, 0.24, 0.30 and 0.44 for all causes after doses 1, 2, 3 and 4+. COVID mortality after dose 1 changed from 1.11 (95% CI 0.59–2.06) to 0.46 (0.27–0.76). The first interval includes 1. The accompanying lower non-COVID mortality raises concern about selection into vaccination, for example when sick people defer injections.

The original and corrected estimates are hand-transcribed. We checked total deaths against their cause components. The table lacks matched control counts and event times. It gives no separate day-zero count, detailed comorbidities or product breakdown. We cannot refit those hazards or infer an immediate causal benefit. The Austrian fourth-dose comparisons use different controls and timing. Data in `Study-counts.csv` include cause shares or nursing home shares among deaths, which are not risks among recipients.

## Two Marseille recalculations

### Fournier and colleagues

The supplement contains 14,960 people who tested positive from 18 January through 13 August 2021. Any dose includes 995 partially and 161 fully vaccinated patients. We preserve the source’s separate complete flag. Products follow the workbook spelling map in `authors_breakthrough.py`. For two or more doses the recorded latest dose determines the interval. No recorded interval equals zero. The 330 missing intervals remain unknown.

There were 155 tests on days 1–6, 211 on days 7–13, and six deaths recorded across those cases. The interval ends at the test. The deaths cannot be assigned to that 13-day period. There are no population denominators by dose or manufacturer. The dashboard hides cells with fewer than ten positive cases. Filters overlap, so adding visible categories can double count. Hospital and ICU flags can describe the same patient.

For 11,624 Alpha and Delta cases, the binary response was death. We fit logistic models for any dose versus none, then add continuous age, sex and variant in stages. The fully adjusted odds ratio is 0.320 (95% Wald interval 0.164–0.624). The recorded deaths were 10/1,058 versus 147/10,566. Restricting to detected cases can bias associations. Prior infection, testing behaviour, eligibility and comorbidities remain uncontrolled. One vaccinated Alpha death switches age group relative to Table 2, with no change to the overall count.

In the separate late-2021 Houhamdi paper, 55/209 Omicron cases and 64/562 Delta cases with a reported interval tested positive within 21 days. Table 1 prints 8.6% for 498/562, which equals 88.6%. The Omicron vaccination categories sum to 826 versus 825 in the abstract. These checks do not determine why the reporting differs. Neither paper measures antibody-dependent enhancement. Testing patterns, variant circulation and rollout could affect these case distributions.

### Brouqui and colleagues

The paper carries a [journal expression of concern about human research ethics](https://pmc.ncbi.nlm.nih.gov/articles/PMC11123585/). It is distinct from the [retracted Gautret study](https://pubmed.ncbi.nlm.nih.gov/39730229/). The [Dryad record](https://doi.org/10.5061/dryad.ksn02v78v) was embargoed. We used the [public copy and codebook](https://drelef.org/ihu/index.html) associated with the [Science Data Bank deposit](https://doi.org/10.57760/sciencedb.07803). Restoring Windows line endings in memory reproduces the mirror’s checksum. This does not independently authenticate the inaccessible Dryad version. The script also checks the SHA-256 of each saved input.

The paper describes six weeks from diagnosis. The codebook defines DEATH_TIME from IHU admission. We use the latter and include day 42, reproducing 535 of 30,423 all-cause deaths. Another 199 recorded deaths occurred later. Fractional times are grouped by completed day. No fractional time changes the day 27 or day 42 endpoint. The absence of a recorded death is treated as no event for this replication. We did not independently verify every individual’s survival or registry coverage.

The authors disclose 14,360 missing vaccination and medical histories. The same patients lack all nine condition flags. A row with nine zero flags only indicates absence of those recorded conditions. We do not infer general good health, assign missing vaccination or use contact as a substitute for follow-up.

We chose the last three study periods to examine missingness after rollout, starting 22 March 2021. This is a period boundary, not the start of vaccination in France.

| Care at entry, 22 March through 31 December 2021 | Vaccinated deaths / patients | Unvaccinated deaths / patients | Unknown deaths / patients |
| --- | ---: | ---: | ---: |
| Outpatient first | 3 / 1,981 | 18 / 9,336 | 0 / 85 |
| Direct hospital admission | 3 / 85 | 22 / 459 | 116 / 848 |

The unknown column contains 933/12,794 patients and 116/162 deaths. All 116 were direct admissions. In this period, the proportion missing vaccination was 60.9% of direct admissions and 0.7% of people who first received outpatient care. The paper describes its complete subgroup as predominantly outpatient. The file cannot establish why fields were left blank. Missingness concentrated in a high-risk group limits the vaccination comparison regardless of intent. This analysis does not attribute those deaths to vaccination or infection.

### Treatments and model details

- Table 2 compares HCQ plus azithromycin against other known regimens. It excludes 221 patients with unknown treatment and retains all 535 deaths. Covariates are sex, initial outpatient care, four age categories and categorical study period.
- Table 3 uses 16,063 complete histories and 73 deaths, six among recorded vaccine recipients. We include the combination indicator, vaccination, nine separate condition flags, sex, care, period and age collapsed at 70. The earliest observed reference is period 4. The combination count is 12,948 rather than the printed 12,945. The same table gives a combination interval ending at 0.76 while the narrative gives 0.75.
- Table 4 uses the Table 2 covariates and separate indicators for hydroxychloroquine, azithromycin and ivermectin. We used ordinary logistic maximum likelihood, then repeated all three models with Firth’s penalty as a sparse-event sensitivity analysis. Intervals use Wald standard errors. The Firth result is close to the printed vaccination odds ratio. This does not identify the estimator the authors actually used.
- Additional comparisons omit care and treatment, then restrict this version to the last three periods or keep four age groups. A separate conventional full model counts deaths only through day 27.
- [Axfors, Ioannidis and colleagues](https://pmc.ncbi.nlm.nih.gov/articles/PMC8050319/) compared randomized arms within trials. The [2024 correction](https://pmc.ncbi.nlm.nih.gov/articles/PMC10844287/) reported an unchanged HCQ mortality odds ratio of 1.11 (1.02–1.20) when excluding a retracted trial. We used published totals and the published trial-stratified estimate. Pooling individuals across unequal trial allocations can reverse the apparent direction. The Marseille combination study is observational and cannot settle differences in eligibility, illness severity or prescribing.

## Infection fatality before vaccination

For 31 younger surveys from 29 countries and 13 older surveys from 11 high-income countries, we weighted survey estimates within each country by sample size and took the unweighted median across countries. The published medians reproduce at their stated precision. Ages 0–59 and 0–69 overlap, as do the older overall and community groups. Older age cutoffs vary. The estimates are historical and cannot be substituted for an individual’s risk today.

A separate calculation divides deaths by estimated infections from displayed seroprevalence and population. It applies the documented denominator exceptions for Iceland and the USA in the older analysis. For the younger analysis it multiplies the uncorrected rate by 0.95 raised to elapsed months where applicable. The older five-percent sensitivity is approximate. France’s Carrat row under 60 gives 1,306 / (47,753,753 × 0.0671) × 100 × 0.95^3.71 = 0.03370%, versus 0.029% in the supplement. We retain both. The displayed inputs and OSF formula alone do not reconcile them.

## Reproduce the exports

The archive contains aggregate results, source addresses, checksums, calculation scripts and tests. Patient files and third-party documents are excluded. To rebuild the twelve CSVs from those aggregates, run the following in the extracted folder with Python 3.12.

```sh
shasum -a 256 -c SHA256SUMS
python3 -m unittest discover -s tests -p test_authors.py
python3 scripts/authors_archive.py out/authors
```

For a recalculation from the original inputs, the verified environment used NumPy 2.5.5, SciPy 1.18.1, pandas 2.2.3 and openpyxl 3.1.5. The ten published IFR files and expected paths are under `sources` in `data/authors/ifr.json`. The two Marseille scripts expect the three authorized inputs listed in `Sources.csv` under `~/.covid-lens-inputs/` with permissions 0600. The archive intentionally omits those inputs. The code checks file hashes before reading them. The Austrian tables and narrative comparisons are editorial extractions in the three remaining JSON files.

```sh
python3 scripts/authors_ifr.py
python3 scripts/authors_breakthrough.py
python3 scripts/authors_ihu.py
python3 -m unittest discover -s tests -p test_authors.py
python3 scripts/authors_archive.py out/authors
```

From the app repository, `node scripts/portable-vaccines.cjs out/authors --authors` builds the interactive offline HTML, evidence JSON, previews and ten-page PDF. The main portable mortality report also includes the new section. The web dashboard exposes aggregate tables only.
