"""Public aggregate AZ assessment audit. No participant-level input.

From research, use the same INPUT_DIR as scripts.az_registry (see its --download).
Save https://www.clinicaltrialsregister.eu/ctr-search/trial/2020-005226-28/results
as EU.html. Run python -m scripts.az_assessments INPUT_DIR EU.html.
"""

import argparse
import json
import re
from pathlib import Path

from scripts.az_day0 import FIGURES, ID, REG, pair_diff, url
from scripts.az_registry import REFERENCES, STUDIES, digest, require, source_files

OUT = Path(__file__).resolve().parents[1] / "data/trial-integrity/az_assessments.json"
EU = "https://www.clinicaltrialsregister.eu/ctr-search/trial/2020-005226-28/results"
JAPAN = "NCT04568031"
ORDER = ["AZD1222", "Placebo"]


def denominators(row, groups):
    (d,) = row["denoms"]
    require(d["units"] == "Participants", "Check assessment units")
    indexed = {a["groupId"]: int(a["value"]) for a in d["counts"]}
    require(len(indexed) == len(d["counts"]) == len(groups), "Check arm counts")
    return [indexed[g["id"]] for g in groups]


def diary(t, html):
    o = t["outcomeMeasuresModule"]["outcomeMeasures"][3]
    groups = o["groups"]
    require(
        [g["title"] for g in groups] == ORDER and "e-Diary" in o["description"],
        "Check diary arms",
    )
    n = denominators(o, groups)
    eu = re.findall(
        r"Solicited (local|systemic) AEs: After (1st|2nd|any) dose\(n=(\d+),(\d+)\)",
        html,
    )
    require(len(o["classes"]) == len(eu) == 6, "Review assessment schedule")
    rows = []
    for c, (domain, dose, a, b) in zip(o["classes"], eu, strict=True):
        period = {"1st": "first", "2nd": "second", "any": "any"}[dose]
        require(
            c["title"] == f"Solicited {domain} AEs: After {period} dose",
            "Check assessment label",
        )
        analyzed = denominators(c, groups)
        require(analyzed == [int(a), int(b)], "Registries disagree")
        gap = pair_diff(n, analyzed)
        require(
            all(0 <= g <= size for g, size in zip(gap, n, strict=True)),
            "Invalid denominator",
        )
        rows.append(
            {
                "domain": domain,
                "dose": period,
                "analyzed": analyzed,
                "gap": gap,
                "gap_pct": [
                    round(100 * g / size, 2) for g, size in zip(gap, n, strict=True)
                ],
            }
        )
    return n, rows


def safety(t, prefix=""):
    groups = t["adverseEventsModule"]["eventGroups"]
    require(
        [g["title"] for g in groups] == [prefix + title for title in ORDER],
        "Review safety arms",
    )
    return {
        key: [g[col] for g in groups]
        for key, col in [
            ("people", "deathsNumAtRisk"),
            ("deaths", "deathsNumAffected"),
            ("serious_ae_people", "seriousNumAffected"),
        ]
    }


