"""Reproduce the two independent aggregate panels from public sources.

From research: python -m scripts.az_diaries INPUT_DIRECTORY --download
Omit --download to rerun offline with the same files. Requires pdftotext.
"""

import argparse
import json
import re
import subprocess
import urllib.request
from pathlib import Path

from scripts.az_assessments import EU, ORDER, diary
from scripts.az_day0 import ID, REG, SOURCES, url
from scripts.az_registry import digest, require

OUT = Path(__file__).resolve().parents[1] / "data/trial-integrity/az_diaries.json"
DOI = "https://doi.org/10.1161/CIRCULATIONAHA.122.059970"
PDF = "https://www.hhspublic.com/pdf/Myocarditis_higherAfterVaccine_1.pdf"
FILES = {
    k: SOURCES[k] for k in (ID + ".json", "az-primary.pdf", "am6.pdf", "az-us-sap.pdf")
}
FILES.update({"eu.html": EU, "patone.pdf": PDF})
STRATA = [
    "All ages 13+",
    "Ages 13–39",
    "Ages 40+",
    "Women",
    "Men",
    "Women 13–39",
    "Men 13–39",
    "Women 40+",
    "Men 40+",
]
PRODUCTS = ["AstraZeneca", "Pfizer", "Moderna"]


def pages(path):
    raw = subprocess.run(
        ["pdftotext", "-layout", str(path), "-"], stdout=subprocess.PIPE, check=True
    )
    return raw.stdout.decode().split("\f")


def bounds(people, analyzed, events):
    """Stress only the people outside this dose/category denominator."""
    require(len(people) == len(analyzed) == len(events) == 2, "Expected two arms")
    require(
        all(
            0 <= e <= n <= a and n > 0
            for a, n, e in zip(people, analyzed, events, strict=True)
        ),
        "Review reaction counts",
    )
    gap = [a - n for a, n in zip(people, analyzed, strict=True)]
    observed = [100 * e / n for e, n in zip(events, analyzed, strict=True)]
    low = [100 * e / a for e, a in zip(events, people, strict=True)]
    high = [100 * (e + g) / a for e, g, a in zip(events, gap, people, strict=True)]
    return {
        "people": people,
        "analyzed": analyzed,
        "events": events,
        "gap": gap,
        "gap_pct": [round(100 * g / a, 2) for g, a in zip(gap, people, strict=True)],
        "observed_pct": [round(v, 2) for v in observed],
        "lower_pct": [round(v, 2) for v in low],
        "upper_pct": [round(v, 2) for v in high],
        "difference_pp": round(observed[0] - observed[1], 2),
        "difference_bounds_pp": [
            round(low[0] - high[1], 2),
            round(high[0] - low[1], 2),
        ],
    }


def reactions(folder):
    html = (folder / "eu.html").read_text()
    results = json.loads((folder / (ID + ".json")).read_text())["resultsSection"]
    total, rows = diary(results, html)
    o = results["outcomeMeasuresModule"]["outcomeMeasures"][3]
    primary = pages(folder / "az-primary.pdf")
    left = " ".join(line[:62].strip() for line in primary[8].splitlines())
    for needle in [
        "1013 participants for dose 1, placebo",
        "968 for dose 2, placebo",
        "2037 for dose 1, AZD1222",
        "1962 for dose 2, AZD1222",
    ]:
        require(needle in left.replace("- ", ""), "Recheck Figure 2 caption")
    require(total == [2037, 1013], "Check dose 1 population")
    second = [1962, 968]
    require(
        "Solicited AE e-Diary" in pages(folder / "am6.pdf")[59], "Review diary schedule"
    )
    require(
        "participants without any events" in pages(folder / "az-us-sap.pdf")[72],
        "Review analysis plan",
    )
    eu_events = re.findall(
        r"Solicited (?:local|systemic) AEs: After (?:1st|2nd|any) dose\(n=\d+,\d+\)\s+(\d+)\s+(\d+)",
        re.sub("<[^>]+>", " ", html),
    )
    require(len(eu_events) == 6, "Review European registry counts")
    for c, r, check in zip(o["classes"], rows, eu_events, strict=True):
        (cat,) = c["categories"]
        by_id = {m["groupId"]: int(m["value"]) for m in cat["measurements"]}
        require(len(by_id) == len(cat["measurements"]) == 2, "Review case count labels")
        events = [by_id[g["id"]] for g in o["groups"]]
        require(events == list(map(int, check)), "US and EU counts disagree")
        people = second if r["dose"] == "second" else total
        r.update(bounds(people, r["analyzed"], events))
        if r["dose"] == "any":
            reported = {"local": [74.1, 24.4], "systemic": [71.6, 53.0]}[r["domain"]]
            require(
                all(f"{v}%" in primary[6] for v in reported), "Recheck journal rates"
            )
            require(
                reported
                == [
                    round(100 * x / y, 1)
                    for x, y in zip(events, r["analyzed"], strict=True)
                ],
                "Rates disagree with publication",
            )
    return total, rows


