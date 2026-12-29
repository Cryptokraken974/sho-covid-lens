"""Replay D8110C00001 from released aggregate data (Python 3.10+ and Poppler).

From research, run python -m scripts.az_day0 INPUT_DIRECTORY --download
to obtain cited public sources. To reproduce offline, omit --download.
Counts from image-only flowcharts are manual readings pinned to file hashes.
"""

import argparse
import json
import re
import subprocess
import urllib.request
from pathlib import Path

from scripts.az_registry import (
    API,
    PMC,
    REFERENCES,
    digest,
    flow_numbers,
    outcome,
    require,
    source_files,
)

OUT = Path(__file__).resolve().parents[1] / "data/trial-integrity/az_day0.json"
ID = "NCT04516746"
REG = f"https://clinicaltrials.gov/study/{ID}?tab=results"
SUP = "https://www.jci.org/articles/view/160565/sd/pdf/render/3"
SOURCES = {
    ID + ".json": API + ID,
    **REFERENCES,
    "az-primary.pdf": PMC + "PMC8522798.1/PMC8522798.1.pdf",
    "am2.pdf": "https://docs.house.gov/meetings/IF/IF02/20200930/111063/HHRG-116-IF02-20200930-SD010.pdf",
    "am6.pdf": "https://cdn.clinicaltrials.gov/large-docs/46/NCT04516746/Prot_000.pdf",
    "jci149.pdf": PMC + "PMC9479753.1/jci-132-160565-s149.pdf",
    "journal.pdf": SUP,
}
FIGURES = {
    "az-six-months.pdf": "0efe5e9fecca2f22cebc483ba88f7a37404bbdb51dc0e6be9f51b07220b7066b",
    "az-followup.pdf": "dbf4db803b087fa66b264d97f71ee3f851dc7cc647027fb4a62dc1c3e6e5625b",
}
ASSIGNED = "By assignment"
RECEIVED = "By treatment received"


def url(key, page):
    return SOURCES[key + ".pdf"] + f"#page={page}"


def load(folder):
    refs, pages = source_files(folder)
    for entry in refs:
        if entry["file"] in FIGURES:
            require(entry["sha256"] == FIGURES[entry["file"]], "Re-read Figure 1")
    for filename, href in SOURCES.items():
        if filename in REFERENCES:
            continue
        data = (folder / filename).read_bytes()
        refs.append({"file": filename, "url": href, "sha256": digest(data)})
        if filename.endswith(".json"):
            continue
        text = subprocess.run(
            ["pdftotext", "-layout", "-", "-"],
            input=data,
            capture_output=True,
            check=True,
        ).stdout.decode()
        pages[Path(filename).stem] = [" ".join(t.split()) for t in text.split("\f")]
    require(
        (folder / "jci149.pdf").read_bytes() == (folder / "journal.pdf").read_bytes(),
        "Publisher and archive differ, inspect both supplements",
    )
    for values in pages.values():
        for i, t in enumerate(values):
            values[i] = t.replace(",", "").replace("\xad", "")
    return refs, pages


def pair_diff(first, other):
    return [x - y for x, y in zip(first, other, strict=True)]


def ratio(a, b):
    return round(a / b, 6)


def efficacy(rates):
    return round(100 * (1 - rates[0] / rates[1]), 3)