def audit(folder, html):
    refs, p = source_files(folder)
    require(
        next(x["sha256"] for x in refs if x["file"] == "az-followup.pdf")
        == FIGURES["az-followup.pdf"],
        "Re-read Figure 2",
    )
    for doc, page, phrase in [
        (
            "az-followup",
            10,
            "One participant with a partial death date in the AZD1222 group was excluded",
        ),
        ("az-extra", 5, "partial death date in the AZD1222 group was censored"),
        ("az-us-sap", 17, "censored at the date of"),
        ("az-us-sap", 42, "Non-important protocol deviations"),
        ("az-us-sap", 72, "SOLICITED ADVERSE EVENTS (ONLY FOR SUBSTUDY)"),
        ("az-us-sap", 73, "captured on days 2-8 post vaccination"),
    ]:
        require(phrase in p[doc][page - 1], f"Check {doc} p. {page}")
    results, registry = {}, []
    for code, trial in STUDIES.items():
        raw = (folder / f"{code}.json").read_bytes()
        record = json.loads(raw)
        require(
            record["protocolSection"]["identificationModule"]["nctId"] == code,
            "Trial mismatch",
        )
        if "resultsSection" in record:
            results[code] = record["resultsSection"]
        registry.append(
            {
                "id": code,
                "trial": trial,
                "results": code in results,
                "sha256": digest(raw),
            }
        )
    require(
        set(results) == {ID, JAPAN, "NCT05057897", "NCT04973449"},
        "Re-screen posted results",
    )
    n, rows = diary(results[ID], html)
    full = safety(results[ID])
    japan = safety(results[JAPAN], "Cohorts C + D: ")
    for i, typ in [(1, "Local"), (2, "Systemic")]:
        o = results[JAPAN]["outcomeMeasuresModule"]["outcomeMeasures"][i]
        c = o["classes"][0]
        require(
            typ + " Solicited" in o["title"]
            and c["title"] == "After first vaccination",
            "Recheck Japanese outcome",
        )
        require(
            [g["title"] for g in o["groups"]]
            == [f"Cohort {k}: {a}" for k in "CD" for a in ORDER],
            "Review Japanese arms",
        )
        counts = denominators(c, o["groups"])
        japan[typ.lower() + "_first"] = [sum(counts[i::2]) for i in [0, 1]]
    require(japan["deaths"] == [0, 0], "Reassess Japanese deaths")
    return {
        "trial": STUDIES[ID],
        "order": ORDER,
        "status": "Not estimable",
        "summary": "The public tables do not link deaths to missed assessments. Neither the number of deaths after a missed assessment nor their causes, timing, ages, sex or medical histories can be recovered from these totals.",
        "deaths_after_missed_assessment": None,
        "safety": full,
        "safety_scope": "Deaths cover the full safety population by treatment received, from first injection through the two-year study including unblinded follow-up. The registry labels adverse events as blinded only.",
        "diary": {
            "people": n,
            "rows": rows,
            "definition": "Participants in the reaction diary substudy minus those analyzed for that symptom category and dose. Percentages use the whole substudy arm. Local and systemic gaps can overlap.",
            "limits": "The gaps do not count missed diary days or documented deviations. A participant with partial entries could still be analyzed. A second-dose gap can include someone who never received dose two. Individual reasons are unavailable.",
        },
        "mortality_figure": {
            "all_cause_start": [20689, 10353],
            "covid_start": [20690, 10353],
            "scope": "Figure 2, baseline seronegative participants by assignment, censored at outside vaccination. The starting counts were read from the plotted risk tables.",
            "note": "One AZD1222 participant had an incomplete death date and was excluded from the all-cause mortality analysis. Table S1 instead censored a partial death date at 21 March 2023 for safety follow-up. The documents do not establish a missed diary or an omission from safety counts.",
        },
        "japan": japan,
        "registry": registry,
        "methods": [
            "The substudy was scheduled to record local and systemic symptoms for days 1–7 after each dose on days 2–8. The analysis plan calls for censoring at unblinding or outside vaccination during this window. It does not assign individual reasons for denominator gaps.",
            "Section 9.2 refers to a separate deviation plan and excludes non-important deviations from planned summaries and listings. A planned listing does not establish that it was released.",
            "Ten ClinicalTrials.gov records were screened. Four had posted results. Japan reported no deaths. The other two studies involved vaccinated cohorts or mixed regimens. None supplied the necessary linkage. Missing registry results do not imply missing publications.",
            "A matching check needs dated diary entries, required visits, specimen collection, deviation reasons, doses, unblinding and deaths linked by participant. The US trial registry describes controlled access by approved request.",
        ],
        "sources": [
            {"title": title, "url": link}
            for title, link in [
                ("D8110C00001 · outcome 4, adverse events and data sharing", REG),
                ("EU results · local and systemic reactions by dose", EU),
                ("Analysis plan · p. 17, censoring", url("az-us-sap", 17)),
                ("Analysis plan · p. 42, deviation reporting", url("az-us-sap", 42)),
                ("Analysis plan · pp. 72–73, diary schedule", url("az-us-sap", 72)),
                ("Two-year follow-up · Figure 2, pp. 9–10", url("az-followup", 9)),
                ("Supplement · Table S1, p. 5 (ZIP)", REFERENCES["az-extra.zip"]),
                (
                    "Japan · outcomes 2–3 and adverse events",
                    f"https://clinicaltrials.gov/study/{JAPAN}?tab=results",
                ),
            ]
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("eu", type=Path)
    args = parser.parse_args()
    OUT.write_text(
        json.dumps(
            audit(args.folder, args.eu.read_text()), indent=2, ensure_ascii=False
        )
        + "\n"
    )
