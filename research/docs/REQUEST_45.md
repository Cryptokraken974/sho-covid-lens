# FDA request 45 and the 29 absent event rows

[Interactive audit](https://djsho.eu/covid19/request-45/) · [Aggregate counts](https://djsho.eu/covid19/request-45/counts.csv) · [Earlier heart attack analysis](MI_FOLLOWUP.md)

**What is established.** The released January 2022 reply lists every qualifying dose-one event and omits every qualifying dose-two event in both arms. The full study report already included both doses. The public record does not establish why this particular table was incomplete, whether anyone noticed that defect, or whether the sponsor supplied a correction through another channel.

## Reconstruct the request

The [FDA question, pp. 1–2](https://phmpt.org/wp-content/uploads/2025/05/84_BLA-125752-0_01-13-2022_Telecon_Information-Reques.pdf) dated 13 January 2022 covered both arms of blinded P301 Part A. It specified the three MedDRA preferred terms below within 28 days of any injection, grouped by dose and sorted by onset day. FDA requested an amendment by 10 a.m. Eastern on 14 January. The [cover of sequence 0046](https://drive.google.com/file/d/1IdOxJgT78b_TlH02wYm7xqdRqxaFO1i-/view) bears the latter date. The [released response](https://drive.google.com/file/d/1reEXkp1EocY1Wmcm6a-HtOqL4Wtcznua/view) uses the date of the question. These dates do not establish the time of receipt.

| Event rows | Dose 1 vaccine | Dose 1 placebo | Dose 2 vaccine | Dose 2 placebo |
| --- | ---: | ---: | ---: | ---: |
| Chest pain | 6 | 3 | 4 | 3 |
| Chest discomfort | 4 | 4 | 8 | 12 |
| Myocardial infarction | 1 | 1 | 2 | 0 |
| All rows | 11 | 8 | 14 | 15 |
| Distinct people | 11 | 7 | 13 | 13 |

In [the reconstruction](../scripts/moderna_ir45.py), follow randomized participants from first injection to the earlier of the Part A endpoint and 26 March 2021 inclusive. Link raw and analysis adverse events on participant and sequence. Compare the 95 blinded events for these preferred terms before applying the 28-day window. Assigned and received treatments agree for every included event. Count calendar days 0–27 from the latest injection and independently verify the sponsor's one-based relative day and 28-day flag. Use completed 24-hour periods where times are present and dates otherwise. One onset day shifts by one day, with no change in inclusion. For the four injection-date events, three recorded times follow injection and one record lacks a time. Including elapsed day 28 gives 50 rows. Dropping day zero and counting days 1–28 gives 46.

Match each submitted row on arm, sex, enrollment age, term, dose and sponsor onset day. All 19 combinations are unique. Also compare seriousness, investigator attribution, text severity including blanks and the first outcome word. The match does not verify risk-factor prose or every outcome qualifier. Preserve repeats. All 48 match in the S3 and S27 event files without relying on stable sequence numbers between releases. A more limited match by participant, term and onset in the EUA files recovers 14 of the absent 29 in S80 and 18 in S5. Those are overlapping versions of one trial. [Release references, counts and checksums](../data/trial-integrity/moderna_ir45.json)

The 29 additional records concern 26 people, all distinct from those in the reply. The two serious events were hospitalized heart attacks, one life-threatening. Investigators assessed both as unrelated and four other events as related. Those four were chest pain or discomfort in three vaccine recipients and all four resolved. Among all 29, one per arm was unresolved at the cutoff and none was recorded as fatal. The wider heart attack analysis includes **acute myocardial infarction**, a different code that adds two more dose-two vaccine cases. This audit tests completeness, not causation or comparative risk.

## Which explanations fit?

- Two of twelve checks give precisely the same 19 event keys as the reply. Restricting to study days 1–28 (`ASTDY`) gives the same result as selecting only first-dose events within 28 days. Counting from the most recent injection (`MRDSTDY`) restores dose two. Submitted events began on study days 2–26 and absent events on days 29–56. The table cannot distinguish the two filters or rule out a missing output block. No generating code was located.
- Any single onset cutoff retaining all 19 also retains at least 23 of the absent events. This does not resolve entry dates. Deduplicating people, shifting the day boundary, limiting to per-protocol participants, or selecting only serious or attended events all fail. The [filter results](../data/trial-integrity/moderna_ir45.json) give dose totals and exact-set comparisons.
- Sorting by participant code within arm and then by event sequence matches all 19 positions. Onset day goes backwards four times in the vaccine arm and three in placebo. This differs from the requested order.
- In the submitted table both heart attacks and one placebo chest pain have blank grades, confirmed on the page images. All three are serious Grade 4 events. The [data dictionary](https://fdahhs.ent.box.com/s/3psctdrfhsuz9cmyzufi57z78faps9d9/file/2204343196732) provides text severity labels for Grades 1–3. The text field `AESEV` reproduces the 16 labels and three blanks. Numeric grade `AETOXGR` and analysis grade `ASEV` recover the missing values. Seriousness has its own field. This pattern cannot establish how the table was generated or the sponsor's intent.

## What the FDA reviewed

[Moderna's 5 August 2021 report](https://drive.google.com/file/d/1HxYlwRHJ784CvvV-gYjHfkoYaW9LE1Th/view), Table 14.3.1.8.1.1 on PDF pages 2994 and 3015, matches all six reconstructed **participant** counts across both doses. Vaccine versus placebo counts are 10 vs 5 for chest pain, 12 vs 14 for discomfort and 3 vs 1 for the exact infarction term. The [28 January FDA clinical review, p. 76](https://www.fda.gov/media/156342/download#page=76) gives the chest pain counts and 5 vs 2 across both infarction terms. That page gives no separate discomfort count.

One first-week chest pain event uniquely matches the related case in the review. The event file gives three elapsed days, the sponsor describes day 4 counting injection as day 1 and a day 5 emergency visit (PDF pp. 293 and 333). [FDA p. 84](https://www.fda.gov/media/156342/download#page=84) describes the visit without an ECG or troponin test and later pericarditis with effusion. The reviewer's possible relationship assessment concerns the later serious event. This supports awareness of an absent case. It does not show that the FDA compared this table against all underlying records.

The [correspondence search](../scripts/ir45_correspondence.py) scanned 3,295 member names across 24 archives. It checked 45 indexed FDA records dated 13 January through 25 March 2022, all 44 indexed sponsor files in available sequences 46–57 and two final FDA documents. The 91 files include 83 PDFs (13,757 pages) and eight Word files, with the clinical review checked separately. Only one named reply was located. Requests 46–49 concerned lot release, fatigue and joint pain, injection-site reactions and labeling. The [periodic safety report](https://drive.google.com/file/d/19w1nkCtjC4hhl2Bf_suHsiS_NrcPk9W8/view) yielded no replacement. See the [search coverage, references and limitations](../data/trial-integrity/ir45_correspondence.json) for text matching, supplementary OCR and filename-only sources.

No explicit FDA acknowledgement, demand for a correction or corrected table was identified in these files. Sequences 54 and 56 were absent from the index. Their contents are unknown. This search cannot resolve private communications, redactions or text extraction gaps. The original program, an amendment transmitting the missing table or an FDA reconciliation memo would materially change this assessment.

## Other trials

Neither comparison yielded an equivalent request-and-reply pair.

- **Pfizer C4591001.** The [S1 listing, Appendix 16.2.7.4.1](https://icandecide.org/wp-content/uploads/2022/07/125742_S1_M5_5351_c4591001-interim-mth6-adverse-events.zip) matches all 34 qualifying events in 33 people, including all 14 after dose two (7 per arm). With the shorter dosing interval, the first 28 study days would retain five of those 14. The [Pfizer audit](../data/trial-integrity/pfizer_ir45.json) also checks distinct reporting windows, an FDA response on a different question and 169 correspondence PDFs.
- **AstraZeneca D8110C00001.** The [sponsor](https://www.astrazenecaclinicaltrials.com/study/D8110C00001/) and registry show 21 vs 12 serious event rows under these terms across the final reporting window. Public totals lack individual dose and onset dates. The [six-month appendix, p. 7](https://pmc-oa-opendata.s3.amazonaws.com/PMC9479753.1/jci-132-160565-s149.pdf#page=7) includes 50 vs 18 people with serious events of any kind after dose two. A separate [primary Table S2](https://pmc-oa-opendata.s3.amazonaws.com/PMC8522798.1/NEJMoa2105290_appendix.pdf#page=32) gives 6,047 placebo events against 5,984 nonserious plus 59 serious. The difference of four depends on common windows and disjoint categories. It cannot be assigned to dose two or these diagnoses. [AstraZeneca checks and sources](../data/trial-integrity/az_ir45.json)

## Reproduction

From the research directory, use Python 3.11+ with the [clinical dependencies](../requirements-numbers-clinical.txt), Poppler, zstd, curl and Info-ZIP with Deflate64. Set INPUT to an owner-only directory outside the checkout. Use the [prior P301 and Pfizer inputs](MI_FOLLOWUP.md) and [file manifest](../data/trial-integrity/files.json). Include P301 S3 AE, ADAE, ADSL and EX, the S27, S5 and S80 event transports, the Part A report and the three-page reply. Store the FDA clinical review and P301 S3 analysis dictionary under `ir45-checks/clinical.pdf` and `ir45-checks/define.xml`. For [Pfizer](../scripts/pfizer_ir45.py), include the S1 safety files, `pfizer-verification/listing.pdf` and the referenced correspondence and table files under `pfizer-ir45/`. Keep file permissions owner-only.

```sh
umask 077
python -m scripts.moderna_ir45 "$INPUT" > "$INPUT/moderna_ir45.json"
python -m scripts.pfizer_ir45 "$INPUT" > "$INPUT/pfizer_ir45.json"
python -m scripts.ir45_correspondence "$INPUT/letters" --fetch > "$INPUT/ir45_correspondence.json"
python -m scripts.az_ir45 "$INPUT/az" --download > "$INPUT/az_ir45.json"
for report in moderna_ir45 pfizer_ir45 ir45_correspondence az_ir45
do
  cmp "$INPUT/$report.json" "data/trial-integrity/$report.json"
done
python -m unittest discover -s tests -p 'test*ir45*.py'
```

Omit download flags for populated source directories. The automated document search uses embedded text and Word XML. Supplemental image and OCR checks are described in the correspondence report. The tests use public outputs and synthetic examples. The site reads aggregate files only and cannot start these checks.
