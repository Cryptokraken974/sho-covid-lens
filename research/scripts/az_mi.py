"""Reproduce the aggregate D8110C00001 myocardial infarction audit.

python -m scripts.az_mi PUBLIC_DIRECTORY --download
Omit --download to rerun offline. Inputs are the US results record, public PDFs and
supplementary archive from az_registry, plus the EU results page saved as eu.html.
"""

import argparse
import html
import json
import re
import urllib.request
from pathlib import Path

from scripts.az_assessments import EU, ORDER
from scripts.az_day0 import ID, REG, url
from scripts.az_registry import API, REFERENCES, flow_numbers, require, source_files

OUT = Path(__file__).resolve().parents[1] / "data/trial-integrity/az_mi.json"
SOURCES = {**REFERENCES, ID + ".json": API + ID, "eu.html": EU}
SYNOPSIS = "https://s3.amazonaws.com/ctr-med-7111/D8110C00001/a07258a5-fe26-409c-a940-ae25552c538b/7e743468-f278-44fe-9148-a50e0477e4f3/D8110C00001_Clinical_Study_Report_Synopsis_Redacted-v1.pdf#page=16"
MI = re.compile(
    r"\b(?:myocardial\s+infarct(?:ion)?s?|heart attack|STEMI|NSTEMI|MI|AMI)\b", re.IGNORECASE
)


def pairsum(rows, key):
    return [sum(r[key][i] for r in rows) for i in [0, 1]]


def boundaries(terms, key):
    return [
        [max(t[key][i] for t in terms), sum(t[key][i] for t in terms)] for i in [0, 1]
    ]


def risk(n, bounds):
    require(
        len(n) == len(bounds) == 2
        and all(
            0 <= lo <= hi <= d and d > 0 for (lo, hi), d in zip(bounds, n, strict=True)
        ),
        "Review person bounds",
    )
    v, p = [[100000 * k / d for k in b] for b, d in zip(bounds, n, strict=True)]
    return {
        "people_bounds": bounds,
        "risk_bounds_per_100k": [[round(x, 2) for x in b] for b in (v, p)],
        "rr_bounds": [
            round(v[0] / p[1], 3) if p[1] else None,
            round(v[1] / p[0], 3) if p[0] else None,
        ],
    }


def registry_terms(module, eu, n):
    """EU prints placebo first. Match each term by name and reverse all arm pairs."""
    require(
        "Serious adverse events Placebo AZD1222 Total subjects affected" in eu,
        "EU arm labels",
    )
    section = eu.split("Total subjects affected by serious adverse events")[1].split(
        "Non-serious adverse events"
    )[0]
    us = {i["term"]: i for i in module["seriousEvents"]}
    require(
        len(us) == len(module["seriousEvents"]) == 732,
        "Check dictionary version or duplicate terms",
    )
    names = "|".join(sorted(map(re.escape, us), key=len, reverse=True))
    pattern = (
        r"("
        + names
        + r") subjects affected / exposed (\d+) / (\d+) \([^)]+\) (\d+) / (\d+) \([^)]+\) "
        r"occurrences causally related to treatment / all (\d+) / (\d+) (\d+) / (\d+) "
        r"deaths causally related to treatment / all (\d+) / (\d+) (\d+) / (\d+)"
    )
    ids = [g["id"] for g in module["eventGroups"]]
    result = {}
    for name, *digits in re.findall(pattern, section):
        people_p, np, people_v, nv, rp, ep, rv, ev, fp, dp, fv, dv = map(int, digits)
        rows = {r["groupId"]: r for r in us[name]["stats"]}
        require(
            name not in result and set(rows) == set(ids) and [nv, np] == n,
            "Check matched arm pairs",
        )
        for field, values in [
            ("numAffected", [people_v, people_p]),
            ("numEvents", [ev, ep]),
            ("numAtRisk", n),
        ]:
            require(
                [rows[g][field] for g in ids] == values, "US and EU disagree on " + name
            )
        require(
            0 <= fv <= dv <= people_v <= ev
            and 0 <= fp <= dp <= people_p <= ep
            and rv <= ev
            and rp <= ep,
            "Check death or event counts",
        )
        result[name] = {
            "term": name,
            "people": [people_v, people_p],
            "events": [ev, ep],
            "deaths": [dv, dp],
            "related": [rv, rp],
            "related_deaths": [fv, fp],
            "per_100k": [
                round(people_v * 100000 / nv, 2),
                round(people_p * 100000 / np, 2),
            ],
        }
    require(result.keys() == us.keys(), "Unmatched registry terms")
    return result


