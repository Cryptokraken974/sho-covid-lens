"""Small views of the public mortality tables. Scale changes also apply to both interval limits."""

import json
from pathlib import Path


def _read(data, name):
    return json.loads((data / (name + ".json")).read_text(encoding="utf-8"))


def _index(rows, key="id"):
    result = {row[key]: row for row in rows}
    assert len(result) == len(rows)
    return result


def _fatality(data):
    age = _read(data, "fatality/age")
    series = _index(age["series"])
    sources = _index(age["sources"])
    global_rows = _index(series["age-global"]["rows"], "age")

    def interval(r, label, factor=1):
        assert r["low"] <= r["value"] <= r["high"]
        return {
            "label": label,
            "value": round(r["value"] * factor, 6),
            "lo": round(r["low"] * factor, 6),
            "hi": round(r["high"] * factor, 6),
            "detail": r["at"],
        }

    def age_view(tab, ages):
        # A percentage is per 100. Scale the central estimate and both bounds.
        assert series["age-global"]["unit"] == "%"
        return {
            "tab": tab,
            "title": "COVID-19 deaths per estimated infection",
            "scope": "International age model · Before vaccination · Apr 2020 – Jan 2021",
            "unit": "Deaths per 100,000 infections",
            "kind": "interval",
            "rows": [interval(global_rows[str(n)], f"Age {n}", 1000) for n in ages],
            "decimals": 1,
            "note": "These estimates combine health histories across countries. The intervals reflect uncertainty in the historical model.",
            "source": "COVID-19 Forecasting Team · Table 1",
            "url": sources["age-global"]["url"],
        }

    # Show selected observation dates using discrete rows rather than a continuous timeline.
    ward = _index([r for r in series["age-ward"]["rows"] if r["age"] == "75+"], "date")
    dates = {
        "2020-08-02": "Aug 2020",
        "2021-01-03": "Jan 2021",
        "2021-06-20": "Jun 2021",
        "2022-01-02": "Jan 2022",
        "2022-07-03": "Jul 2022",
        "2023-01-01": "Jan 2023",
        "2023-02-12": "Feb 2023",
    }
    denmark = _read(data, "fatality/denmark")
    wave = _index(denmark["series"])["denmark-wave2-30"]
    assert wave["unit"] == series["age-ward"]["unit"] == "%"
    by_history = [
        interval(
            r,
            r["age"]
            + (" · None" if r["condition"] == "No recorded comorbidity" else " · With"),
        )
        for r in wave["rows"]
        if r["sex"] == "Both" and r["age"] in ("51–60", "61–69")
    ]
    assert [r["value"] for r in by_history] == [0.0503, 0.412, 0.156, 1.527]
    all_ages = age_view("By age", range(10, 91, 10))
    assert all_ages["rows"][0]["value"] == 2.8
    assert all_ages["rows"][-1]["value"] == 20329.2
    return [
        all_ages,
        age_view("Ages 10–50", range(10, 51, 5)),
        {
            "tab": "England 75+",
            "title": "Deaths within 60 days of a positive test",
            "scope": "England · Ages 75+ · Selected dates from Aug 2020 to Feb 2023",
            "unit": "% of estimated infections",
            "kind": "interval",
            "rows": [interval(ward[d], label) for d, label in dates.items()],
            "decimals": 2,
            "note": "This 60-day rule can include unrelated deaths. The 95% credible intervals reflect model uncertainty.",
            "source": "Ward et al. · IFR by age, source data",
            "url": sources["age-ward"]["url"],
        },
        {
            "tab": "Health history",
            "title": "30-day deaths by recorded comorbidity",
            "scope": "Denmark · Ages 51–69 · Oct 2020 – Feb 2021 · With or without a hospital-recorded condition",
            "unit": "% of estimated infections",
            "kind": "interval",
            "rows": by_history,
            "decimals": 3,
            "note": "None means no qualifying hospital record. Infection estimates use the same donor prevalence for both health groups.",
            "source": "Kaspersen et al. · Tables 2–3",
            "url": _index(denmark["sources"])["denmark-early-sup"]["url"],
        },
    ]


def _ratio(row, label):
    assert row["low"] <= row["ratio"] <= row["high"]
    return {
        "label": label,
        "value": row["ratio"],
        "lo": row["low"],
        "hi": row["high"],
        "detail": f"Deaths in matched groups · {row['vDeaths']:,} vaccinated / {row['uDeaths']:,} unvaccinated",
    }


