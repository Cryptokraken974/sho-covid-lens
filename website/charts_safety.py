"""Public chart views of the timing, cardiac and author audit tables."""

import json
from pathlib import Path


def _read(data, name):
    return json.loads((data / (name + ".json")).read_text(encoding="utf-8"))


def _unpack(table):
    for row in table["rows"]:
        yield dict(zip(table["columns"], row, strict=True))


def _point(label, row, detail):
    assert 0 < row["low"] <= row["ratio"] <= row["high"]
    return {
        "label": label,
        "value": row["ratio"],
        "lo": row["low"],
        "hi": row["high"],
        "detail": detail,
    }


def _timing(data):
    timing = _read(data, "ade/timing")
    cases = _read(data, "ade/cases")
    # Day zero is a calendar date with unknown order and time at risk.
    by_day = {
        row["from"]: row
        for row in _unpack(timing)
        if not any(row[k] for k in ("brand", "dose", "age", "sex"))
        and row["from"] == row["to"]
    }
    daily = []
    for day in range(7):
        row = by_day[day]
        deaths = row["deaths"] + row["noMatchDeaths"]
        days = row["days"] + row["noMatchDays"]
        assert abs(1_000_000 * deaths / days - row["crudeRate"]) < 1e-6
        daily.append(
            {
                "label": f"Day {day}",
                "value": row["crudeRate"],
                "detail": f"{deaths:,} deaths in {days:,} person-days",
            }
        )
    assert (
        sum(by_day[d]["deaths"] + by_day[d]["noMatchDeaths"] for d in range(7)) == 1663
    )
    assert by_day[0]["deaths"] == 61
    result = [
        {
            "tab": "First week",
            "title": "All-cause death rates by day since the latest dose",
            "scope": "Czechia · Dec 2020–2022 · All ages, Pfizer, Moderna and AstraZeneca · Crude rates",
            "unit": "Deaths per million person-days",
            "kind": "line",
            "decimals": 1,
            "rows": daily,
            "note": "Day 0 can be a partial day. Same-day event order is unknown. Illness can delay vaccination. Timing cannot establish cause.",
            "source": "ÚZIS · Daily records, Palacký University copy",
            "url": timing["source"]["url"],
        }
    ]

    # Bins of dose-to-test delay do not overlap. The pooled earlier-dose
    # estimate also appears in the source at lag 0 and must be omitted.
    for endpoint, tab, title in (
        (0, "ICU", "COVID-19 intensive care by dose-to-test interval"),
        (1, "Deaths", "All-cause mortality by dose-to-test interval"),
    ):
        rows = []
        for row in _unpack(cases):
            if (
                row["endpoint"] != endpoint
                or row["year"]
                or row["product"]
                or not row["lag"]
            ):
                continue
            assert abs(row["vPer1000"] / row["uPer1000"] - row["ratio"]) < 1e-6
            rows.append(
                _point(
                    cases["labels"][3][row["lag"]],
                    row,
                    f"{row['vPer1000']:.2f} vs {row['uPer1000']:.2f} per 1,000 matched cases",
                )
            )
        assert len(rows) == 5
        result.append(
            {
                "tab": tab,
                "title": title,
                "scope": "Czechia · 2021–23 · First reported infections · Test week and next 3 weeks",
                "unit": "Risk ratio vs unvaccinated",
                "kind": "interval",
                "reference": 1,
                "decimals": 2,
                "rows": rows,
                "note": "Same-week dose and test order is unknown. Follow-up is unverified. These data cannot identify antibody effects.",
                "source": "NZIP · Weekly records, archived copy",
                "url": cases["source"]["url"],
            }
        )

    # Test how censoring at another dose changes the first-dose estimate.
    def first_dose(series):
        return {
            (r["from"], r["to"]): r
            for r in _unpack({"columns": timing["columns"], "rows": series})
            if (r["brand"], r["dose"], r["age"], r["sex"]) == (0, 1, 4, 0)
        }

    latest = first_dose(timing["rows"])
    follow = first_dose(timing["follow"])
    sensitivity = []
    for label, study in (("Stop at next dose", latest), ("Keep following", follow)):
        row = study[28, 55]
        sensitivity.append(
            _point(label, row, f"{row['days']:,} matched person-days after dose one")
        )
    assert [round(r["value"], 2) for r in sensitivity] == [1.26, 0.57]
    result.append(
        {
            "tab": "Follow-up",
            "title": "First-dose mortality under two follow-up rules",
            "scope": "Czechia · Ages 87–101 in 2021 · Days 28–55 after dose one · All causes, Dec 2020–2022",
            "unit": "Rate ratio vs unvaccinated",
            "kind": "interval",
            "reference": 1,
            "decimals": 2,
            "rows": sensitivity,
            "note": "Following people past dose two changes the estimate. Neither rule verifies continuous observation or a causal effect.",
            "source": "ÚZIS · Daily records, Palacký University copy",
            "url": timing["source"]["url"],
        }
    )
    return result