def row(
    label,
    window,
    group,
    n,
    note,
    link,
    *,
    cases=None,
    ae=None,
    sae=None,
    deaths=None,
    years=None,
    rates=None,
    reported=None,
):
    """Report crude proportions separately from person-time and published model outputs."""
    require(len(n) == 2 and min(n) > 0, "Invalid arm sizes")
    out = {
        "label": label,
        "window": window,
        "group": group,
        "n": n,
        "cases": cases,
        "ae": ae,
        "sae": sae,
        "deaths": deaths,
        "note": note,
        "url": link,
        "years": years,
    }
    metrics = {}
    for key in ["cases", "ae", "sae", "deaths"]:
        if out[key] is None:
            continue
        require(
            len(out[key]) == 2 and all(0 <= v <= size for v, size in zip(out[key], n)),
            key,
        )
        proportions = [v / size for v, size in zip(out[key], n)]
        metrics[key] = {
            "percent": [round(100 * p, 5) for p in proportions],
            "risk_ratio": ratio(*proportions),
            "difference_per_10000": round(10000 * (proportions[0] - proportions[1]), 3),
        }
        if key == "cases":
            metrics[key]["crude_reduction_pct"] = efficacy(proportions)
        if years:
            yearly = [v / y for v, y in zip(out[key], years, strict=True)]
            metrics[key]["people_per_1000_person_years"] = [
                round(1000 * r, 4) for r in yearly
            ]
            metrics[key]["people_per_person_year_ratio"] = ratio(*yearly)
    if rates:
        metrics["cases"]["published_rates_per_1000_person_years"] = rates
        metrics["cases"]["reduction_from_rounded_rates_pct"] = efficacy(rates)
    if reported:
        metrics["cases"]["published_adjusted_ve_pct_with_ci95"] = reported
    out["recalculated"] = metrics
    return out


def symptomatic(text, assigned):
    """The authors report period totals directly. Do not add conditional interval counts."""
    require("Regardless of serostatus at baseline" in text, "Check population")
    pattern = (
        r"(Any time post first dose|<15 days post first dose) "
        r"(\d+)/(\d+) (\d+)/(\d+) ([\d.]+) ([\d.]+) (-?[\d.]+) \((-?[\d.]+)–(-?[\d.]+)\)"
    )
    matches = re.findall(pattern, text)
    require(
        len(matches) == 4
        and [m[0].startswith("<") for m in matches] == [False, True] * 2,
        "Check time windows",
    )
    result = []
    for _, v, nv, p, np, *numbers in matches:
        require([int(nv), int(np)] == assigned, "All dosed participants by assignment")
        result.append(
            {
                "cases": [int(v), int(p)],
                "rates": list(map(float, numbers[:2])),
                "reported": list(map(float, numbers[2:])),
            }
        )
    require(
        result[1]["cases"] == result[3]["cases"] == [96, 45], "Early counts changed"
    )
    return result


def ae_table(text):
    """Read the three time windows in each arm. Select post-dose-one and pooled rows."""
    require("within 28 days of first second or either dose" in text, "Table 3 scope")
    n = [int(x) for x in re.findall(r"\(n = (\d+)\)", text)]
    require(n == [21587, 20774, 21587, 10793, 9950, 10793], "Table 3 arm order")
    results = {}
    for name, heading in (
        ("ae", "Any AE"),
        ("sae", "Any SAE"),
        ("fatal", "Any AE with outcome of death"),
    ):
        m = re.search(heading + r" " + r"(\d+)(?: \(<?[\d.]+\))? " * 6, text)
        require(m, "Review table 3")
        counts = list(map(int, m.groups()))
        for start in [0, 3]:
            a, b, c = counts[start : start + 3]
            require(max(a, b) <= c <= a + b, "Either-dose count outside overlap bounds")
        results[name] = [counts[0], counts[3]], [counts[2], counts[5]]
    return results