def parse_relative(table):
    """Read event counts and adjusted incidence rate ratios from Table 3."""
    sections = re.split(r"1–28 days: (?:first|1st|second|booster) dose", table)[1:]
    require(len(sections) == 27, "Review Table 3 layout")
    # Table 3 prints sex before age, Table 4 prints age before sex.
    output = [[] for _ in STRATA]
    for i, chunk in enumerate(sections):
        chunk = chunk.split("(Continued")[0].split("Day 0 of each")[0]
        data, _, _ = chunk.partition("(")
        vals = re.findall(r"(\d+|\*)\s+(n/a|\d+\.\d+)", data)
        intervals = iter(re.findall(r"\((\d+\.\d+)–(\d+\.\d+)\)", chunk))
        require(
            len(vals) == (5 if i % 3 == 0 else 3), "Check number of exposure columns"
        )
        items = []
        for count, irr in vals:
            lo, hi = next(intervals) if irr != "n/a" else (None, None)
            items.append(
                {
                    "events": None if count == "*" else int(count),
                    "irr": None if irr == "n/a" else float(irr),
                    "irr_low": float(lo) if lo else None,
                    "irr_high": float(hi) if hi else None,
                }
            )
        require(next(intervals, None) is None, "Unmatched confidence intervals")
        output[[0, 3, 4, 1, 2, 5, 6, 7, 8][i // 3]].append(items)
    return output


def parse_absolute(table):
    """Read the selected excess risks per million from Table 4."""
    matrix = []
    for line in table.splitlines():
        if not re.search(r"dose|Positive test", line):
            continue
        tokens = re.findall(r"…|\d+ \(\d+–\d+\)", line)
        require(len(tokens) == len(STRATA), "Check absolute estimates")
        matrix.append(
            [
                dict(
                    zip(
                        ("estimate", "low", "high"),
                        [None] * 3 if t == "…" else map(int, re.findall(r"\d+", t)),
                        strict=True,
                    )
                )
                for t in tokens
            ]
        )
    require(len(matrix) == 11, "Check Table 4 rows")
    return matrix


def hospital(path):
    raw = pages(path)
    require(
        digest(path.read_bytes())
        == "693da5ec6a87a891728f5cf1de68a54e2f5e4589190f6f4061b652a88dcc6045",
        "Review revised Tables 3 and 4",
    )
    require("Day 0 of each exposure has been removed" in raw[7], "Check day 0 handling")
    require(
        "Only significant increased risks were reported" in raw[9],
        "Review excess reporting rule",
    )
    relative = parse_relative(raw[6] + raw[7])
    absolute = parse_absolute(
        raw[9].split("Table 4. Measures")[1].split("Only significant")[0]
    )
    strata = []
    for i, label in enumerate(STRATA):
        entries = []
        for j in [1, 2, 0]:
            for dose in range(3):
                entries.append(
                    {
                        "product": PRODUCTS[j],
                        "dose": dose + 1,
                        **relative[i][dose][j],
                        **absolute[j * 3 + dose][i],
                    }
                )
        strata.append(
            {
                "label": label,
                "rows": entries,
                "before": {**relative[i][0][3], **absolute[9][i]},
                "after": {**relative[i][0][4], **absolute[10][i]},
            }
        )
    return {
        "title": "Myocarditis in England",
        "window": "Days 1–28 after each dose or positive SARS-CoV-2 test",
        "outcome": "First hospital admission for myocarditis or death recorded with myocarditis",
        "unit": "Estimated excess events per million exposed people (95% CI)",
        "context": "Patone et al. linked vaccination, testing, hospital and death records for 42,842,345 vaccinated people aged 13+ in England from 1 December 2020 through 15 December 2021. The analysis compared each case’s risk periods with their own baseline time, adjusting for calendar week.",
        "day0": "The authors modeled day 0 separately and omitted its counts from Table 3 because numbers were small. The 1–28 day estimates cannot answer what occurred on injection day.",
        "missing": "Table 4 gives absolute estimates only for statistically significant increases. A blank means no published excess estimate. Table 3 suppresses counts below five and omits rate ratios for zero or one event.",
        "limits": [
            "This composite covers myocarditis only. These records cannot identify reactions, admissions or deaths among trial participants who missed diary entries.",
            "Product recipients differed in age, timing and other characteristics. These associations do not provide a randomized comparison of products.",
            "Positive tests before and after vaccination refer to people in the vaccinated cohort. Untested infections are missed. Neither group represents all infections.",
            "In Table 3, Pfizer counts in women and men sum to 123 and 118 after doses 1 and 2. Overall counts are 124 and 119. The panel retains the published values.",
            "Table 4 gives an overall Pfizer dose 2 interval of 1–3 per million. The text on p. 750 gives 2–3. This panel uses Table 4.",
        ],
        "strata": strata,
        "rows": [r for r in strata[6]["rows"] if r["dose"] == 2],
        "comparator": strata[6]["before"],
    }


def audit(folder):
    people, rows = reactions(folder)
    return {
        "order": ORDER,
        "people": people,
        "rows": rows,
        "trial": "D8110C00001",
        "summary": "Using the participants analyzed for each symptom category reproduces all four published any-dose percentages. We found no rule in the cited plan that sets missing diary days to symptom-free. An analyzed participant could still have incomplete entries.",
        "methods": [
            "Counts are people with at least one solicited local or systemic reaction in the seven days following a dose. Any dose counts people once per category. Both registries report the same counts and denominators.",
            "Each observed percentage divides people reporting reactions by people analyzed. The nominal totals come from Figure 2 of the trial publication, assuming the same dose groups as the final registry. Dose two uses 1,962 and 968, excluding 75 and 45 outside that dose group.",
            "For each category, let the gap equal the nominal group minus the analyzed group. The lower scenario assigns everyone in the gap no reaction. The upper assigns everyone a reaction. The difference range subtracts the opposite placebo extreme. The ranges describe sensitivity to missing data. They do not measure statistical uncertainty.",
            "The calculation holds analyzed outcomes fixed. It cannot detect unrecorded reactions on partially completed diaries. The public data do not establish why a person was outside an analysis or link individual diary records to admission or death.",
        ],
        "hospital": hospital(folder / "patone.pdf"),
        "sources": [
            {"title": title, "url": link}
            for title, link in [
                ("US registry · outcome 4", REG),
                ("EU registry · local and systemic reactions", EU),
                ("Falsey et al. · reported percentages, p. 7", url("az-primary", 7)),
                ("Figure 2 · dose group sizes, p. 9", url("az-primary", 9)),
                ("Protocol §8.3.7 · diary instructions, p. 60", url("am6", 60)),
                (
                    "Analysis plan §18.2 · diary summaries, pp. 72–73",
                    url("az-us-sap", 72),
                ),
                ("Patone et al. · Circulation 2022", DOI),
                ("England · Table 3, pp. 749–750", PDF + "#page=7"),
                ("England · Table 4, p. 752", PDF + "#page=10"),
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
        for key, link in FILES.items():
            dest = args.folder / key
            if not dest.exists():
                with urllib.request.urlopen(link, timeout=120) as stream:
                    dest.write_bytes(stream.read())
    OUT.write_text(json.dumps(audit(args.folder), ensure_ascii=False, indent=2) + "\n")
