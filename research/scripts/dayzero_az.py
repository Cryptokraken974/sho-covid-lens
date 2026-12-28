"""Recalculate AZD1222 trial rates from registry totals and published person-time.

No record-level data are assumed or reconstructed. Uses Python 3.10+ and Poppler.
"""

import hashlib
import json
import math
import re
import subprocess
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/dayzero/az.json"
RAW = ROOT / "data/raw/dossiers"


def require(cond, message):
    if not cond:
        raise ValueError(message)


def source(module, key):
    f = ROOT / "data/dossiers" / (module + ".json")
    (s,) = [s for s in json.loads(f.read_text())["sources"] if s["id"] == key]
    if module == "registry":
        s["id"] = "az-registry"
        s.pop("company", None)
    raw = (RAW / s["file"]).read_bytes()
    return {**s, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def pdf(s):
    path = RAW / s["file"]
    if path.suffix == ".zip":
        with ZipFile(path) as z:
            raw = z.read("vaccines-3086345-supplementary.pdf")
    else:
        raw = path.read_bytes()
    t = subprocess.run(
        ["pdftotext", "-layout", "-", "-"],
        input=raw,
        stdout=subprocess.PIPE,
        check=True,
    ).stdout.decode()
    return [
        " ".join(page.replace("\xad", "").replace(",", "").split())
        for page in t.split("\f")
    ]


def ints(pattern, t):
    m = re.search(pattern, t)
    require(m is not None, "Source pattern changed " + pattern)
    return [int(x) for x in m.groups()]


def interval(v, c, vy, cy):
    # Conditional independent Poisson rate CI by inversion of binomial tails.
    require(v > 0 and c > 0 and vy > 0 and cy > 0, "Expected positive counts")
    n = v + c

    def limit(k, target):
        lo, hi = 0.0, 1.0
        for _ in range(60):
            p = (lo + hi) / 2
            prob = sum(
                math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k, n + 1)
            )
            if prob < target:
                lo = p
            else:
                hi = p
        return p / (1 - p) * cy / vy

    return f"{v / vy / (c / cy):.2f} ({limit(v, 0.025):.2f}–{limit(v + 1, 0.975):.2f})"


def ref(s, at):
    return {"id": s["id"], "at": at}