def primary_check(pages):
    fatal, related = pages["az-supplement"][31:33]
    require(
        "Any AE with outcome of death, entire 7 (<0.1) 7 7 (<0.1) 9" in fatal
        and "(N=21,587) (N=10,792)" in fatal
        and "Table S3. Related Unsolicited SAEs" in related
        and not MI.search(related),
        "Recheck Tables S2–S3",
    )
    v, p = fatal.split("AEs with an outcome of death in the AZD1222 group were ")[
        1
    ].split("AEs with an outcome of death in the placebo group were ")
    notes = [v, p.split("AE, adverse event")[0]]
    counts = [sum(map(int, re.findall(r"\(n=(\d+)\)", text))) for text in notes]
    require(
        counts == [7, 9]
        and all(
            "death (unspecified) (n=1)" in text and not MI.search(text)
            for text in notes
        )
        and "cardiac arrest (n=1)" in p
        and "cardiac arrest" not in v,
        "Recheck fatal diagnoses",
    )
    require(
        "Primary analysis (DCO March 5, 2021)" in pages["az-six-months"][3],
        "Check primary cutoff",
    )
    return {
        "cutoff": "2021-03-05",
        "n": [21587, 10792],
        "deaths": [7, 7],
        "fatal_event_records": counts,
        "explicit_fatal_mi_terms": [0, 0],
        "related_serious_mi_terms": [0, 0],
        "unspecified_deaths": [1, 1],
        "cardiac_arrest": [0, 1],
        "all_serious_mi": None,
        "note": "No listed fatal event explicitly names MI at the primary blinded cutoff. One death in each arm was unspecified. A placebo cardiac arrest does not identify its cause. Table S3 lists only events judged treatment-related.",
    }


def followup(pages, totals):
    az = pages["az-followup"][7]
    placebo = pages["az-extra"][9]
    require(
        "1039 (4.8) 1492/0.03" in az
        and "467 (4.3) 629 / 0.03" in placebo
        and totals["people"] == [1039, 467]
        and totals["events"] == [1492, 629],
        "Recheck full duration SAE totals",
    )
    require(
        "621 (2.9) 870/0.03 456 (3.1) 622/0.03" in az
        and "136 (1.3) 180 / 0.03 339 (3.7) 449 / 0.03" in placebo
        and "related SAEs were myocardial infarction" in pages["az-followup"][6],
        "Recheck external vaccination split",
    )
    require(
        "714.0 (1, 864) 710.0 (1, 839)" in pages["az-extra"][3]
        and "328.0 (1, 848) 100.0 (1, 789)" in pages["az-extra"][3],
        "Review Table S1",
    )
    return {
        "whole_median_days": [714, 710],
        "before_outside_vaccine_median_days": [328, 100],
        "all_sae": totals,
        "before_outside_vaccine_sae_events": [870, 180],
        "after_outside_vaccine_sae_events": [622, 449],
        "note": "Median days are measured from dose 1. Censoring at outside vaccination differs from censoring at unblinding. No compatible MI person-time by arm or dose is established.",
    }


