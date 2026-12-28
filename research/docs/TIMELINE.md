# Historical analysis

**Timeline** reconstructs the public record for a selected research question through the end of one calendar day, starting in December 2019. It includes a curated sample of trial evidence, editorial notices, FDA communications and WHO decisions. Research and policy can address different populations, interventions or endpoints. A link to a question provides context. Check the original references before asserting what an institution considered.

## Review a decision in its original context

1. Open a question from the review desk or Synthesis. The default cutoff is the latest dated event for the question. Changing questions keeps the chosen date. Use the date field, slider or arrows to move between dates. The slider initially fits the events. **Full date range** extends it to today.
2. Select an entry in **Public record** to jump to its public date. Use **Institutional statement** to inspect a different statement at the same cutoff. **View at issue** returns to the statement date. A calendar day alone cannot establish the sequence of events on that day.
3. Inspect **Source and date evidence** for each record. Compare the public release date, the analysis cutoff, denominators, design, endpoint role, measure and interval type. Today’s destination may display a revised edition. The saved JSON captures structured evidence and references. It does not preserve the bytes of external sites.
4. Use **Appraise statement** to document evidence fit and strength. Cite the available records, explain the reasoning and enter the strongest counterpoint. Select insufficient evidence or different scope when the material cannot answer the question. The absence of reports in this sample cannot establish that no studies existed.
5. Under **Later changes**, select **Compare with later research** to keep the selected statement and move the cutoff to the latest research release. Review again. **Review history** keeps both judgments with the corresponding dates. A later finding cannot establish what an earlier decision maker knew.

## Reproducible examples

| Cutoff and question | What to check |
| --- | --- |
| [15 June 2020 · hospital mortality](http://127.0.0.1:3000/?view=timeline&claim=hcq-mortality&as_of=2020-06-15) | Compare the [FDA announcement](https://www.fda.gov/news-events/press-announcements/coronavirus-covid-19-update-daily-roundup-june-15-2020) with the [preliminary RECOVERY statement](https://www.recoverytrial.net/files/hcq-recovery-statement-050620-final-002.pdf). The trial announcement supplies early information. The July preprint and October journal version belong under later changes. |
| [3 June 2020 · registry mortality](http://127.0.0.1:3000/?view=timeline&claim=registry-mortality&as_of=2020-06-03) | An [expression of concern](https://pmc.ncbi.nlm.nih.gov/articles/PMC7269709/pdf/#page=2) was already public. Advance to June 4. The [journal’s retraction PDF](https://pmc.ncbi.nlm.nih.gov/articles/PMC7274594/pdf/#page=4) dates online publication a day before the PubMed entry used on the review desk. |
| [15 May 2024 · sustained recovery](http://127.0.0.1:3000/?view=timeline&claim=ivermectin-recovery&as_of=2024-05-15) | Advance one day to the [JAMA correction](https://jamanetwork.com/journals/jama/fullarticle/2818993). The analyzed population changes from 1,206 to 1,432. The preprint, original report and correction still describe a single study. |

## Add records from the library

A reviewer-entered synthesis question also appears in Timeline. The library capture date, a PubMed issue date or a partial date cannot establish when those exact counts became public. Use **Verify release date** to enter a dated source, location and reviewer after checking that edition against the extraction. The record pins the source fingerprint. A changed or blocked source falls outside the current reconstruction pending fresh review. The date attestation is immutable for that source and question. A corrected extraction needs a new reviewed question.

Use **Add statement** to record a public source, date, issuer, type, scope and paraphrase. A trial pause is a research decision. A regulatory authorization and a treatment recommendation answer different questions. To extend a series, choose the last statement, the same institution, a later release date and at least one common research question. The source URL is a reference. The server does not retrieve the page or confirm the reviewer’s account. All users of this instance can read the entries. Omit private information.

## Selection and evidence strength

- [Public release dates](../data/releases.json), [early reports](../data/early-reports.json), [announcements](../data/announcements.json), [editorial events](../data/concerns.json) and [institutional statements](../data/statements.json) each carry source locations. Research communications remain separate from report counts. The Gautret withdrawal uses the [standalone notice](https://pubmed.ncbi.nlm.nih.gov/39730229/) date. The first date an earlier warning appeared on the article page is uncertain.
- A study contributes at most one unambiguous report or preprint. Replaced editions and retracted reports remain inspectable. A correction notice without a usable replacement suspends the original. Editorial concerns and minor errata remain visible for review. The participant total uses the analyzed denominators of the available structured results. Some historical publications have no extracted result.
- Appraisals are retrospective judgments for the specific statement, outcome and cutoff. They begin unassessed. They do not inherit a current synthesis grade or represent a formal GRADE process. See the [scientific charter](SCIENTIFIC_CHARTER.md).
- A saved snapshot covers releases and statements public through the cutoff. Later additions dated on or before that cutoff can change the reconstruction. The original stays readable and cannot receive new appraisals after the underlying record changes. An addition dated after the cutoff leaves the historical digest unchanged.

## Offline use

Run from the research directory. Set `export LENS_DATA_DIR="$(mktemp -d)"` in a fresh shell to try these commands with an isolated archive.

```sh
npm run timeline -- view hcq-mortality --as-of 2020-06-15
python3 -m lens.timeline save ivermectin-recovery --as-of 2024-05-15
python3 -m lens.timeline view ivermectin-recovery --uid DIGEST
```

Replace `DIGEST` with the full returned UID. For a downloaded file, verify the SHA-256 over the canonical report. Appraisals accompany the report separately and can grow over time.

```python
import json
from pathlib import Path
from lens.synthesis import digest

payload = json.loads(Path("snapshot.json").read_text(encoding="utf-8"))
assert digest(payload["report"]) == payload["uid"]
```