def _cardiac(data):
    tables = _read(data, "causes/tables")
    url = {item["name"]: item["url"] for item in tables["sources"]}
    measure = {
        "kind": "interval",
        "reference": 1,
        "unit": "Relative incidence",
        "decimals": 2,
    }
    result = []
    for order, product in enumerate(("mRNA", "not mRNA or unknown")):
        selected = [
            r
            for r in tables["england"]
            if r["table"] == 9
            and r["period"] == "Weeks 1-12"
            and r["product"] == product
            and r["group"] in ("Male", "Female")
            and r["dose"] in ("First", "Second")
        ]
        rows = [
            _point(
                f"{r['group']} · dose {1 if r['dose'] == 'First' else 2}",
                r,
                f"ONS table 9, row {r['row']} · Cardiac code on death certificate",
            )
            for r in sorted(selected, key=lambda x: (x["group"], x["dose"]))
        ]
        assert len(rows) == 4 and rows[0]["value"] == (0.87, 3.52)[order]
        result.append(
            {
                **measure,
                "tab": ("England · mRNA", "England · Other")[order],
                "title": (
                    "Cardiac deaths after mRNA vaccination",
                    "Cardiac deaths after non-mRNA or unknown doses",
                )[order],
                "scope": "England · Ages 12–29 · Weeks 1–12 vs later weeks · 2020–22",
                "note": (
                    "Weeks follow ONS definitions. Day-zero classification is unclear. Health and eligibility differ across groups.",
                    "The highest estimate rests on 15 deaths. The group includes unknown products and clinically vulnerable people.",
                )[order],
                "source": "ONS · Table 9, cardiac deaths",
                "url": url["ons.xlsx"],
                "rows": rows,
            }
        )
    florida = [
        _point(
            f"{r['sex']} {r['age']}",
            r,
            f"{r['early']} deaths on days 0–27 and {r['late']} on days 28–174",
        )
        for r in tables["florida"]
        if r["product"] == "mRNA" and r["age"] != ">18"
    ]
    assert len(florida) == 6 and florida[0]["value"] == 1.84
    result.append(
        {
            **measure,
            "tab": "Florida",
            "title": "Cardiac deaths after the last mRNA dose",
            "scope": "Florida · Adult age groups as published · Days 0–27 vs 28–174 · Cardiac code anywhere on certificate",
            "note": "Selecting the last dose can bias estimates. The study excluded booster recipients and documented infections.",
            "source": "Florida · Tables 2–3, archived report",
            "url": url["florida.pdf"],
            "rows": florida,
        }
    )
    us = [
        _point(
            f"{r['product']} · dose {r['dose']}",
            r,
            "Dose one follow-up stops at dose two",
        )
        for r in tables["us"]
        if r["outcome"] == "Cardiac" and r["days"] == 28
    ]
    assert len(us) == 4 and us[0]["value"] == 0.45
    result.append(
        {
            **measure,
            "tab": "US sites",
            "title": "Deaths with an underlying cardiac cause",
            "scope": "Six US surveillance sites · Days 0–27 after each dose vs other time in the same people",
            "note": "Illness may delay vaccination. The sample could not resolve the Florida finding in younger men.",
            "source": "Xu et al. · Table 5",
            "url": url["vsd.pdf"],
            "rows": us,
        }
    )
    return result