def table5(text):
    """A cross-check of the printed person-time, without replacing the denominator."""
    match = re.search(
        r"Total follow-up: ([\d.]+) x \(Total follow-up: ([\d.]+) x 1000 person-years",
        text,
    )
    require(match, "Review person-time header")
    years = [round(1000 * float(x)) for x in match.groups()]
    require(years == [12190, 1470], "Inspect the person-time discrepancy again")
    checks = {}
    for label in ["Any AE", "Any SAE", "Any MAAE", "Any AESI"]:
        m = re.search(
            label + r" (\d+) \([\d.]+\) ([\d.]+) (\d+) \([\d.]+\) ([\d.]+)", text
        )
        require(m, "Review Table 5 rows")
        counts = [int(m[1]), int(m[3])]
        printed = [float(m[2]), float(m[4])]
        computed = [round(v / n, 2) for v, n in zip(counts, years)]
        # 0.01 thousand PY precision in header and 0.01 units in printed rates.
        compatible = [
            v / (n + 5) <= r + 0.005 and v / (n - 5) >= r - 0.005
            for v, n, r in zip(counts, years, printed)
        ]
        checks[label] = {
            "people": counts,
            "printed_per_year": printed,
            "calculated_per_year": computed,
            "compatible_with_rounding": compatible,
        }
    require(
        checks["Any AE"]["compatible_with_rounding"] == [True, False], "Recheck rates"
    )
    return {
        "printed_person_years": years,
        "rates": checks,
        "note": "Both PDFs match. The placebo header and rates conflict. No denominator was substituted.",
    }


def registry_cases(data, index):
    m, c, n = outcome(data, index)
    a = m["analyses"][0]
    require([g["title"] for g in m["groups"]] == ["AZD1222", "Placebo"], "Check order")
    require("05 March 2021" in m["timeFrame"], "Check analysis cutoff")
    return {
        "n": n,
        "cases": c,
        "reported": [
            float(a[k]) for k in ["paramValue", "ciLowerLimit", "ciUpperLimit"]
        ],
    }


def audit_item(title, text, href):
    return {"title": title, "text": text, "url": href}