def build(folder):
    _, pages = source_files(folder)
    data = json.loads((folder / (ID + ".json")).read_text())
    results = data["resultsSection"]
    status = data["protocolSection"]["statusModule"]
    module = results["adverseEventsModule"]
    groups = module["eventGroups"]
    require(
        [g["title"] for g in groups] == ORDER
        and str(module["frequencyThreshold"]) == "5"
        and "double-blind period only" in module["description"]
        and "760 days" in module["timeFrame"],
        "Check US window and reporting threshold",
    )
    eu = " ".join(
        html.unescape(re.sub("<[^>]*>", " ", (folder / "eu.html").read_text())).split()
    )
    require(
        "double-blind period only" in eu
        and "Date of interim/final analysis 21 Mar 2023" in eu
        and status["completionDateStruct"]["date"] == "2023-02-10",
        "Review registry dates",
    )
    n = [g["seriousNumAtRisk"] for g in groups]
    assigned = flow_numbers(
        results["participantFlowModule"]["periods"][0],
        "milestones",
        "Participants Who Received First Dose",
    )
    require(
        n == [21587, 10793]
        and assigned == [21583, 10797]
        and "Four participants randomized to the placebo arm received AZD1222"
        in pages["az-six-months"][3],
        "Check crossover",
    )
    all_terms = registry_terms(module, eu, n)
    terms = sorted(
        (r for name, r in all_terms.items() if MI.search(name)), key=lambda t: t["term"]
    )
    require(
        [t["term"] for t in terms]
        == ["Acute myocardial infarction", "Myocardial infarction"]
        and not any(MI.search(t["term"]) for t in module["otherEvents"]),
        "Review MI classification",
    )
    totals = {
        "people": [g["seriousNumAffected"] for g in groups],
        "events": pairsum(all_terms.values(), "events"),
        "term_deaths": pairsum(all_terms.values(), "deaths"),
        "deaths": [g["deathsNumAffected"] for g in groups],
    }
    require(
        totals["term_deaths"] == [64, 35] and totals["deaths"] == [62, 33],
        "Review death overlap",
    )
    bounds = boundaries(terms, "people")
    assigned_bounds = [
        [max(0, bounds[0][0] - 4), bounds[0][1]],
        [bounds[1][0], bounds[1][1] + 4],
    ]
    return {
        "order": ORDER,
        "trial": "D8110C00001",
        "n": n,
        "assigned": assigned,
        "cutoff": "2023-03-21",
        "basis": "Treatment received. Final registry tables from dose 1, with up to about two years of safety follow-up. The exact MI reporting period is unresolved.",
        "terms": terms,
        "events": pairsum(terms, "events"),
        "deaths": pairsum(terms, "deaths"),
        "death_bounds": boundaries(terms, "deaths"),
        **risk(n, bounds),
        "timing": None,
        "assigned_sensitivity": {
            **risk(assigned, assigned_bounds),
            "note": "Four people assigned placebo received AZD1222 and counted in its safety arm. Moving between zero and four people with MI back to placebo gives these outer bounds for the same unresolved period.",
        },
        "primary": primary_check(pages),
        "followup": followup(pages, totals),
        "findings": [
            "At the primary blinded cutoff, none of the listed fatal diagnoses explicitly named MI. The final registries list four and three death counts across the two MI terms. Different follow-up windows prevent a direct comparison.",
            "One vaccine-arm myocardial infarction was classified as treatment-related. The two-year report lists MI among related serious events before outside vaccination. Neither registry arm had an MI death classified as treatment-related.",
            "Both registries label adverse events as double-blind only, yet all 732 serious terms sum to 1,492 and 629 events. These exactly match the full study totals, including 622 and 449 events after outside vaccination. The MI rows cannot be assigned confidently to the blinded period.",
            "Across all serious terms, EU deaths sum to 64 and 35. The reported totals are 62 and 33 people. Multiple fatal diagnoses can refer to one death. The MI counts also lack a participant crosswalk.",
        ],
        "methods": [
            "Check all serious-event terms against both registries. Count explicit MI terms, including acute MI and any STEMI or NSTEMI labels. The latter two do not appear separately. Exclude acute coronary syndrome, myocardial ischaemia, cardiac arrest and infarctions outside the heart.",
            "The non-serious table has a 5% reporting threshold. Absence of a separate MI row there does not establish zero non-serious MIs. Death counts come from the EU term rows. Investigator attribution alone cannot establish cause.",
            "Within each arm, distinct participants range from the larger term count to the sum. Divide by the arm size for crude bounds per 100,000, then combine opposite extremes for risk-ratio bounds. These ranges reflect unknown overlap and omit sampling uncertainty.",
            "The EU final analysis date is 21 March 2023. The US record lists study completion on 10 February 2023. Neither date identifies the individual end of blinded follow-up. Dose-specific and day 0–6, 0–27 or 0–55 MI counts require onset dates and participant linkage.",
        ],
        "sources": [
            {"title": label, "url": link}
            for label, link in [
                ("EU results · cardiac disorders, serious events and deaths", EU),
                ("ClinicalTrials.gov · NCT04516746, serious adverse events", REG),
                (
                    "AstraZeneca clinical study synopsis · blinded deaths, p. 16",
                    SYNOPSIS,
                ),
                (
                    "Primary analysis · Tables S2–S3, PDF pp. 32–33",
                    url("az-supplement", 32),
                ),
                (
                    "Six-month report · Table 1, assignment and receipt",
                    url("az-six-months", 4),
                ),
                (
                    "Two-year report · treatment-related SAE list and Table 1",
                    url("az-followup", 7),
                ),
                (
                    "Two-year supplement · Tables S1 and S3, pp. 4–5 and 10 (ZIP)",
                    REFERENCES["az-extra.zip"],
                ),
            ]
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    if args.download:
        args.folder.mkdir(parents=True, exist_ok=True)
        for key, link in SOURCES.items():
            dest = args.folder / key
            if not dest.exists():
                with urllib.request.urlopen(link, timeout=120) as stream:
                    dest.write_bytes(stream.read())
    OUT.write_text(json.dumps(build(args.folder), ensure_ascii=False, indent=2) + "\n")
