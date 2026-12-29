# Qatar and United Arab Emirates infection denominators

The [Gulf table](../data/respiratory/gulf.json) contains 38 COVID-19 estimates from two analyses. These are published model outputs, rescaled to 100,000 infections. Neither table provides paired event and infection counts for these estimates. Those fields remain blank. No patient records, unrelated denominators or inferred counts enter the table.

## Qatar national model

[Seedat et al., Scientific Reports (2021), Tables 1 and 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC8440606/#Tab2) modelled the epidemic through 22 November 2020. Their model used PCR and antibody surveys, testing, hospital and mortality data to estimate outcomes across documented and undocumented infections. The all-age result reflects Qatar's young population. The study also reports nine age bands from 0–9 to 80+. Details by sex and comorbidity are unavailable in this table.

| National estimate | Published denominator | Per 100,000 infections | 95% credible interval |
| --- | ---: | ---: | ---: |
| Acute-care bed admission | 13.10 per 1,000 | 1,310 | 1,282–1,324 |
| ICU bed admission | 1.60 per 1,000 | 160 | 158–161 |
| COVID-19 death | 1.85 per 10,000 | 18.5 | 17.4–19.5 |

The hospital row measures admission to an acute-care bed. Isolation and precautionary admissions were part of local practice. The ICU row measures bed use, a different endpoint from a WHO critical illness classification. [Supplementary Figure S2 and Table S1](https://pmc-oa-opendata.s3.amazonaws.com/PMC8440606.1/41598_2021_97606_MOESM1_ESM.docx) allow transfers from acute care to ICU, so adding the two rates could double count people. Figure 1D separately gives a time-specific combined estimate of 13.8 per 1,000 on 22 November, affected by the delay between infection and admission. It is not the age-specific model parameter in Table 2.

We multiplied each admission estimate and its limits by 100, and each fatality estimate and its limits by 10. Under age 20, Table 2 prints 0.00 per 10,000 for the fatality estimate and both limits. This precision cannot establish zero risk. The very narrow model intervals do not capture every source of uncertainty, including missed infections and admission policy.

These numerical transformations use the [versioned Table 2 XML](https://pmc-oa-opendata.s3.amazonaws.com/PMC8440606.1/PMC8440606.1.xml) from Seedat et al., [doi:10.1038/s41598-021-97606-8](https://doi.org/10.1038/s41598-021-97606-8), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The original clinical databases were not part of this extraction.

## Death rates across four dates

The [COVID-19 Forecasting Team, The Lancet (2022), Table 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC8871594/#tbl2) presents modelled all-age fatality ratios for 190 countries and territories. We used the corrected publication and the first four columns, which retain local age structures. Each percentage and 95% uncertainty limit was multiplied by 1,000. The final four age-standardised columns refer to a different target population and are excluded.

| Date | Qatar deaths per 100,000 infections (95% UI) | UAE deaths per 100,000 infections (95% UI) |
| --- | ---: | ---: |
| 15 Apr 2020 | 77 (23–320) | 246 (100–478) |
| 15 Jul 2020 | 61 (18–274) | 194 (86–386) |
| 15 Oct 2020 | 54 (15–238) | 170 (82–307) |
| 1 Jan 2021 | 52 (15–204) | 161 (82–272) |

These are date-specific predictions. The model combined antibody surveys, adjustments for waning and estimates of deaths directly attributable to COVID-19. Its predictions also depend on location, clinical covariates and time. [Appendix 1, PDF page 20](https://pmc-oa-opendata.s3.amazonaws.com/PMC8871594.1/mmc1.pdf#page=20) reproduces the selected numbers. [Appendix 2, Tables S1, S3 and S4](https://pmc-oa-opendata.s3.amazonaws.com/PMC8871594.1/mmc2.pdf) lists mortality sources for both countries, and serosurveys for Qatar. We found no UAE serosurvey in that model's survey inventory. UAE values are therefore model predictions with substantial uncertainty. The local Qatar analysis and multinational estimates use different models and time frames. They should remain separate.

The [versioned Table 2 XML](https://pmc-oa-opendata.s3.amazonaws.com/PMC8871594.1/PMC8871594.1.xml) is credited to the COVID-19 Forecasting Team, [doi:10.1016/S0140-6736(21)02867-1](https://doi.org/10.1016/S0140-6736(21)02867-1). The linked XML records the correction first published on 14 April 2022.

## Sources checked but excluded from infection-based comparisons

* [The Abu Dhabi serosurvey](https://pubmed.ncbi.nlm.nih.gov/33893483/) sampled households and labour camps in July–August 2020. Their estimated antibody prevalence differed considerably (10.4% and 68.6%). No aligned outcome counts for all infected members of each sampling population were available. Dividing countrywide deaths by either subgroup's antibody prevalence would mix populations.
* [Abu Dhabi's confirmed-case analysis](https://pubmed.ncbi.nlm.nih.gov/33761710/) includes asymptomatic positive cases but still requires confirmation. [The hospital cohort](https://pubmed.ncbi.nlm.nih.gov/35135491/) starts at admission. Neither supplies the infection denominator needed for UAE admissions or ICU risk.
* [The later Qatar national cohort](https://bmjpublichealth.bmj.com/content/1/1/e000479) tracks documented infections and clinical severity. It does not extend the earlier all-infection bed-admission table through Omicron.
* [Qatar seasonal flu surveillance, 2016–18](https://ecronicon.net/assets/ecnh/pdf/ECNH-03-00191.pdf) used symptomatic presentations and population denominators. [Dubai seasonal flu surveillance, 2017–19](https://www.auctoresonline.org/article/1705) reported the inpatient share of reported cases. Neither establishes the corresponding number of all influenza infections. These sources cannot support a local COVID-to-flu risk ratio.

## Reproduction

From the research directory, use Python 3.11 or later. The script downloads the two article XML files from PMC's open-access distribution, validates pinned SHA-256 digests, verifies header units and compares the extraction to the saved table.

```sh
python3 scripts/flu_gulf.py --check
```

For offline use, save the two XML files as PMC8440606.1.xml and PMC8871594.1.xml under the same directory and pass that directory to `--xml-dir`. Omitting `--check` rebuilds the public JSON. The script does not refit either model.
