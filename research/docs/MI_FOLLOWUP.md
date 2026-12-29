# 13 heart attacks in detail

[Dashboard](https://djsho.eu/covid19/mi-followup/) · [Timing CSV](https://djsho.eu/covid19/mi-followup/timing.csv) · [Full trial comparison](HEART_ATTACKS.md)

This is a post hoc review of a selected window and a separate open-label period. It covers people with a reported preferred term of myocardial infarction (MI) or acute myocardial infarction. It does not treat isolated chest pain, cardiac arrest, myocarditis or an abnormal test as an MI. Other wording is reviewed separately in the full trial comparison. No person in these two trial extracts had more than one qualifying coded report. Case reports and analysis files come from related sources and are not independent confirmations of a clinical diagnosis.

## Four reports after Moderna dose 2

Among second-dose recipients, days 0–27 from dose 2 had four reports in 14,727 assigned vaccine and zero in 14,635 assigned placebo. Days 0–6 had zero in each arm. The onset days are 12, 14, 20 and 24. Six assigned vaccine received placebo at dose 2 and seven assigned placebo received vaccine. Regrouping by product at that injection gives four in 14,728 vs zero in 14,634. No selected case changed groups.

The crude difference by assignment is +27.2 reports per 100,000 second-dose recipients, with a 95% Newcombe hybrid score interval of −3.9 to +69.8. The two-sided conditional Fisher test sums probabilities of tables no more probable than the observed table at the fixed margins (p = 0.125). No continuity correction or artificial event was added. This is one of several explored intervals and is unadjusted for selection and multiple comparisons. The full blinded comparison from injection one has 11 vs 15. Neither comparison establishes or excludes a causal effect. Reaching dose two is itself a post-randomization selection.

The denominator for the crude difference includes all second-dose recipients. Of these, 14,723 and 14,631 entered day 7, and 14,700 and 14,600 had follow-up extending through day 27. Days 7–27 contributed 308,925 vs 306,974 person-days through MI or the blinded end. A calendar day of follow-up represents a trial observation interval. It does not guarantee daily contact or complete ascertainment. For P301 the blinded end is the earlier of the participant’s Part A end and March 26, 2021, checked against unblinding, death and study exit.

## Crossover clocks

For the selected crossover cases, two placebo injections preceded the active series. Only active injections count towards active dose number. Calendar-date subtraction assigns the injection date to day 0 and the next dose date to that new dose. Day zero is fully included even without a clock time. The CSV has disjoint bins plus overlapping summaries for days 7–27, 0–27 and all available days. Do not sum summary rows or alternative clocks.

| Original placebo arm | Before open-label trial vaccine | After first active dose until next | From second active dose | All time after crossover |
| --- | ---: | ---: | ---: | ---: |
| Moderna, MI / person-days | 0 / 39,709 | 1 / 404,910 | 6 / 882,329 | 7 / 1,287,239 |
| Pfizer, MI / person-days | 0 / 157,711 | 1 / 385,339 | 1 / 488,289 | 2 / 873,628 |

Before starts at unblinding, including original placebo participants who never received an open-label trial vaccination. The after intervals start at the actual recorded open-label injection. Time ends at the first qualifying MI in that phase, death, discontinuation or extract end. For those without crossover there is no after interval. A previous report before the open-label phase does not remove a person from the post-crossover eligibility count. One Moderna recipient had an MI before a later second active dose, leaving 11,732 at risk at that injection out of 11,733 recipients. No pre-crossover MI was found after unblinding in these original placebo groups. Prior vaccination outside the trial may be incompletely recorded. These intervals have very different lengths, selection and calendar periods. They cannot serve as exchangeable unvaccinated and vaccinated controls.

- **Moderna P301** runs through May 4, 2021 or earlier exit or death. Among 12,649 original placebo recipients with an active open-label exposure, four had already received a blinded active product, two had their first explicitly active open-label record at a later visit, 22 had a second-dose date without two explicit active exposure records, and two had an active date before the recorded unblinding date. Flags overlap across 27 people, none of whom had a crossover MI. Use recorded product and date for exposure. Two other unblinding dates were after study exit and contribute no days. An active dose before the recorded unblinding date starts the after interval on the injection date and contributes zero before days.
- **Pfizer C4591001** uses the S1 study end through March 13, 2021. Among 19,661 crossover recipients, excluding 87 outside the safety set and 49 younger safety participants reproduces the 19,525 aged 16+ in [sponsor table 21](https://phmpt.org/wp-content/uploads/2021/12/STN-125742_0_0-Section-2.7.4-summary-clin-safety.pdf#page=253). Both MIs remain. [FDA p. 76](https://www.fda.gov/media/152256/download#page=76) describes 852 with prior confirmed COVID. We find 846 by strict blinded end, 853 before crossover and 852 under the pre-crossover all-available rule. The numerical match does not establish FDA’s selection code. Day 16 in the review is consistent with 15 elapsed days on an inclusive clock. Neither MI has an onset time of day.

## Clinical context and attribution

Case-level checks link injections, medical history, serious event and hospital records before aggregation. All 13 were recorded as serious, hospitalized and nonfatal. In P301 one hospital stay had already begun, nine began on the MI date and one later. Seriousness criteria, severity grade and ICU admission are separate. The outcome field is a study record, not a guarantee of lasting recovery. No explicit investigator rationale was identified for the eleven P301 reports in the section 15 narratives. All eleven corresponding [CIOMS reports](https://drive.google.com/file/d/1-0yulDo0rdUupNjZ4Sz1zDmG8fk263Bs/view) were checked. Separate sender comments agreed in ten, citing background risks in eight. These included previous cardiac disease, high lipids, hypertension, diabetes, age and smoking history. A sender's argument and an investigator's classification are different evidence. Missing text cannot rule out review elsewhere. Seven safety reports and four case forms mention troponin, and those sets may overlap. Presence of a term is not a validated test result. Pfizer’s alternate-cause fields cited cardiovascular history in one case and unknown in the other.

The [Moderna code](../scripts/moderna_mi_followup.py) checks ongoing general history or an onset known to precede the first blinded dose, using the latest plausible date for a partial year or month. BMI ≥30 uses baseline measurements. The [Pfizer code](../scripts/pfizer_mi_followup.py) counts prior or ongoing medical history terms, including coded obesity. The [denominator script](../scripts/mi_followup.py) applies the corresponding definitions to each population. Risk definitions differ between trials. Missing history and unrecorded conditions cannot be treated as evidence of good health. Age is measured at entry. The dashboard supplies separate margins, without a join key for age, sex, diagnosis, timing or clinical outcomes.

## FDA request 45

The [January 13 request](https://phmpt.org/wp-content/uploads/2025/05/84_BLA-125752-0_01-13-2022_Telecon_Information-Reques.pdf) asked about chest pain, chest discomfort and myocardial infarction after either blinded injection. The [three-page response](https://drive.google.com/file/d/1reEXkp1EocY1Wmcm6a-HtOqL4Wtcznua/view) contains 19 event rows. The [extraction](../scripts/mi_narratives.py) preserves duplicates and compares the multiset of arm, preferred term, dose and one-based onset day. It matches all 19 records within days 0–27 from dose one. Applying the same interval from the latest dose returns 48 records and agrees with the sponsor’s 28-day flag. The 29 additional records are 14 vaccine and 15 placebo events in 13 people per arm. Four were assessed related, all chest pain or discomfort after active vaccination. Two are serious MIs on vaccine and neither was assessed related. The separately coded acute MI term was outside the request. Including it adds two more vaccine cases after dose 2 and a placebo case after dose 1. The [FDA’s final review, page 76](https://www.fda.gov/media/156342/download#page=76) reports five vs two for both doses combined.

The matching first-dose window suggests an explanation to investigate. The available table does not reveal the original filter, whether the sender subsequently supplied a correction, or anyone’s intent. An incomplete reply is not evidence that these records were missing from the broader analysis.

## Reproduction

From the research directory, use the [existing trial audit setup](HEART_ATTACKS.md) and an access-restricted input directory. The scripts document source filenames, expected checksums and layout. The [Moderna](../data/trial-integrity/moderna_mi_followup.json) and [Pfizer](../data/trial-integrity/pfizer_mi_followup.json) outputs include references. The individual form set is verified as a single digest. Participant-level files, form links and crosswalks are deliberately excluded.

```sh
python -m scripts.mi_followup "$INPUT" > data/trial-integrity/mi_followup.json
python -m scripts.moderna_mi_followup "$INPUT" > data/trial-integrity/moderna_mi_followup.json
python -m scripts.pfizer_mi_followup "$INPUT" > data/trial-integrity/pfizer_mi_followup.json
python -m unittest discover -s tests -p 'test*mi*.py'
```

The public build reads only aggregate JSON. Verify new releases against the fixed counts and review both attribution text and disclosure risk before replacing outputs. The paper library accepts evidence suggestions and does not run this analysis.