def _older(data, url):
    table = _read(data, "older/czech")
    checks = _index(table["checks"], "name")
    names = {
        "Original": "Original",
        "Exclude death conflicts": "No conflicts",
        "Known test type": "Known test",
        "Both checks": "Both checks",
    }
    selection = []
    for key, label in names.items():
        check = checks[key]
        row = dict(zip(table["columns"][5:], check["values"], strict=True))
        result = _ratio(row, label)
        result["detail"] = f"{check['profile']['n']:,} eligible records · {key}"
        selection.append(result)
    assert [round(r["value"], 2) for r in selection] == [1.53, 1.38, 1.20, 1.16]

    # Restrict both subgroup charts to the same eligibility checks.
    checked = _index(table["rules"], "name")["Both checks"]["rows"]
    pooled = {
        (r[2], r[4]): dict(zip(table["columns"], r, strict=True))
        for r in checked
        if r[:2] == ["All three", "All"] and r[3] == "Both"
    }
    ages = ["77–81", "82–86", "87–91", "92–96", "97–101"]
    periods = [f"{y} H{h}" for y in range(2021, 2024) for h in (1, 2)]
    for key in ("vDeaths", "uDeaths"):
        total = pooled["77–101", "All"][key]
        assert sum(pooled[a, "All"][key] for a in ages) == total
        assert sum(pooled["77–101", p][key] for p in periods) == total
    common = {
        "scope": "Czechia · Ages 77–101 in 2021 · First infection, DCCI 0 · 2021–23",
        "unit": "Vaccinated / unvaccinated",
        "kind": "interval",
        "decimals": 2,
        "reference": 1,
        "source": "COVID Lens · Czech weekly register",
        "url": url,
    }
    return [
        {
            **common,
            "tab": "Record checks",
            "title": "Matched all-cause death rate ratios",
            "rows": selection,
            "note": "Removing death conflicts and requiring a known test type change who qualifies. These ratios cannot show a vaccine effect.",
        },
        {
            **common,
            "tab": "Age bands",
            "title": "Death rate ratios by age after both checks",
            "rows": [_ratio(pooled[a, "All"], a) for a in ages],
            "note": "The age split was exploratory. Matching cannot correct incomplete follow-up or establish a vaccine effect.",
        },
        {
            **common,
            "tab": "Half-years",
            "title": "Death rate ratios by period after both checks",
            "rows": [_ratio(pooled["77–101", p], p) for p in periods],
            "note": "Groups change as people enter, die or receive a dose. These ratios cannot isolate a vaccination effect.",
        },
    ]


def _dcci(d):
    by_score = {
        r["score"]: dict(zip(d["columns"][7:], r["values"], strict=True))
        for r in d["signals"]
    }
    assert list(by_score) == d["labels"][0]
    assert round(by_score["0"]["ratio"], 2) == 1.93
    for row in by_score.values():
        assert abs(row["weightedV"] / row["weightedU"] - row["ratio"]) < 1e-6
    base = {
        "scope": "Czechia · Ages 87–101 in 2021 · First recorded infection · 2021–23",
        "source": "COVID Lens · Czech weekly register",
        "url": d["source"]["url"],
    }
    return [
        {
            **base,
            "tab": "Rate ratios",
            "title": "All-cause death rate ratios by DCCI score",
            "unit": "Vaccinated / unvaccinated",
            "rows": [_ratio(r, f"DCCI {score}") for score, r in by_score.items()],
            "kind": "interval",
            "reference": 1,
            "decimals": 2,
            "note": "DCCI counts selected diagnoses. A zero may reflect incomplete records. Follow-up is unverified, limiting causal inference.",
        },
        {
            **base,
            "tab": "Death rates",
            "title": "Weighted death rates by comorbidity score",
            "unit": "Deaths per 1,000 person-years",
            "kind": "bars",
            "legend": ["Vaccinated", "Unvaccinated"],
            "rows": [
                {
                    "label": f"DCCI {score}",
                    "value": row["weightedV"],
                    "secondary": row["weightedU"],
                }
                for score, row in by_score.items()
            ],
            "decimals": 1,
            "note": "Weights differ by score. The comparison includes only groups with both vaccination states. Follow-up remains uncertain.",
        },
    ]


def _follow_up(f):
    cohort = f["opening"]
    kept = cohort["stayedU"]
    n = cohort["startU"]
    assert (
        n
        == cohort["switch"]["records"] + kept["deaths"] + cohort["fixedBothYears"]
        == 566
    )
    assert (
        cohort["fixedBothYears"]
        == kept["laterDeath"] + kept["noLaterDeathOrDose"]
        == 482
    )
    assert f["confirmed"]["status"] == "Not estimable"
    limits = "A missing event cannot establish death or loss to follow-up. Mortality with confirmed follow-up remains unknown."
    base = {
        "kind": "bars",
        "decimals": 0,
        "unit": "Records",
        "source": "COVID Lens · Czech weekly register",
        "url": f["links"]["source"],
        "note": limits,
    }
    return [
        {
            **base,
            "tab": "2022–23",
            "title": "What happened to the initially unvaccinated?",
            "scope": f"Czechia · Ages 87–101 in 2021 · DCCI 0 · {n} unvaccinated records at the start of 2022",
            "rows": [
                {
                    "label": "First dose",
                    "value": cohort["switch"]["records"],
                    "detail": "Includes deaths after the first dose.",
                },
                {"label": "Died undosed", "value": kept["deaths"]},
                {
                    "label": "Neither",
                    "value": cohort["fixedBothYears"],
                    "detail": "No dose or death recorded through 2023.",
                },
            ],
        },
        {
            **base,
            "tab": "2024 records",
            "title": "What evidence appeared the next year?",
            "scope": f"Czechia · Ages 87–101 in 2021 · DCCI 0 · {cohort['fixedBothYears']} records with neither a death nor a dose in 2022–23",
            "rows": [
                {
                    "label": "Death recorded",
                    "value": kept["laterDeath"],
                    "detail": f"{kept['dateLimitedDeath']} through week 34, the last full week of stated coverage.",
                },
                {
                    "label": "No later event",
                    "value": kept["noLaterDeathOrDose"],
                    "detail": "No later death, dose, hospital field or Long COVID claim.",
                },
            ],
        },
    ]


def charts(data: Path) -> dict:
    analysis = _read(data, "dcci/analysis")
    follow = _read(data, "dcci/followup")
    assert analysis["source"]["sha256"] == follow["source"]
    return {
        "mortality-77-101": _older(data, analysis["source"]["url"]),
        "dcci-mortality": _dcci(analysis),
        "dcci-follow-up": _follow_up(follow),
        "covid-mortality": _fatality(data),
    }
