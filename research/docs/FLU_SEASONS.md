# Seasonal flu per 100,000 infections

The [aggregate rows](../data/respiratory/seasons.json) come from two different studies. Both estimate infections among people who never reached a hospital. Neither directly followed all infected people to an outcome. The numbers describe particular historical influenza seasons or simulations. They should not be read as a current risk, a vaccine comparison or a causal contrast with COVID-19.

## Netherlands

[Backer et al., Epidemics, Tables 1–2](https://rivm.openrepository.com/server/api/core/bitstreams/03667b65-9517-4c31-8a02-6a43ad80f881/content#page=5) and [supplement, sections 1, 3 and 6](https://ars.els-cdn.com/content/image/1-s2.0-S1755436517301895-mmc1.pdf) describe a seasonal flu simulation for the 2015 Netherlands population under the existing vaccination programme. The model combined 11 seasons from 2003–04 to 2014–15, excluding 2009–10. It does not reconstruct the individual 2015 flu season.

The authors combined GP visits for influenza-like illness, the share testing positive, the chance of consulting a GP when ill and the chance of developing flu-like symptoms when infected. Their last probability was about 30%, using fever as a proxy and assuming the same probability across ages and seasons. The denominator therefore includes infections without symptoms. Misclassification of symptoms, care-seeking differences and changes in circulating strains can change the estimates.

### Three calculations

* **All ages, all risk groups.** The 2015 scenario in Table 2 gives means of 1,170,000 infections, 6,572 hospitalisations and 2,058 deaths per season. Dividing the two event means by the infection mean gives about 562 hospitalisations and 176 deaths per 100,000 infections. These are ratios of means. Dividing the separate uncertainty bounds would ignore the correlation of simulated events with infections.
* **Age and medical risk together.** Table 1 gives mean probabilities per 1,000 infections for ten age bands and two risk groups. Multiplication by 100 puts those means on the dashboard scale. The table gives standard deviations. They are not 95% confidence limits, so the interval fields remain empty.
* **Age with both medical risk groups combined.** These rows are our approximate regrouping to match the Dutch COVID-19 age bands. We use the mean symptomatic counts in [Table S5, page 42](https://ars.els-cdn.com/content/image/1-s2.0-S1755436517301895-mmc1.pdf#page=42) as **relative weights only**. The model uses a common symptom probability across cells. This factor cancels when dividing each cell's weight by the sum of weights. Within each new age band we multiply the Table 1 probability for each five-year age and risk cell by its weight, then sum and normalise. The source probabilities, rather than the symptomatic counts, supply the per-infection risks. Repeating this method for all ages gives 566 admissions and 178 deaths per 100,000, within 2% of the independent check against Table 2. Rounding, model averaging and differences between the supplementary and main population totals limit precision. The 80+ category ends at age 99 in this model.

Below age 60 the study applied UK estimates of seasonal influenza complications. For ages 60 and above it used Dutch mortality estimates, a UK risk distribution and assumptions about the fraction of deaths in hospital and hospital fatality. Some modelled deaths occur outside hospital. High medical risk refers to indications for flu vaccination, such as respiratory illness, with additional assumptions about frailty at older ages. Low risk does not guarantee absence of disease. These categories are distinct from a diagnosis count or a comorbidity index. Sex contributes to the underlying model, but the article gives no sex-specific outcome probabilities per infection.

## Hong Kong

[Kwok et al., BMC Infectious Diseases, Table 3](https://pmc.ncbi.nlm.nih.gov/articles/PMC5425986/#Tab3) give population estimates for seasonal A(H3N2). Only that subtype enters this series. The study also reported 2009 pandemic A(H1N1), which is excluded here.

Four rounds of blood collection gave three observation intervals. The date ranges span the start of the first round in each pair through the end of the next. Adjacent ranges overlap on the calendar because participants provided samples on different dates. The largest A(H3N2) wave occurred in August–October 2010 between rounds 2 and 3. Do not sum the intervals as calendar years.

The authors used antibody changes among unvaccinated participants aged two and above, weighted to Hong Kong's age structure, to infer community infections. Small numbers of older participants, limited participation, antibody responses that do not reach the study threshold and assumptions about vaccinated people can affect the denominator. The numerator is modelled excess respiratory hospitalisations or excess all-cause deaths attributable to A(H3N2). These are estimates from population patterns, not a count of individual confirmed outcomes.

| Rounds | Estimated infections | Excess respiratory hospitalisations | Excess deaths |
| --- | ---: | ---: | ---: |
| 1–2 | 158,000 | 942 | 73 |
| 2–3 | 520,000 | 5,300 | 409 |
| 3–4 | 67,800 | 476 | 37 |

The script divides the published event estimates by the infection estimates, multiplies by 100,000 and checks against the rounded rates per 10,000 in Table 3. It scales both published interval limits by ten. The intervals reflect uncertainty in estimated infections only. They leave out uncertainty in the regression that generated the excess events.

[Dataset S2, weekly surveillance CSV](https://pmc-oa-opendata.s3.amazonaws.com/PMC5425986.1/12879_2017_2432_MOESM1_ESM.csv) contains 762 weekly surveillance rows and 4,258 A(H3N2) detections in 2010. The number of positive specimens is not the population infection denominator. The file lacks the hospitalisation and mortality series needed to refit the excess-event models. Our calculations check the published estimates and rates, without claiming an independent refit.

## A denominator discrepancy in a UK report

We excluded the seasonal comparison in [Welsh Government Science Evidence Advice, Appendix 4, pages 32–33](https://www.gov.wales/sites/default/files/publications/2023-07/science-evidence-advice-the-social-cost-of-a-covid-infection-october-2022.pdf#page=32). It takes a FluSurvey figure of 42 of 2,306 respondents, or 18.2 per 1,000, and applies that rate to England’s population to obtain about 1.01 million cases for 2017–18. It then uses a 23% symptom assumption to turn the severe outcome rates into rates per infection.

The [Public Health England week 17 report, page 2](https://assets.publishing.service.gov.uk/media/5ae1a8ba40f0b60a9a985c94/Weekly_national_influenza_report_week_17_2018.pdf#page=2) identifies the same 42/2,306 figure as **one week of self-reported influenza-like illness**, the week ending 22 April 2018. Its timing and illness definition cannot support a full season's influenza infection denominator. Adjusting for asymptomatic infection cannot repair either mismatch. This finding concerns the flu calculation in that appendix and provides no evidence of intent.

## Missing intensive care data

Neither the Dutch model tables nor the Hong Kong H3N2 series above supports an age-specific ICU estimate. [A US bed-capacity study](https://pmc.ncbi.nlm.nih.gov/articles/PMC9693626/) sets the ICU fraction to 10% of hospitalised patients at every age by assumption. We did not import that fraction into either population. The [2015 Auckland serology study](https://academic.oup.com/jid/article/219/3/347/5054657) estimated attack rates for unvaccinated people only. Combining those rates with admissions among everyone in the [hospital surveillance report](https://www.phfscience.nz/media/ugfj2fcb/esr-influenza-annual-report-2015.pdf#page=45) would mix different populations.

## Reproduction

From the research directory, run the standard-library script with the published numerical inputs.

```sh
python3 scripts/flu_seasons.py --check
```

For source-level checks, download the two public PDFs and two public Hong Kong aggregate sources to a temporary directory. The script calls Poppler's pdftotext and parses Table 1, Table 2, Table S5 and the [Table 3 XML](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC5425986/fullTextXML). It also checks the surveillance CSV digest and totals. No individual records are needed.

```sh
work=$(mktemp -d)
curl -fLsS 'https://rivm.openrepository.com/server/api/core/bitstreams/03667b65-9517-4c31-8a02-6a43ad80f881/content' -o "$work/dutch.pdf"
curl -fLsS 'https://ars.els-cdn.com/content/image/1-s2.0-S1755436517301895-mmc1.pdf' -o "$work/si.pdf"
curl -fLsS 'https://www.ebi.ac.uk/europepmc/webservices/rest/PMC5425986/fullTextXML' -o "$work/hk.xml"
curl -fLsS 'https://pmc-oa-opendata.s3.amazonaws.com/PMC5425986.1/12879_2017_2432_MOESM1_ESM.csv' -o "$work/hk.csv"
python3 scripts/flu_seasons.py --check --verify "$work"
```

Omit `--check` to recreate the aggregate JSON. Article and supplement data remain subject to the source terms.