def _authors(data):
    austria = _read(data, "authors/austria")
    series = _read(data, "authors/breakthrough")
    ifr = _read(data, "authors/ifr")
    doses = []
    for row in austria["rows"]:
        value, lo, hi = row["corrected"]
        assert row["covidDeaths"] + row["nonCovidDeaths"] == row["deaths"]
        doses.append(
            {
                "label": f"Dose {row['dose']}",
                "value": value,
                "lo": lo,
                "hi": hi,
                "detail": f"{row['deaths']} deaths in the vaccinated group",
            }
        )
    assert [r["value"] for r in doses] == [0.33, 0.24, 0.30, 0.44]
    assert len(series["models"]) == 4 and series["models"][-1]["ratio"] == 0.319862
    delays = [
        {
            "label": (
                series["labels"][5][r["delay"]] + " days"
                if r["delay"] < 5
                else "Unknown"
            ),
            "value": r["cases"],
        }
        for r in _unpack(series)
        if r["delay"]
        and r["product"] == 2
        and not any(r[k] for k in ("age", "cohort", "sex", "dose"))
    ]
    assert [r["value"] for r in delays] == [155, 211, 201, 259, 330]
    younger = [r for r in ifr["summary"] if r["study"] == "Pezzullo et al."]
    assert [round(r["withFive"], 3) for r in younger] == [0.034, 0.095]
    return [
        {
            "tab": "Austria",
            "title": "Two-week all-cause mortality by dose",
            "scope": "Austria · Previously infected adults · From injection day vs matched unvaccinated controls · 2021–23",
            "unit": "Hazard ratio",
            "kind": "interval",
            "reference": 1,
            "decimals": 2,
            "rows": doses,
            "note": "Matched separately by dose. Illness may delay vaccination. Missing control totals prevent independent reconstruction.",
            "source": "Riedmann et al. · Corrected table 3",
            "url": austria["sources"][1]["url"],
        },
        {
            "tab": "Marseille",
            "title": "Death odds as the adjustment changes",
            "scope": "Marseille · 11,624 Alpha or Delta cases · Jan–Aug 2021 · Any dose vs no recorded dose",
            "unit": "Odds ratio",
            "kind": "interval",
            "reference": 1,
            "decimals": 2,
            "rows": [
                _point(label, r, r["label"] + " model")
                for label, r in zip(
                    ("Crude", "Age", "Age + sex", "+ variant"),
                    series["models"],
                    strict=True,
                )
            ],
            "note": "Each model adds a factor to the previous model. Health and testing may bias estimates. Death dates are missing.",
            "source": "Fournier et al. · Supplementary table 1, recalculated",
            "url": series["source"]["article"],
        },
        {
            "tab": "Test timing",
            "title": "Time from latest dose to positive test",
            "scope": "Marseille · 1,156 vaccinated cases across variants · Jan–Aug 2021",
            "unit": "Positive cases",
            "kind": "bars",
            "decimals": 0,
            "rows": delays,
            "note": "Intervals end on the test date. No day-zero interval was recorded. The 330 unknown delays prevent a complete count.",
            "source": "Fournier et al. · Supplementary table 1",
            "url": series["source"]["article"],
        },
        {
            "tab": "Fatality",
            "title": "Median infection fatality by antibody loss assumption",
            "scope": "29 countries · 31 pre-vaccine surveys · Median across countries within each age group",
            "unit": "Deaths per 100 infections",
            "kind": "bars",
            "decimals": 3,
            "legend": ["No extra loss", "5% monthly loss"],
            "rows": [
                {
                    "label": f"Ages {r['group']}",
                    "value": r["withoutWaning"],
                    "secondary": r["withFive"],
                }
                for r in younger
            ],
            "note": "The age groups overlap. The loss assumption applies where relevant and affects the estimated number infected.",
            "source": "Pezzullo et al. · Table 1 and supplement",
            "url": next(
                b["source"]
                for b in _read(data, "claims/benchmarks")
                if b["id"] == "ifr"
            ),
        },
    ]


def charts(data: Path) -> dict:
    return {
        "timing-and-ade": _timing(data),
        "causes-of-death": _cardiac(data),
        "ioannidis-and-raoult": _authors(data),
    }
