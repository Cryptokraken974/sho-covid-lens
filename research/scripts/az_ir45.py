"""Audit both AZD1222 dose windows and compare the closest located regulator request.

Run python -m scripts.az_ir45 PRIVATE_DIRECTORY --download from research.
Omit --download to rerun offline. Requires Python 3.11+ and pdftotext.
Only source-level summaries and independent aggregate margins go to stdout.
"""

import argparse
import html
import json
import re
import subprocess
import urllib.request
from pathlib import Path

from scripts.az_assessments import EU, ORDER
from scripts.az_day0 import ID, REG, SOURCES, url
from scripts.az_mi import SYNOPSIS, registry_terms
from scripts.az_registry import digest, require

SPONSOR = "https://www.astrazenecaclinicaltrials.com/study/D8110C00001/"
FINAL = "https://s3.amazonaws.com/ctr-med-7111/D8110C00001/a07258a5-fe26-409c-a940-ae25552c538b/44e3c9e9-d07f-47aa-bec0-47fc4740e97d/AZD1222_US_Final_CSR_Redacted_Synopsis_Approved_formatted_as_PDF_A_and_protocol_combined-v2.pdf"
EMA = "https://www.ema.europa.eu/en/documents/covid-19-vaccine-safety-update/vaxzevria-periodic-safety-update-report-assessment-29-december-2021-28-june-2022_en.pdf"
FDA = "https://phmpt.org/wp-content/uploads/2025/05/84_BLA-125752-0_01-13-2022_Telecon_Information-Reques.pdf"
TERMS = ["Myocardial infarction", "Chest pain", "Chest discomfort"]
FILES = {
    **{
        k: SOURCES[k]
        for k in (ID + ".json", "az-us-sap.pdf", "jci149.pdf", "az-supplement.pdf")
    },
    "sponsor.html": SPONSOR,
    "eu.html": EU,
    "csr.pdf": SYNOPSIS.split("#")[0],
    "final.pdf": FINAL,
    "ema6.pdf": EMA,
}
LINKS = [
    ("FDA’s reference request to Moderna · 13 January 2022", FDA),
    ("AstraZeneca · study results, D8110C00001", SPONSOR),
    ("ClinicalTrials.gov · safety outcome 2 and serious adverse events", REG),
    ("EU results · primary safety outcome and event terms", EU),
    ("AstraZeneca statistical analysis plan · §18.1.1", url("az-us-sap", 68)),
    ("AstraZeneca primary study report · safety, p. 16", SYNOPSIS),
    ("AstraZeneca final study report · synopsis, p. 17", FINAL + "#page=17"),
    ("Primary analysis · Tables S2–S4, PDF pp. 32–34", url("az-supplement", 32)),
    ("Six-month report · Tables 3, 4 and 6, pp. 7–10", url("jci149", 7)),
    ("EMA PRAC · request LEG 103, §2.3.32", EMA + "#page=92"),
    ("EMA PRAC · assessment and conclusion", EMA + "#page=99"),
    ("AstraZeneca · appended benefit-risk evaluation, §15.2.11", EMA + "#page=448"),
    (
        "EMA · Vaxzevria regulatory history",
        "https://www.ema.europa.eu/en/medicines/human/EPAR/vaxzevria",
    ),
    (
        "MHRA · Vaxzevria regulatory documents",
        "https://www.gov.uk/government/publications/regulatory-approval-of-covid-19-vaccine-astrazeneca",
    ),
    (
        "FDA · CBER public records",
        "https://www.fda.gov/about-fda/center-biologics-evaluation-and-research-cber/biologics-electronic-reading-room-efoia",
    ),
]


def pages(path, start, end):
    raw = subprocess.check_output(
        ["pdftotext", "-layout", "-f", str(start), "-l", str(end), str(path), "-"]
    )
    return {
        start + i: " ".join(t.split())
        for i, t in enumerate(raw.decode().split("\f"))
        if t.strip()
    }


def dose_counts(first, second, either):
    """Participant overlap follows from the reported union. Event rows cannot be deduplicated this way."""
    require(
        len(first) == len(second) == len(either) == 2
        and all(
            0 <= max(a, b) <= u <= a + b
            for a, b, u in zip(first, second, either, strict=True)
        ),
        "Review either-dose totals",
    )
    return {
        "dose1": first,
        "dose2": second,
        "either": either,
        "first_only": [u - b for u, b in zip(either, second, strict=True)],
        "second_only": [u - a for u, a in zip(either, first, strict=True)],
        "both": [a + b - u for a, b, u in zip(first, second, either, strict=True)],
    }


def sponsor_array(source, name, stop=None):
    """The public study page embeds its displayed tables in escaped JSON."""
    token = '"' + name + '":'
    offset = source.rindex(token, 0, stop) + len(token)
    return json.JSONDecoder().raw_decode(source[offset:])[0]