def main():
    registry = source("registry", "NCT04516746")
    report = source("az", "az-followup")
    sup = source("az", "az-extra")
    interim = source("az", "az-six-months")
    r = json.loads((RAW / registry["file"]).read_text())["resultsSection"]
    ae = r["adverseEventsModule"]
    require(
        "All-cause mortality data reported for overall period" in ae["description"],
        "Check death endpoint",
    )
    v, c = ae["eventGroups"]
    require([v["title"], c["title"]] == ["AZD1222", "Placebo"], "Check study arms")
    nv, nc = v["deathsNumAtRisk"], c["deathsNumAtRisk"]
    dv, dc = v["deathsNumAffected"], c["deathsNumAffected"]
    flow = r["participantFlowModule"]["periods"][0]

    def pair(key, kind, field):
        (matching,) = [m[field] for m in flow[key] if m["type"] == kind]
        return [int(x["numSubjects"]) for x in matching]

    first = pair("milestones", "Participants Who Received First Dose", "achievements")
    exits = pair("dropWithdraws", "Death", "reasons")
    other = pair("dropWithdraws", "Adverse Event", "reasons")
    paper = pdf(report)
    appendix = pdf(sup)
    require(
        "Four participants randomized to the placebo arm received AZD1222"
        in pdf(interim)[3],
        "Recheck assignment",
    )
    require([first[0] + 4, first[1] - 4] == [nv, nc], "Unreconciled treatment totals")
    require(
        exits == [dv, dc - 1]
        and other == [0, 1]
        and "which resulted in death" in paper[4],
        "Check fatal withdrawal",
    )
    require(
        "90.8%" in paper[4]
        and "21 March 2023" in paper[4]
        and "partial death date" in paper[9],
        "Check cutoff",
    )
    require(
        "328.0 days" in paper[6] and "100.0 days" in paper[6], "Check follow-up time"
    )
    yes = ints(r"Yes (\d+) \(59.9\) (\d+) \(60.2\) 19437", appendix[5])
    no = ints(r"No (\d+) \(40.1\) (\d+) \(39.8\) 12940", appendix[5])
    require(no == [8646, 4294], "Check missing conditions")
    exp = ints(
        r"Patient Years = (\d+) Patient Years = (\d+) Patient Years = (\d+)", paper[7]
    )
    unexp = ints(
        r"Patient years = (\d+) Patient years = (\d+) Patient years = (\d+)",
        appendix[9],
    )
    require(
        exp == [37311, 20223, 17088] and unexp == [17297, 3893, 13404],
        "Check exposure time",
    )
    for y in [exp, unexp]:
        require(y[0] == y[1] + y[2], "Follow-up times do not reconcile")

    def deaths(t):
        return ints(
            r"AEs with outcome of death (\d+) \([\d.]+\) \d+\s*/\s*<\s*0.01 (\d+) \([\d.]+\) \d+\s*/\s*<\s*0.01 (\d+)",
            t,
        )

    pre_v, post_v, all_v = deaths(paper[7])
    pre_c, post_c, all_c = deaths(appendix[9])
    require(
        dv == all_v == pre_v + post_v and dc == all_c == pre_c + post_c,
        "Death counts do not reconcile",
    )
    require(
        "N = 14667" in paper[7] and "N = 9074" in appendix[9],
        "Verify non-study recipients",
    )
    period = "Aug 2020 – Mar 2023 · D8110C00001"
    location = "US, Chile and Peru"
    rows = []
    for i, (label, a, b) in enumerate(
        [
            ("Overall", dv, dc),
            ("Before outside dose", pre_v, pre_c),
            ("After outside dose", post_v, post_c),
        ]
    ):
        vy, cy = exp[i], unexp[i]
        rows.append(
            [
                label,
                f"{a} / {vy:,}",
                f"{b} / {cy:,}",
                round(1e5 * a / vy, 1),
                round(1e5 * b / cy, 1),
                interval(a, b, vy, cy),
            ]
        )
    a = {
        "id": "az-time",
        "location": location,
        "period": period,
        "title": "AstraZeneca · follow-up changed after outside vaccination",
        "summary": f"All-cause deaths from the first injection numbered {dv} of {nv:,} AZD1222 recipients and {dc} of {nc:,} placebo recipients. The study calls injection day Day 1. Overall totals include time after vaccination outside the trial in both groups.",
        "method": "We divided participants with fatal outcomes by published person-years (PY), with a conditional Poisson 95% interval for the rate ratio. Overall totals reconcile with the registry. Before and after refer to the timing of adverse events in the safety tables. Missing dates defaulted to before, and overlapping events could enter both periods.",
        "limitations": "The trial was 90.8% unblinded. Outside vaccination occurred in 14,667 vaccine and 9,074 placebo recipients. Median follow-up to outside vaccination or exit was 328 versus 100 days. The groups therefore cover different calendar periods and selected survivors. These rates cannot identify a causal effect or isolate days 0–13.",
        "columns": [
            "Period",
            "AZ deaths / PY",
            "Placebo deaths / PY",
            "AZ per 100k PY",
            "Placebo per 100k PY",
            "Rate ratio (95% CI)",
        ],
        "rows": rows,
        "refs": [
            ref(registry, "Adverse events · all-cause mortality and population"),
            ref(report, "Sections 2.5 and 3.1–3.2, Table 1 · pp. 4–8"),
            ref(sup, "Table S3 and footnotes · p. 10"),
        ],
    }
    b = {
        "id": "az-health",
        "location": location,
        "period": period,
        "title": "AstraZeneca · the missing link to baseline health",
        "summary": f"The supplement identifies {no[0] + no[1]:,} participants without listed COVID-19 comorbidities. Deaths are not linked to this classification in the public tables. Even the direction of the difference is unknown.",
        "method": "The death ranges assign none or all of each arm’s deaths to those without listed conditions. These are mathematical limits, not estimated risks or confidence intervals. Four people assigned placebo received AZD1222 and move to that safety arm.",
        "limitations": "The registry gives 32 placebo exits coded as death and one exit for an adverse event described as fatal, consistent with 33 deaths. Figure 2 separately restricts to baseline seronegatives, censors outside vaccination and omits one partial death date. Individual data require approved access.",
        "columns": ["Measure", "AZD1222", "Placebo"],
        "rows": [
            ["First injection by assignment", *first],
            ["Safety group by receipt", nv, nc],
            ["Listed condition", *yes],
            ["None listed", *no],
            ["Status unclassified", nv - no[0] - yes[0], nc - no[1] - yes[1]],
            ["Deaths among those with none listed", f"0–{dv}", f"0–{dc}"],
            [
                "Possible fraction who died",
                f"0–{100 * dv / no[0]:.3f}%",
                f"0–{100 * dc / no[1]:.3f}%",
            ],
        ],
        "refs": [
            ref(registry, "Participant flow and individual data sharing criteria"),
            ref(interim, "Table 1, footnote A · p. 4"),
            ref(sup, "Table S2 and footnote 3 · pp. 6–9"),
            ref(report, "Fatal withdrawal and Figure 2 · pp. 5, 10"),
        ],
    }
    OUT.parent.mkdir(exist_ok=True, parents=True)
    OUT.write_text(
        json.dumps(
            {"sources": [registry, report, sup, interim], "sections": [a, b]},
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )
    print(rows)


if __name__ == "__main__":
    main()
