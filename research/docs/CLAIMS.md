# Public statements about COVID-19 vaccines

The [interactive register](http://127.0.0.1:3000/?view=claims) compares a selected set of public statements with contemporaneous evidence, subsequent findings and any documented official response we identified. The first release contains 82 checks across 11 countries and European Union institutions, including 76 short original-language excerpts and six summaries. A single event may yield more than one check if the outcomes differ.

## Reading the record

- **Statements** supports name, date, product, original phrase and translated text searches. Filter by place, speaker type, topic or assessment. Copy link gives the selected item a stable URL. For example, [Australia’s infection estimate](http://127.0.0.1:3000/?view=claims&item=au-skerritt-infection) opens a single record.
- **Key checks** highlights twelve cases chosen for clear numerical comparisons, important differences between endpoints and documented corrections or rulings. This is an editorial selection without a popularity or intent score.
- **Follow-ups & rulings** includes corrections, public replies, clarifications, regulatory changes and broadcasting or industry decisions. Some come from independent bodies. A later change in scientific evidence need not mean that an earlier statement was wrong. Absence of a follow-up entry means none was documented here.
- **By country** groups statements by setting or issuing institution. Multi-country company announcements appear once. Government includes former officeholders. Clinicians acting in a government or industry role generally appear under that role.
- **Our findings** includes selected previous COVID Lens calculations and published comparison estimates. These contextual comparisons do not substitute for the evidence directly linked to a statement. Country, age, eligibility, exposure, calendar period, variant, risk window and outcome can differ.

## Selection and assessment

We looked for checkable public claims from officials, political figures, doctors, companies and news organizations. We prioritized strong assurances, numerical claims, named sources, important policy decisions and official corrections. We also included qualified statements and challenges to vaccine safety using the same evidentiary rules. The sample is neither exhaustive nor random. Counts cannot be used to rank countries, speakers or outlets. The labels are editorial assessments of wording. No assessment establishes a speaker’s intent, fraud or legal liability.

| Assessment | Test |
| --- | --- |
| Contradicted | Reliable evidence supplies a counterexample to an absolute claim or shows a directly incompatible figure. |
| Overstated | The statement extends a limited finding, drops an important qualification or presents uncertain evidence too confidently. |
| Revised | A materially different assessment or figure followed a correction or update. |
| Qualified | The wording fits the available evidence within the scope reviewed, including an explicit acknowledgment of uncertainty. |
| Unresolved | The data or wording are insufficient to settle the point. |

A record can have both a substantive finding and a later clarification. In those cases the assessment addresses the precise claim being tested. We keep the later response beside it. For example, ONS originally had support for the third-dose comparison, but the wording retained after a correction conflicts with the replacement workbook. The fourth-dose comparison still holds against the unvaccinated group. Both can be checked separately.

The source field links to the best record we identified. It may be a transcript, agency page, contemporaneous news account, press release, fact-check, case decision or archived document. The locator explains the source and, when needed, the date chosen. The date describes the recorded event or published version, not necessarily when an article quoting it appeared. Several broadcasts have only secondary transcripts available. English summaries are paraphrases. Short quotations retain the source language. Follow the links to inspect qualifiers and surrounding material. Some publishers require a browser, subscription or access verification. This package preserves citations, not full copies of third-party pages or videos.

## Important quantitative checks

**France.** For symptomatic positives in the week of 28 June to 4 July 2021, [contemporary reporting](https://www.leparisien.fr/societe/sante/covid-19-peut-on-vraiment-dire-comme-jean-castex-que-96-des-18-000-cas-mardi-etaient-non-vaccines-21-07-2021-LBDA2O7ORFEMXMIOU74A77FOIE.php) gave 83% without a dose, 4% recently starting, 9% with an earlier first or recent second dose and 4% fully vaccinated. The sum 83 + 4 + 9 = 96 refers to incomplete immunization. The [DREES table](https://drees.solidarites-sante.gouv.fr/sites/default/files/2021-10/210806%20Appariement%20sivic-sidep-vacsi%20-%20Drees_0.pdf#page=3) for 19–25 July covers a later week. Counts by vaccination status are not vaccine effectiveness estimates.

**Australia.** Compare [John Skerritt’s remarks](https://pmtranscripts.pmc.gov.au/release/transcript-43521) with [the blinded COVE follow-up](https://www.nejm.org/doi/full/10.1056/NEJMoa2113017). The paper distinguishes 93.2% efficacy against symptomatic disease, 82.0% against infection with or without symptoms and 63.0% against asymptomatic infection. The endpoints overlap.

**England.** COVID Lens compared Table 1 of both versions of the [ONS death data](https://www.ons.gov.uk/peoplepopulationandcommunity/birthsdeathsandmarriages/deaths/datasets/deathsbyvaccinationstatusengland/deathsoccurringbetween1april2021and31may2023) against the [bulletin](https://www.ons.gov.uk/peoplepopulationandcommunity/birthsdeathsandmarriages/deaths/bulletins/deathsinvolvingcovid19byvaccinationstatusengland/deathsoccurringbetween1april2021and31may2023). We checked both sexes and all ages, COVID-involving deaths, age-standardised rates per 100,000 person-years, third dose or booster at least 21 days earlier versus unvaccinated. Only months with both estimates entered the comparison. The table keeps later doses separate.

| Month in 2022 | Workbook rows, comparator and third dose | Original third dose | Corrected third dose (95% CI) | Unvaccinated (95% CI) |
| --- | --- | ---: | ---: | ---: |
| September | 478 and 485 | 11.0 | 49.9 (44.2–55.7) | 45.7 (33.4–60.9) |
| October | 489 and 496 | 19.5 | 131.5 (120.6–142.4) | 123.8 (102.0–145.7) |
| November | 500 and 507 | 10.0 | 100.0 (88.7–111.4) | 64.6 (49.8–82.4) |

The correction affected person-years. The original workbook had lower third-dose rates in 20 of 20 assessable months, the revision in 17 of 20. The fourth-dose group had lower rates in 14 of 14 months. These are comparisons of published point estimates. Intervals overlap for the first two exceptions. Neither the age standardization nor a comparison of intervals resolves underlying confounding.

**Timing.** We retain each source’s vaccination categories. Some comparisons deliberately start 7, 14 or 21 days after vaccination and cannot assess harms from the day of injection. The separately linked blinded all-cause analysis counts from the first injection. A death after vaccination or diagnosis alone does not determine the cause.

**Biological persistence.** Blood RNA, intact translatable RNA, antigen retained by lymph nodes and newly synthesized protein are distinct measurements. The [Moderna blood measurements](https://pubmed.ncbi.nlm.nih.gov/39298422/) and [lymph-node work](https://pmc.ncbi.nlm.nih.gov/articles/PMC8786601/) can challenge short universal clearance estimates. Neither establishes ongoing production for months, its frequency or clinical harm.

## Reproduction and exports

The sources are organized under `data/claims/`. The regional files are editorial records with stable IDs. The 20 contextual comparisons in `benchmarks.json` contain the source, calculation or interpretation and a relative dashboard URL. Evidence JSON includes the association between each statement and its contextual comparison, plus chart values. The PDF covers the full set regardless of the active filter.

From the extracted archive, Python 3.12 and the standard library can regenerate the tables and the deterministic source archive.

```sh
shasum -a 256 -c SHA256SUMS
python3 -m unittest discover -s tests -p test_claims.py
python3 scripts/claims_archive.py out/claims
```

Open Statements.csv by date and ID. Its comparison field links each record to the corresponding ID in Benchmarks.csv. Sources.csv keeps repeated references if they served different records. Its type field distinguishes the statement, evidence, additional sources, replies and comparison references. Benchmarks.csv contains the 20 contextual checks. The ZIP contains the selected aggregate data, this guide, archive scripts, offline tests and file hashes. It excludes patient records. Rebuilding the exports does not repeat the editorial research or independently verify every quotation.

To generate the portable dashboard, PDF and previews from the application repository, run `node scripts/portable-vaccines.cjs out/claims --claims`. Use the repository's existing browser and export dependencies. The dashboard can be read offline. Links to original material need network access.