def primary(root, results, eu, sponsor):
    outcome = results["outcomeMeasuresModule"]["outcomeMeasures"][1]
    require(
        "Post Each Dose" in outcome["title"]
        and "28 days post second dose" in outcome["timeFrame"],
        "Outcome scope",
    )
    require([g["title"] for g in outcome["groups"]] == ORDER, "Outcome order")
    ids = [g["id"] for g in outcome["groups"]]
    classes = sponsor_array(
        sponsor, "MeasureCategories", sponsor.index('"Title":"After first dose"')
    )
    ns, counts = [], []
    for label, us, az in zip(
        ["After first dose", "After second dose", "After any dose"],
        outcome["classes"],
        classes,
        strict=True,
    ):
        require(us["title"] == az["Title"] == label, "Dose rows")
        measurements = us["categories"][0]["measurements"]
        denom = us["denoms"][0]["counts"]
        require(
            all([r["groupId"] for r in rows] == ids for rows in [measurements, denom]),
            "US groups",
        )
        n = [int(r["value"]) for r in denom]
        y = [int(r["value"]) for r in measurements]
        cells = az["ReportedValues"]
        require(
            [c["ReportingGroup"]["Title"] for c in cells] == ORDER
            and [int(c["SubjectsAnalyzed"]) for c in cells] == n
            and [int(c["ReportedEntries"][0]["ParameterValue"]) for c in cells] == y,
            "Sponsor dose values",
        )
        require(f"{label} (n= {n[0]}, {n[1]}) {y[0]} {y[1]}" in eu, "EU dose row")
        ns.append(n)
        counts.append(y)
    require(
        ns[0] == ns[2] == [21587, 10792] and ns[1] == [20773, 9947],
        "Primary denominators",
    )
    pct = [
        [round(100 * y / n, 1) for y, n in zip(row, den, strict=True)]
        for row, den in zip(counts, ns, strict=True)
    ]
    for name, i in [("csr.pdf", 16), ("final.pdf", 17)]:
        text = pages(root / name, i, i)[i].split("Unsolicited Adverse Events")[-1]
        require(
            all(
                x in text
                for x in [
                    f"{pct[0][0]}% of participants with an unsolicited AE",
                    f"{pct[1][0]}% of participants within 28 days of the second dose",
                    f"{pct[2][0]}% of participants in the AZD1222 group and {pct[2][1]}%",
                ]
            ),
            "Review synopsis",
        )
    return {
        "cutoff": "2021-03-05",
        "n1": ns[0],
        "n2": ns[1],
        "any_ae": dose_counts(*counts),
        "pct_by_dose_then_either": pct,
    }


def six_month(root):
    p = pages(root / "jci149.pdf", 7, 10)
    text = p[7].replace(",", "")
    require(
        "within 28 days of first second or either dose" in text
        and "unblinding or receipt of non-study" in text,
        "Six-month windows",
    )
    n = list(map(int, re.findall(r"\(n = (\d+)\)", text)))
    require(n == [21587, 20774, 21587, 10793, 9950, 10793], "Table 3 order")
    rows = {"cutoff": "2021-07-30", "n1": n[::3], "n2": n[1::3]}
    for key, label in [
        ("any_ae", "Any AE"),
        ("serious", "Any SAE"),
        ("related_serious", "Any SAE related to trial intervention"),
        ("fatal", "Any AE with outcome of death"),
        ("medically_attended", "Any MAAE"),
        ("special_interest", "Any AESI"),
    ]:
        match = re.search(label + r" " + r"(\d+)(?: \(<?[\d.]+\))? " * 6, text)
        require(match, "Missing Table 3 row")
        data = list(map(int, match.groups()))
        rows[key] = dose_counts(data[::3], data[1::3], data[2::3])
    require(
        "incidence of ≥1%" in p[8] and not any(t in p[8] for t in TERMS),
        "Table 4 threshold",
    )
    require(
        "Table 6. Related MAAEs" in p[10] and "Chest pain 0 0 1 (<0.1)" in p[10],
        "Related medical visits",
    )
    rows["term_display_threshold_pct"] = 1
    rows["related_medically_attended_chest_pain_entire_followup"] = [0, 1]
    return rows