def build(folder):
    refs, pages = load(folder)
    data = json.loads((folder / f"{ID}.json").read_text())["resultsSection"]
    t = data["participantFlowModule"]["periods"][0]
    enrolled = flow_numbers(t, "milestones", "STARTED")
    assigned = flow_numbers(t, "milestones", "Participants Who Received First Dose")
    second = flow_numbers(t, "milestones", "Participants Who Received Second Dose")
    require(
        enrolled == [21634, 10816]
        and assigned == [21583, 10797]
        and second == [20770, 9954],
        "Verify assignment",
    )
    require(
        pair_diff(enrolled, assigned)
        == flow_numbers(t, "dropWithdraws", "Randomized but not Treated"),
        "Check undosed",
    )
    sae_groups = data["adverseEventsModule"]["eventGroups"]
    actual = [r["deathsNumAtRisk"] for r in sae_groups]
    deaths = [r["deathsNumAffected"] for r in sae_groups]
    serious = [r["seriousNumAffected"] for r in sae_groups]
    require(
        actual == [21587, 10793] and deaths == [62, 33] and serious == [1039, 467],
        "Final totals",
    )
    require(
        all(g["deathsNumAtRisk"] == g["seriousNumAtRisk"] for g in sae_groups),
        "Final denominators",
    )
    require(
        "Four participants randomized to the placebo arm received AZD1222"
        in pages["az-six-months"][3],
        "Assignment",
    )
    require(pair_diff(actual, assigned) == [4, -4], "Treatment change")
    a, b, c, _ = symptomatic(pages["jci149"][14], assigned)
    safety = ae_table(pages["jci149"][6])
    printed = table5(pages["jci149"][8])
    mc = registry_cases(data, 18)
    late = registry_cases(data, 1)
    require(mc["n"] == [20589, 10300] and late["n"] == [17662, 8550], "Efficacy groups")
    measures = data["outcomeMeasuresModule"]["outcomeMeasures"]
    require("From Day 1" in measures[17]["timeFrame"], "First-day case definition")
    primary_ae = measures[1]
    require(primary_ae["classes"][0]["title"] == "After first dose", "First-dose AE")
    march_n = [int(q["value"]) for q in primary_ae["classes"][0]["denoms"][0]["counts"]]
    march_ae = [
        int(q["value"])
        for q in primary_ae["classes"][0]["categories"][0]["measurements"]
    ]
    require(march_n == [21587, 10792] and march_ae == [5736, 1926], "Primary AE counts")
    for doc, page, snippet in [
        ("am2", 69, "who have a case prior to"),
        ("am6", 113, "censored at the date of unblinding"),
        ("am6", 118, "fully vaccinated analysis set"),
        ("az-us-sap", 31, "total of four doses"),
        ("az-us-sap", 42, "separate PD plan"),
        ("az-us-sap", 33, "day of the first dose of study intervention i.e. Day 1"),
        ("az-six-months", 3, "double-counting of 1 participant"),
        ("az-six-months", 4, "16606 (94.3) 8065 (94.6)"),
        ("az-primary", 5, "21635 Were assigned"),
        ("az-supplement", 21, "unmasked beginning December 14 2020"),
        ("az-supplement", 32, "outcome of death entire 7 (<0.1) 7 7 (<0.1) 9"),
        ("az-followup", 5, "90.8% [n = 29478]"),
        ("az-followup", 8, "Patient Years = 37311"),
        ("az-followup", 8, "1039 (4.8) 1492/0.03"),
        ("az-extra", 10, "Patient years = 17297"),
        ("az-extra", 10, "467 (4.3) 629 / 0.03"),
        ("jci149", 6, "n = 516 n = 259"),
        ("jci149", 17, "61.7 (54.4–67.8)"),
    ]:
        require(snippet in pages[doc][page - 1], f"Review {doc} p. {page} {snippet}")
    require(pair_diff(safety["ae"][0], march_ae) == [3579, 769], "AE updates")
    require(
        all(
            x["compatible_with_rounding"] == [True, False]
            for x in printed["rates"].values()
        ),
        "Rate checks changed",
    )
    t9 = url("jci149", 15)
    t3 = url("jci149", 7)
    f6 = url("az-six-months", 3)
    f2 = url("az-followup", 6)
    rows = [
        row(
            "All dosed · blinded",
            "Day 0 to unblinding",
            ASSIGNED,
            assigned,
            "All baseline antibody groups. Stop at unblinding, outside vaccination, exit or 30 Jul 2021. Published rates of 59.7 vs 129.3 per 1,000 person-years imply 53.8% lower incidence.",
            t9,
            **a,
        ),
        row(
            "Keep unblinded follow-up",
            "Day 0 to outside dose",
            ASSIGNED,
            assigned,
            "Same starting cohort. Stop at outside vaccination, exit or 30 Jul 2021. Unequal follow-up changes the result. Rates of 47.7 vs 120.9 per 1,000 person-years imply 60.5% lower incidence.",
            t9,
            **c,
        ),
        row(
            "Early cases",
            "<15 days after dose 1",
            ASSIGNED,
            assigned,
            "Table 9 combines early days. Trial Day 1 is injection day. Adjusted efficacy was −6.7% (95% CI −51.9 to 25.1). Infection could have preceded vaccination.",
            t9,
            **b,
        ),
        row(
            "After the first injection",
            "First 28 days",
            RECEIVED,
            actual,
            "Unsolicited events through 28 days after dose one. Stop at unblinding or outside vaccination. Two vs five participants had events with fatal outcomes. Exact death dates are unavailable.",
            t3,
            ae=safety["ae"][0],
            sae=safety["sae"][0],
        ),
        row(
            "After either injection",
            "28 days per dose",
            RECEIVED,
            actual,
            "Participants counted once across both unsolicited event windows through 30 Jul 2021. Includes dose one. Stop at unblinding or outside vaccination.",
            t3,
            ae=safety["ae"][1],
            sae=safety["sae"][1],
        ),
        row(
            "Primary data cut · first dose",
            "First 28 days",
            RECEIVED,
            march_n,
            "Registry outcome 2, primary analysis. One placebo record was later restored. The July table also reports many more unsolicited events in both arms.",
            REG,
            ae=march_ae,
        ),
        row(
            "Seronegative at baseline",
            "Day 0 to unblinding",
            ASSIGNED,
            note="Through 5 Mar 2021 or earlier unblinding, outside vaccination or exit. Includes those without a second dose. Adjusted efficacy was 54.47%.",
            link=REG,
            **mc,
        ),
        row(
            "Original primary endpoint",
            "≥15 days after dose 2",
            ASSIGNED,
            note="Same March cutoff. Two doses, baseline seronegative, still followed and no earlier confirmed illness. Adjusted efficacy was 73.98%.",
            link=REG,
            **late,
        ),
        row(
            "Primary safety analysis",
            "Day 0 to 5 Mar 2021",
            RECEIVED,
            march_n,
            "Participants with fatal adverse events through the primary analysis. Seven vs nine fatal events involved seven people per arm.",
            url("az-supplement", 32),
            deaths=[7, 7],
        ),
        row(
            "Full study follow-up",
            "Day 0 through study end",
            RECEIVED,
            actual,
            "Through 21 Mar 2023 including after unblinding and outside vaccination. Only 71.8% completed follow-up. Deaths include all causes. Serious events are overall two-year table counts.",
            url("az-followup", 8),
            years=[37311, 17297],
            sae=serious,
            deaths=deaths,
        ),
    ]
    audit = [
        audit_item(
            "Who enters the comparison?",
            "Of 32,450 randomized, 51 vs 19 had no recorded first dose. All 32,380 in the dosed set enter the broad case count. Four placebo assignments move to the vaccine arm for safety.",
            f6,
        ),
        audit_item(
            "Missed second doses",
            "At six months 813 vs 843 missed dose two. Protocol deviations accounted for 65 vs 58 and adverse events for 284 vs 170. These participants remain in the broad first-dose analysis.",
            f6,
        ),
        audit_item(
            "When the rules changed",
            "September 2020 already excluded early cases from the primary endpoint. October named the fully vaccinated group. The 14 December amendment added censoring at unblinding, the day eligible participants began learning their assignment.",
            url("am6", 113),
        ),
        audit_item(
            "A documented exclusion",
            "One participant enrolled at two sites received four doses. The analysis plan excluded that person from efficacy and safety analyses. The separate deviation log and linked outcomes are unavailable.",
            url("az-us-sap", 31),
        ),
        audit_item(
            "Unblinding changes follow-up",
            "By July, 94.3% vs 94.6% of the fully vaccinated blinded analysis group had been unblinded or vaccinated elsewhere. Final median safety follow-up before outside vaccination was 328 vs 100 days.",
            url("az-six-months", 4),
        ),
        audit_item(
            "Person-time discrepancy",
            "Table 5 lists 4,171 placebo participants with events and 1,470 person-years. That gives 2.84 per year versus 1.19 printed. All four checked placebo rates conflict with that header. The true denominator remains unresolved.",
            url("jci149", 9),
        ),
        audit_item(
            "Records changed",
            "The six-month report removed one duplicate and reinstated one placebo record. First-dose adverse event totals rose by 3,579 vs 769 people across releases. Aggregate tables cannot separate later reporting, recoding and changes in follow-up.",
            t3,
        ),
        audit_item(
            "Flow counts need reconciliation",
            "At six months, 10,816 placebo assignments minus 8,528 included gives 2,288 excluded. Figure 1 prints 2,285. The two-year vaccine diagram shows 812 missing dose two where subtraction gives 813.",
            f6,
        ),
    ]
    return {
        "trial": "D8110C00001",
        "order": ["AZD1222", "Placebo"],
        "rows": rows,
        "audit": audit,
        "scope": "US, Chile and Peru. Aggregate counts. Day 0 is trial Day 1. The source labels early cases as less than 15 days after dose one. Exact daily data, untreated outcomes and time of death cannot be reconstructed.",
        "methods": "Cases are symptomatic RT-PCR-confirmed COVID-19. Crude reduction equals 100 × (1 − ratio of observed proportions). Censoring changes observed time. Rounded incidence rates and published adjusted estimates are shown separately. No independent reproduction of adjusted models. Event categories and periods overlap.",
        "flow": {
            "randomized": enrolled,
            "first": assigned,
            "second": second,
            "untreated": pair_diff(enrolled, assigned),
            "dosed_by_receipt": actual,
            "no_second": pair_diff(assigned, second),
            "no_second_deviation": [65, 58],
            "no_second_adverse_event": [284, 170],
            "no_second_death_reason": [2, 3],
            "hold_delayed_second_by_receipt": [516, 259],
            "fully_vaccinated_blinded_july": [17617, 8528],
            "reported_excluded": [4017, 2285],
            "reported_no_second_final": [812, 843],
            "expected_excluded": pair_diff(enrolled, [17617, 8528]),
            "july_overlapping_reasons": {
                "unblinded_or_outside_vaccine_early": [2206, 920],
                "baseline_status": [950, 460],
                "fewer_than_two_doses": [864, 862],
                "short_followup": [124, 99],
                "early_confirmed": [75, 74],
            },
            "fully_vaccinated_allow_unblinding_july": [19569, 8868],
            "completed": flow_numbers(t, "milestones", "COMPLETED"),
            "lost": flow_numbers(t, "dropWithdraws", "Lost to Follow-up"),
            "source": "Manual readings from both Figure 1 diagrams, checked against final registry milestones. Dose-two reasons use July 2021. Reasons may change across releases. The final figure gives 283 vs 170 for adverse events.",
        },
        "censored": {
            "march_unblind_or_outside": [6100, 3253],
            "march_fully_vaccinated": [17662, 8550],
            "july_unblind_or_outside": [16606, 8065],
            "july_fully_vaccinated": [17617, 8528],
            "july_safety_median_days_to_outside": [228, 103],
            "final_safety_median_days_to_outside": [328, 100],
            "final_unblinded": 29478,
            "final_safety_median_days": [714, 710],
            "published_sensitivity": "July fully vaccinated, retain unblinded time until outside vaccination. Table 11 gives 65.05% unweighted, 61.7% standardized inverse-censoring weights, 53.4% and 55.2% with truncated weights. Different estimators and populations limit comparison with day 0.",
        },
        "table3_fatal_ae_people": {
            "first_dose": safety["fatal"][0],
            "either_dose": safety["fatal"][1],
        },
        "release_difference": {
            "first_dose_ae_people": pair_diff(safety["ae"][0], march_ae),
            "safety_population": pair_diff(actual, march_n),
            "followup_note": "The March and July analyses have different cutoffs. The counts do not identify which events changed.",
        },
        "table5": printed,
        "sources": [
            {"title": title, "url": href}
            for title, href in [
                ("ClinicalTrials.gov · NCT04516746", REG),
                ("September 2020 · Protocol §9.4.1", url("am2", 69)),
                ("Protocol amendments · pp. 113–118", url("am6", 113)),
                ("Analysis plan · §§5, 6, 9.2, 16, 18", url("az-us-sap", 31)),
                ("Primary analysis · Figure 1", url("az-primary", 5)),
                ("Primary supplement · Table S2", url("az-supplement", 32)),
                ("Six months · Figure 1 and Table 1", f6),
                ("Six months · Tables 2, 3, 5, 9, 11", t3),
                ("Two years · Figure 1 and Table 1", f2),
                ("Two years · Table S3", SOURCES["az-extra.zip"]),
            ]
        ],
        "files": refs,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--output", type=Path, default=OUT)
    options = parser.parse_args()
    if options.download:
        options.folder.mkdir(parents=True, exist_ok=True)
        for name, link in SOURCES.items():
            dest = options.folder / name
            if not dest.exists():
                with urllib.request.urlopen(link, timeout=90) as r:
                    dest.write_bytes(r.read())
    options.output.write_text(
        json.dumps(build(options.folder), ensure_ascii=False, indent=2) + "\n"
    )
