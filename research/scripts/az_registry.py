"""Reproduce the aggregate AZ checks with CPython 3.11+ and pdftotext.

python az_registry.py INPUT_DIR OUTPUT.json
INPUT_DIR contains the ten ClinicalTrials.gov v2 files named NCTnnnnnnnn.json
and five published files listed in REFERENCES. No participant-level input.
Use --download to retrieve only these public sources into the directory.
"""

import argparse
import hashlib
import io
import json
import subprocess
import urllib.request
import zipfile
from pathlib import Path

STUDIES = {
    "NCT04516746": "D8110C00001",
    "NCT04568031": "D8111C00002",
    "NCT05057897": "D8111C00010",
    "NCT04973449": "D7220C00001",
    "NCT04324606": "COV001",
    "NCT04400838": "COV002",
    "NCT04536051": "COV003",
    "NCT04444674": "COV005",
    "NCT04816019": "COV008",
    "NCT04540393": "D8111C00001",
}
API = "https://clinicaltrials.gov/api/v2/studies/"
PMC = "https://pmc-oa-opendata.s3.amazonaws.com/"
REFERENCES = {
    "az-supplement.pdf": PMC + "PMC8522798.1/NEJMoa2105290_appendix.pdf",
    "az-six-months.pdf": PMC + "PMC9479753.1/PMC9479753.1.pdf",
    "az-followup.pdf": PMC + "PMC11359581.1/PMC11359581.1.pdf",
    "az-extra.zip": PMC + "PMC11359581.1/vaccines-12-00883-s001.zip",
    "az-us-sap.pdf": "https://cdn.clinicaltrials.gov/large-docs/46/NCT04516746/SAP_001.pdf",
}
CONTEXT = {
    "NCT04516746": "Safety by treatment received. Deaths include unblinded follow-up. Outside vaccination, censoring and unequal follow-up limit comparison.",
    "NCT04568031": "Japanese cohorts C and D are pooled by treatment for safety. Zero deaths in this small study cannot establish zero risk.",
    "NCT05057897": "Both cohorts received AZD1222. No placebo group. Trial terminated.",
    "NCT04973449": "Mixed products, priming and boosters. Nine randomized participants were untreated. Safety uses actual treatment. Do not pool arms.",
}
LABELS = {
    1: "Symptomatic, primary",
    6: "Symptomatic, CDC",
    7: "Symptomatic, Oxford",
    8: "Symptomatic, prior infection definition unclear",
    9: "Severe or critical, after dose 2",
    10: "Severe or critical, window unclear",
    11: "Emergency visits",
    18: "Symptomatic, after dose 1",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def source_files(folder):
    refs, pages = [], {}
    for filename, url in REFERENCES.items():
        raw = (folder / filename).read_bytes()
        refs.append({"file": filename, "url": url, "sha256": digest(raw)})
        if filename.endswith(".zip"):
            raw = zipfile.ZipFile(io.BytesIO(raw)).read(
                "vaccines-3086345-supplementary.pdf"
            )
        text = subprocess.run(
            ["pdftotext", "-layout", "-", "-"],
            input=raw,
            stdout=subprocess.PIPE,
            check=True,
        )
        pages[filename.split(".")[0]] = [
            " ".join(p.split()) for p in text.stdout.decode().split("\f")
        ]
    return refs, pages


def flow_numbers(period, field, key):
    labels = "achievements" if field == "milestones" else "reasons"
    row = [x[labels] for x in period[field] if x["type"] == key]
    if not row:
        return None
    require(len(row) == 1, "Review flow records")
    return [int(x["numSubjects"]) for x in row[0]]


def outcome(results, number):
    row = results["outcomeMeasuresModule"]["outcomeMeasures"][number - 1]
    require(row["denoms"][0]["units"] == "Participants", "Outcome unit")
    require(len(row["classes"][0]["categories"]) == 1, "Review categories")
    d = {i["groupId"]: int(i["value"]) for i in row["denoms"][0]["counts"]}
    c = {
        i["groupId"]: int(i["value"])
        for i in row["classes"][0]["categories"][0]["measurements"]
    }
    keys = [g["id"] for g in row["groups"]]
    require(all(0 <= c[k] <= d[k] for k in keys), "Check counts")
    return row, [c[k] for k in keys], [d[k] for k in keys]


def safety(t):
    m = t["adverseEventsModule"]
    arms = []
    for group in m["eventGroups"]:
        aid = group["id"]
        death, n, people, safety_n = (
            group[k]
            for k in (
                "deathsNumAffected",
                "deathsNumAtRisk",
                "seriousNumAffected",
                "seriousNumAtRisk",
            )
        )
        stats = [
            s
            for term in m["seriousEvents"]
            for s in term["stats"]
            if s["groupId"] == aid
        ]
        terms = sum(s["numAffected"] for s in stats)
        issues = sum(
            not (
                0 <= s["numAffected"] <= safety_n
                and s["numAffected"] <= s["numEvents"]
                and s["numAtRisk"] == safety_n
            )
            for s in stats
        )
        bounded = bool(
            0 <= people <= safety_n
            and 0 <= death <= n
            and max(s["numAffected"] for s in stats) <= people <= terms
        )
        require(len(stats) == len(m["seriousEvents"]), "Check missing term-arm pairs")
        arms.append(
            {
                "arm": group["title"],
                "deaths": death,
                "death_n": n,
                "sae_people": people,
                "sae_n": safety_n,
                "sae_events": sum(s["numEvents"] for s in stats),
                "sae_term_people_sum": terms,
                "term_issues": issues,
                "bounds_ok": bounded,
                "same_n": n == safety_n,
            }
        )
    return arms, len(m["seriousEvents"])


def extract(folder, nct, name):
    raw = (folder / (nct + ".json")).read_bytes()
    obj = json.loads(raw)
    p = obj["protocolSection"]
    require(p["identificationModule"]["nctId"] == nct, "Registry identifier")
    enrollment = p["designModule"]["enrollmentInfo"]
    record = {
        "nct": nct,
        "study": name,
        "url": "https://clinicaltrials.gov/study/" + nct,
        "api": API + nct,
        "sha256": digest(raw),
        "updated": p["statusModule"]["lastUpdatePostDateStruct"]["date"],
        "status": p["statusModule"]["overallStatus"],
        "enrollment": enrollment["count"],
        "enrollment_type": enrollment["type"],
        "results": obj["hasResults"],
    }
    if not record["results"]:
        require("resultsSection" not in obj, "Check registry coverage")
        return record
    record["url"] += "?tab=results"
    t = obj["resultsSection"]
    arms, terms = safety(t)
    period = t["participantFlowModule"]["periods"][0]
    starts = flow_numbers(period, "milestones", "STARTED")
    exits = flow_numbers(period, "dropWithdraws", "Death")
    record.update(
        arms=arms,
        sae_terms=terms,
        context=CONTEXT[nct],
        flow_start=starts,
        flow_death_exits=exits,
        time_frame=t["adverseEventsModule"]["timeFrame"].replace(";", "."),
    )
    if nct == "NCT04568031":
        row, counts, denoms = outcome(t, 12)
        require(row["classes"][0]["title"] == "SAEs", "Japanese outcome changed")
        require(
            [sum(counts[j::2]) for j in range(2)] == [a["sae_people"] for a in arms],
            "Japanese SAE mismatch",
        )
        require(
            [sum(denoms[j::2]) for j in range(2)] == [a["sae_n"] for a in arms],
            "Japanese denominators",
        )
        _, labs, lab_n = outcome(t, 5)
        record["lab_change"] = {
            "counts": labs,
            "n": lab_n,
            "note": "Clinically significant changes in lab parameters through 28 days after each dose. Not raw values.",
        }
    return record


def primary(folder, study, pages):
    t = json.loads((folder / "NCT04516746.json").read_bytes())["resultsSection"]
    m = t["adverseEventsModule"]
    require(
        "double-blind period only" in m["description"]
        and "mortality data reported for overall period" in m["description"],
        "Recheck SAE labels",
    )
    period = t["participantFlowModule"]["periods"][0]
    first = flow_numbers(period, "milestones", "Participants Who Received First Dose")
    require(
        first == [21583, 10797]
        and "Four participants randomized to the placebo arm received AZD1222"
        in pages["az-six-months"][3],
        "Check crossovers",
    )
    require(
        study["flow_death_exits"] == [62, 32]
        and flow_numbers(period, "dropWithdraws", "Adverse Event") == [0, 1]
        and "which resulted in death" in pages["az-followup"][4],
        "Check flow reconciliation",
    )
    require(
        [
            (a["deaths"], a["death_n"], a["sae_people"], a["sae_events"])
            for a in study["arms"]
        ]
        == [(62, 21587, 1039, 1492), (33, 10793, 467, 629)],
        "Check critical totals",
    )
    require(
        "1039 (4.8) 1492/0.03" in pages["az-followup"][7]
        and "467 (4.3) 629 / 0.03" in pages["az-extra"][9],
        "Review overall SAE figures",
    )
    y, c, n = outcome(t, 3)
    require(
        y["classes"][0]["title"] == "SAEs"
        and c == [621, 136]
        and n == [21587, 10793]
        and "621 (2.9)" in pages["az-followup"][7]
        and "136 (1.3)" in pages["az-extra"][9],
        "Review prior-to-external-vaccination SAEs",
    )
    efficacy = []
    for i, label in LABELS.items():
        y, cases, denoms = outcome(t, i)
        require(
            [g["title"] for g in y["groups"]] == ["AZD1222", "Placebo"],
            "Check trial arms",
        )
        if i == 10:
            require(
                "Post First Dose" in y["title"]
                and "From 15 days post second dose" in y["timeFrame"],
                "Severe endpoint timing",
            )
            require(
                "severe or critical symptomatic illness occurring post first dose"
                in pages["az-us-sap"][54],
                "SAP timing",
            )
        if i == 8:
            require(
                "Regardless" in y["title"]
                and "seronegative at baseline" in y["populationDescription"],
                "Prior infection definition",
            )
        efficacy.append(
            {
                "measure": i,
                "label": label,
                "cases": cases,
                "n": denoms,
                "registry_ve_pct": float(y["analyses"][0]["paramValue"]),
                "crude_relative_reduction_pct": round(
                    100 * (1 - (cases[0] / denoms[0]) / (cases[1] / denoms[1])), 3
                ),
            }
        )
    require(
        efficacy[-1]["cases"] == [287, 303] and efficacy[-1]["n"] == [20589, 10300],
        "Outcome 18 changed",
    )
    app = pages["az-supplement"]
    require(
        "287 cases out of 20,302" in app[21] and "303 cases out of 9997" in app[21],
        "Check appendix prose",
    )
    require(
        "(N=20,589)" in app[37]
        and "(N=10,300)" in app[37]
        and "287 (1.39)" in app[37]
        and "303 (2.94)" in app[37],
        "Check S6",
    )
    require(
        [n - c for n, c in zip(efficacy[-1]["n"], efficacy[-1]["cases"])]
        == [20302, 9997],
        "Check noncase totals",
    )
    return {
        "order": ["AZD1222", "Placebo"],
        "first_dose_assigned": first,
        "prior_to_external_vaccine_sae": c,
        "efficacy": efficacy,
        "notes": [
            "The first-dose counts shift by +4 and −4 in the safety set. Four placebo-assigned participants received AZD1222 (six-month paper p. 4).",
            "Death withdrawals are 62 and 32. The two-year paper p. 5 describes one fatal adverse-event withdrawal in placebo, consistent with the safety count of 33.",
            "The registry describes adverse events as double-blind only, yet SAE participant and event totals equal the overall two-year figures in Table 1 and Table S3. Outcome 3 matches the narrower pre-external-vaccine column. Verify reporting windows.",
            "NEJM appendix printed p. 21 (PDF p. 22) uses 20,302 and 9,997 after dose one. They equal the non-case counts. Table S6 printed p. 37 (PDF p. 38) and registry measure 18 use 20,589 and 10,300. The printed placebo 2.9% agrees with 303/10,300, not 303/9,997 (3.0%). This does not establish participant removal.",
            "Measure 10 labels severe cases after dose one, consistent with SAP PDF p. 55. Its time frame starts 15 days after dose two. Do not treat this as a verified day-one comparison.",
            "Measure 8 says regardless of prior infection but the population text specifies seronegative at baseline. Clarify who was included.",
            "Measure 18 starts on dose-one day. Measure 1 starts 15 days after dose two. Both censor at discontinuation, unblinding, external vaccination or 5 March 2021. Efficacy from crude counts differs from the reported rate model.",
        ],
    }


def build(folder):
    refs, pages = source_files(folder)
    studies = [extract(folder, k, v) for k, v in STUDIES.items()]
    return {
        "scope": "Selected ClinicalTrials.gov records, aggregate counts only. No subject-level data or random sequence test.",
        "methods": "Check affected counts against denominators, event counts against affected people and each term denominator against its safety arm. Multiple terms can affect one person. Missing mortality withdrawals are unknown. Event totals are sums across listed terms. Cohorts are not pooled.",
        "studies": studies,
        "us": primary(folder, studies[0], pages),
        "references": refs,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    if args.download:
        args.folder.mkdir(exist_ok=True, parents=True)
        for f, url in {**{k + ".json": API + k for k in STUDIES}, **REFERENCES}.items():
            dst = args.folder / f
            if not dst.exists():
                with urllib.request.urlopen(url, timeout=120) as r:
                    dst.write_bytes(r.read())
    args.output.write_text(
        json.dumps(build(args.folder), ensure_ascii=False, indent=2) + "\n"
    )