def event_check(root, primary_people):
    p = pages(root / "az-supplement.pdf", 32, 34)
    table = p[32].replace(",", "")
    require(
        "Table S2" in table
        and "No. events" in table
        and "28 Days of Any Dose" in table
        and "reported through trial completion or withdrawal" in table,
        "Table S2",
    )
    result = {}
    for key, label in [
        ("all", "Any AE"),
        ("nonserious", "Any non-serious AE"),
        ("serious", "Any SAE"),
    ]:
        m = re.search(label + r" (\d+) \([\d.]+\) (\d+) (\d+) \([\d.]+\) (\d+)", table)
        require(m, "Table S2 counts")
        v, ev, pb, ep = map(int, m.groups())
        result[key] = {"people": [v, pb], "events": [ev, ep]}
    require(result["all"]["people"] == primary_people, "Primary participant totals")
    result["unreconciled_events"] = [
        a - b - c
        for a, b, c in zip(
            *(result[k]["events"] for k in ["all", "nonserious", "serious"]),
            strict=True,
        )
    ]
    require(
        "Table S4. Related Unsolicited MAAEs" in p[34]
        and "Chest pain 0 0 1 (<0.1) 1" in p[34],
        "Medical visit term",
    )
    result["related_medically_attended_chest_pain"] = [0, 1]
    return result


def compare_terms(module, eu, sponsor):
    require(
        [g["title"] for g in module["eventGroups"]] == ORDER
        and str(module["frequencyThreshold"]) == "5",
        "Safety scope",
    )
    require(
        "double-blind period only" in module["description"]
        and "760 days" in module["timeFrame"],
        "Registry labelling",
    )
    terms = registry_terms(module, eu, [21587, 10793])
    for name, key in [
        ("SeriousAdverseEvents", "seriousEvents"),
        ("FrequentAdverseEvents", "otherEvents"),
    ]:
        rows = sponsor_array(sponsor, name)
        indexed = {r["Term"]: r["AdverseEventStats"] for r in rows}
        require(len(indexed) == len(rows) == len(module[key]), "Sponsor terms")
        for record in module[key]:
            cells = indexed[record["term"]]
            require(
                [v["InterventionGroup"]["Title"] for v in cells] == ORDER,
                "Sponsor AE groups",
            )
            for field, us in [
                ("NumSubjectsAffected", "numAffected"),
                ("NumEvents", "numEvents"),
                ("NumSubjects", "numAtRisk"),
            ]:
                require(
                    [int(v[field]) for v in cells] == [r[us] for r in record["stats"]],
                    "Sponsor and US registry disagree",
                )
    require(not set(TERMS) & set(indexed), "Inspect nonserious term counts")
    selected = [terms[term] for term in TERMS]
    return {
        "terms": selected,
        "exact_events": [sum(row["events"][i] for row in selected) for i in [0, 1]],
        "separate_acute_mi": terms["Acute myocardial infarction"],
        "exact_dose1": None,
        "exact_dose2": None,
        "verified_serious_terms": len(terms),
        "verified_nonserious_terms": len(indexed),
        "all_serious_people": [g["seriousNumAffected"] for g in module["eventGroups"]],
        "n_final": [g["seriousNumAtRisk"] for g in module["eventGroups"]],
    }


def regulator(root):
    sap = pages(root / "az-us-sap.pdf", 67, 68)
    require(
        "1-28 days post any dose" in sap[67]
        and "within 28 days of each dose will be summarized by SOC and PT" in sap[68]
        and "broken down further by post each dose" in sap[68],
        "Safety plan",
    )
    p = pages(root / "ema6.pdf", 92, 99)
    report = pages(root / "ema6.pdf", 447, 451)
    require(
        all(
            t in p[92]
            for t in (
                "LEG 103",
                "PRAC requested",
                "age/gender stratified",
                "UK and EEA",
            )
        )
        and "Six studies assessed" in p[98]
        and "did not find evidence of a new or emerging signal" in p[99],
        "PRAC request",
    )
    require(
        "Appendix 9" in report[447]
        and all(
            t in report[448]
            for t in (
                "Coronary Artery Disease including Myocardial Infarction",
                "Females aged 1 8-29 years in the UK",
                "risk windows 21 and 28 days",
                "unknown time to onset",
                "not significant",
            )
        )
        and "spontaneously reported" in report[449],
        "Appended manufacturer review",
    )
    return {
        "procedure": "EMA PRAC PAM LEG 103",
        "request": "Review published epidemiology and compare observed reports with expected events by age and sex using UK and EEA exposure data.",
        "reply": "The appended sponsor analysis examined coronary artery disease including MI. Reports exceeded expectations for UK women aged 18–29 at 21 and 28 days only when cases with unknown onset were included. The sponsor described small numbers and a statistically nonsignificant difference.",
        "assessment": "PRAC reported no new safety signal from that analysis. The postmarketing comparison used spontaneous reports. It cannot resolve the trial-dose question.",
        "gap": "The published assessment includes the sponsor’s discussion. We could not locate its referenced Appendix 9 tables to recompute the comparison.",
    }


def build(root):
    results = json.loads((root / (ID + ".json")).read_text())["resultsSection"]
    eu = " ".join(
        html.unescape(re.sub("<[^>]*>", " ", (root / "eu.html").read_text())).split()
    )
    sponsor = (root / "sponsor.html").read_text().replace(r"\"", '"')
    first = primary(root, results, eu, sponsor)
    later = six_month(root)
    table = event_check(root, first["any_ae"]["either"])
    exact = compare_terms(results["adverseEventsModule"], eu, sponsor)
    require(
        first["any_ae"]["second_only"] == [3035, 1275]
        and later["serious"]["dose2"] == [50, 18]
        and later["serious"]["either"] == [109, 57],
        "Revisit the second dose",
    )
    require(
        table["unreconciled_events"] == [0, 4] and exact["exact_events"] == [21, 12],
        "Review counts",
    )
    return {
        "trial": "D8110C00001",
        "order": ORDER,
        "matching_request_found": False,
        "regulator": regulator(root),
        "primary": first,
        "six_month": later,
        "table_s2": table,
        **exact,
        "findings": [
            "Both dose windows contribute to the published totals. At the primary cutoff, 5,074 vaccine and 1,797 placebo recipients reported an adverse event after dose two. Of these, 3,035 and 1,275 respectively had no event in the first-dose window.",
            "The later blinded table counts 50 and 18 people with a serious event after dose two, bringing the totals after either dose to 109 and 57. These totals rule out a blanket exclusion of dose two in that table.",
            "The final serious-event tables list 21 and 12 records across the three exact requested terms. Their dose and onset days are unavailable. The related medically attended event tables list one placebo recipient with chest pain and none in the vaccine arm. These tables use different selection rules.",
            "A separate check of primary Table S2 leaves four placebo event records unreconciled if serious and nonserious rows partition the total. The printed total is 6,047 and the two rows sum to 6,043. Vaccine rows balance. The table cannot identify those records, their timing or their diagnoses.",
            "We located an EMA request about coronary disease including MI. Its postmarketing analysis answers a different question from the FDA trial listing requested of Moderna.",
        ],
        "methods": [
            "Search public FDA, EMA, MHRA, trial registry and sponsor materials using AZD1222, Vaxzevria, D8110C00001 and the three requested terms. Compare the trial analysis plan with both registries, the sponsor results and study reports, and two published supplements.",
            "For each arm, add the two dose-window participant counts and subtract the count after either dose to recover people represented twice. Subtract the first-dose count from the union to recover those represented only after dose two. Apply this arithmetic separately within each cutoff and category.",
            "Use the published 28-day windows by treatment received. The six-month report censors at unblinding or outside COVID-19 vaccination. Its denominators and cutoff differ from the primary analysis. The difference between snapshots is not a count of late-onset events.",
            "Match all US and EU serious terms by exact name and arm. Verify people, events and denominators against the sponsor’s public results. Count myocardial infarction, chest pain and chest discomfort as separate terms. Keep acute myocardial infarction and other chest diagnoses separate. Summed event rows may include repeated people.",
            "Use event columns for the Table S2 check. A person can experience both serious and nonserious events. The footnote discusses longer collection for serious events, so the exact filters and any unclassified rows need confirmation before attributing the difference.",
        ],
        "limitations": [
            "No matching public request and response for the three exact terms within 28 days of each dose was located. That leaves any term-specific omission unresolved.",
            "The six-month supplement displays individual terms at 1% or more in either group. Final nonserious registry tables use a 5% threshold. An unlisted term has no recoverable count from those tables.",
            "The registry labels the event data double-blind, yet the serious totals match the full-duration publication including follow-up after outside vaccination. The final rows cannot be treated as a blinded 28-day comparison.",
            "Resolving the remaining questions requires the dose-level adverse event listing, onset dates, seriousness flags, censoring rules and any regulator correspondence. No intent or causal effect follows from the reported differences.",
        ],
        "sources": [{"title": title, "url": link} for title, link in LINKS]
        + [
            {"title": "Two-year follow-up · Table 1", "url": url("az-followup", 8)},
            {
                "title": "Two-year supplement · Table S3 (ZIP)",
                "url": SOURCES["az-extra.zip"],
            },
        ],
        "pdf_sha256": {
            k: digest((root / k).read_bytes()) for k in FILES if k.endswith(".pdf")
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    if args.download:
        dest = args.folder.resolve()
        require(
            not dest.is_relative_to(Path(__file__).resolve().parents[2]),
            "Use a directory outside the repository",
        )
        dest.mkdir(exist_ok=True, parents=True, mode=0o700)
        for key, source in FILES.items():
            path = dest / key
            if not path.exists():
                with urllib.request.urlopen(source, timeout=240) as stream:
                    path.write_bytes(stream.read())
    print(json.dumps(build(args.folder), indent=2, ensure_ascii=False))
