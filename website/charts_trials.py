"""Public chart views derived from the versioned trial and cohort aggregates."""

import json
from pathlib import Path


def _index(rows):
    by_id = {r["id"]: r for r in rows}
    assert len(by_id) == len(rows)
    return by_id


def _source(doc, ref):
    url = _index(doc["sources"])[ref]["url"]
    assert url.startswith("https://")
    return url


def _pair(label, counts, detail):
    first, second = counts
    return {"label": label, "value": first, "secondary": second, "detail": detail}


def _ci(label, row, detail):
    assert row["low"] <= row["value"] <= row["high"]
    return {
        "label": label,
        "value": round(row["value"], 1),
        "lo": round(row["low"], 1),
        "hi": round(row["high"], 1),
        "detail": detail,
    }


def _trial_audit(load):
    aggregates = load("dossiers/aggregates")
    assert aggregates["arm_order"] == ["vaccine", "placebo"]
    exposed = aggregates["pfizer"]["age16plus"]
    reasons = {
        "doses": "Dosing",
        "deviations": "Other deviations",
        "early_disclosure": "Early unblinding",
        "eligibility": "Eligibility",
        "site": "Site oversight",
    }
    assert set(exposed["sole_reason"]) == set(reasons)
    assert exposed["any_reason"]["deviations"] == [240, 58]
    for i, n in enumerate(exposed["excluded"]):
        unique = sum(v[i] for v in exposed["sole_reason"].values())
        assert unique + exposed["multiple_reasons"][i] == n
    pfizer = {
        "tab": "Pfizer",
        "title": "Reasons for exclusion from the efficacy analysis",
        "scope": "Ages 16+ · 22,085 vaccine and 22,080 placebo assignments · March 2021 cutoff",
        "unit": "Participants with each reason",
        "note": "People can have several reasons. In total, 949 vaccine and 780 placebo assignments were excluded.",
        "source": "FDA clinical review · Table 12, p. 41",
        "url": _source(load("dossiers/pfizer"), "pfizer-clinical"),
        "kind": "bars",
        "legend": ["Vaccine", "Placebo"],
        "decimals": 0,
        "rows": [],
    }
    assert exposed["randomized"] == [22085, 22080]
    assert exposed["excluded"] == [949, 780]
    for key, label in reasons.items():
        v, c = exposed["sole_reason"][key]
        pfizer["rows"].append(
            _pair(
                label,
                exposed["any_reason"][key],
                f"Sole reason in {v} vaccine and {c} placebo assignments.",
            )
        )

    moderna = aggregates["moderna"]
    assert moderna["COVIDA"]["proxy_censored"] == [55, 744]
    assert moderna["COVIDSVA"]["proxy_censored"] == [2, 106]
    cove_report = load("dossiers/moderna")
    assert (
        "55/14,287 and 744/14,164"
        in _index(cove_report["findings"])["moderna-missing-tests"]["evidence"]
    )
    cove = {
        "tab": "Moderna",
        "title": "Cases in the blinded efficacy analysis",
        "scope": "COVE · 14,287 vaccine and 14,164 placebo · ≥14 days after dose two · through 26 March 2021",
        "unit": "COVID-19 cases",
        "note": "Severe cases are a subset of symptomatic cases. Accounting for earlier silent infections reproduces the totals.",
        "source": "FDA clinical review · Tables 15 & 20",
        "url": _source(cove_report, "moderna-clinical"),
        "kind": "bars",
        "legend": ["Vaccine", "Placebo"],
        "decimals": 0,
        "rows": [],
    }
    for key, label in [("COVIDA", "Symptomatic"), ("COVIDSVA", "Severe")]:
        v, c = moderna[key]["uncensored"]
        cove["rows"].append(
            _pair(
                label,
                moderna[key]["proxy_censored"],
                f"Before that adjustment, {v} vaccine and {c} placebo cases.",
            )
        )

    az = load("dossiers/az")
    evidence = _index(az["findings"])["az-hospital"]["evidence"]
    # This audit records these two counts in the narrative.
    assert "severe counts were 0 versus 8" in evidence
    assert "Admissions were 1 versus 8" in evidence
    updated = _index(az["findings"])["az-updated"]["evidence"]
    assert (
        "17,662 vaccine recipients" in updated and "8,550 placebo recipients" in updated
    )
    azd = {
        "tab": "AstraZeneca",
        "title": "Severe disease and admission were separate outcomes",
        "scope": "AZD1222 · 17,662 vaccine and 8,550 placebo · primary analysis · 2021",
        "unit": "Participants with the outcome",
        "note": "Groups differed in size. The vaccine-arm admission followed a treatment reaction and did not meet severity criteria.",
        "source": "AZD1222 trial · pp. 10–11",
        "url": _source(az, "az-primary-paper"),
        "kind": "bars",
        "legend": ["Vaccine", "Placebo"],
        "decimals": 0,
        "rows": [
            _pair("Severe or critical", [0, 8], "Key secondary endpoint."),
            _pair(
                "Admitted",
                [1, 8],
                "Exploratory endpoint. The two outcomes may overlap.",
            ),
        ],
    }
    return [pfizer, cove, azd]


def _outcomes(load):
    england = load("outcomes/effectiveness")
    estimates = _index(england["estimates"])
    views = []
    for product in ("Pfizer", "Moderna"):
        rows = []
        for start in (2, 5, 10, 15, 20, 25):
            d, o = [
                estimates[f"effectiveness-eng-{product.lower()}-{variant}-{start}"]
                for variant in ("delta", "omicron")
            ]
            assert d["window"] == o["window"] and d["measure"] == o["measure"] == "VE"
            assert d["dose"] == o["dose"] == "Dose 2"
            detail = (
                f"95% CI · Delta {d['low']:.1f}–{d['high']:.1f}% · "
                f"Omicron {o['low']:.1f}–{o['high']:.1f}%"
            )
            rows.append(_pair(d["window"], [d["value"], o["value"]], detail))
        views.append(
            {
                "tab": product,
                "title": f"{product} effectiveness against symptomatic COVID-19",
                "scope": "England · adults tested after symptoms · time since dose two · Nov 2021 – Jan 2022",
                "unit": "Adjusted effectiveness (%)",
                "note": "Compared with unvaccinated testers. Age, exposure and prior infections can differ across time groups.",
                "source": "Andrews et al. · Table 3",
                "url": _source(england, "effectiveness-andrews"),
                "kind": "bars",
                "legend": ["Delta", "Omicron"],
                "decimals": 1,
                "rows": rows,
            }
        )
    assert [r["secondary"] for r in views[0]["rows"]] == [
        65.5,
        48.7,
        30.1,
        15.4,
        11.5,
        8.8,
    ]

    france = load("outcomes/severe")
    estimates = _index(france["estimates"])
    for key, tab, endpoint, table in (
        ("admit", "Admissions", "COVID-19 hospital admission", 2),
        ("death", "Deaths", "in-hospital COVID-19 death", 3),
    ):
        rows = []
        for product, label in (
            ("pfizer", "Pfizer"),
            ("moderna", "Moderna"),
            ("az", "AstraZeneca"),
        ):
            item = estimates[f"severe-fr-{key}-{product}"]
            assert item["measure"] == "VE" and item["window"] == "≥14 days after dose 2"
            count = item["design"].split("(vaccinated first).")[0].split(". ")[-1]
            rows.append(_ci(label, item, count + "(vaccinated first)."))
        views.append(
            {
                "tab": tab,
                "title": f"Effectiveness against {endpoint}",
                "scope": "France · ages 50+ · ≥14 days after dose two · through August 2021",
                "unit": "Adjusted effectiveness (%)",
                "note": "Each group had its own matched unvaccinated controls. Differences in follow-up limit product comparisons.",
                "source": f"Bouillon et al. · Table {table}",
                "url": _source(france, "severe-fr"),
                "kind": "interval",
                "decimals": 0,
                "rows": rows,
            }
        )
    assert [r["value"] for r in views[-1]["rows"]] == [91, 96, 88]
    return views


def _day_zero(trials):
    views = []
    for c in trials["cohorts"]:
        rows = {
            r["window"]: r
            for r in c["rows"]
            if r["group"] == "Main"
            and all(r[k] == "All" for k in ("age", "sex", "prior", "health"))
        }
        total = rows["Blinded"]
        windows = ["0", "1–6", "7–13", "14–27", "28+"]
        assert [total["vDeaths"], total["cDeaths"]] == [16, 15]
        for k in ("vDeaths", "cDeaths", "vDays", "cDays"):
            assert sum(rows[w][k] for w in windows) == total[k]
        data = []
        for w in windows:
            r = rows[w]
            data.append(
                _pair(
                    "Day 0" if w == "0" else "Days " + w,
                    [r["vDeaths"], r["cDeaths"]],
                    f"Person-days · {r['vDays']:,} vaccine and {r['cDays']:,} placebo.",
                )
            )
        views.append(
            {
                "tab": c["product"],
                "title": "All-cause deaths from the first injection",
                "scope": f"{c['trial']} · {total['vN'] + total['cN']:,} recipients by assigned arm · {c['period']}",
                "unit": "Deaths during blinded follow-up",
                "note": "16 vaccine and 15 placebo deaths overall. Windows differ in length and the counts alone cannot establish cause.",
                "source": f"{c['product']} · FDA trial data (ADSL)",
                "url": _source(trials, c["refs"][0]["id"]),
                "kind": "bars",
                "legend": ["Vaccine", "Placebo"],
                "decimals": 0,
                "rows": data,
            }
        )
    return views


def _risks(load):
    data = load("comparison/review")
    series = _index(data["series"])
    omicron = series["review-ifr-omicron-30"]
    deaths = [
        _ci(r["age"], r, "Estimated infections from a blood donor antibody survey.")
        for r in omicron["rows"]
        if r["sex"] == "Both" and r["age"] != "17–72"
    ]
    assert [r["value"] for r in deaths] == [16, 41, 76, 151]
    denmark = {
        "tab": "Infection",
        "title": "Deaths within 30 days of a positive PCR test",
        "scope": "Denmark · Omicron · no recorded condition in 12 diagnosis groups · Jan–Mar 2022",
        "unit": "Deaths per million infections",
        "note": "Some deaths may be unrelated to infection. Vaccination was widespread and some medical histories were missing.",
        "source": "Erikstrup et al. · Table 3",
        "url": _source(data, "review-denmark-omicron"),
        "kind": "interval",
        "decimals": 0,
        "rows": deaths,
    }

    korea = load("comparison/korea")
    by_age = _index(korea["series"])["korea-age"]
    cases = [
        _ci(r["age"], r, f"{r['events']:,} cases in {r['base']:,} vaccinated people.")
        for r in by_age["rows"]
        if r["sex"] == "Both" and r["age"] != "All ages"
    ]
    assert len(cases) == 7 and round(cases[0]["value"], 1) == 37.6
    myocarditis = {
        "tab": "Myocarditis",
        "title": "Adjudicated myocarditis after vaccination",
        "scope": "South Korea · days 0–42 · all products and doses · Feb–Dec 2021",
        "unit": "Cases per million vaccinated",
        "note": "This registry includes mixed health histories and has no unvaccinated comparison. Some cases may go unreported.",
        "source": "Cho et al. · Table 2",
        "url": _source(korea, "korea-myocarditis"),
        "kind": "interval",
        "decimals": 1,
        "rows": cases,
    }

    school = series["review-open"]
    labels = {
        "COVID-19 hospitalisation": "COVID admission",
        "COVID-19 critical care": "COVID critical care",
        "Non-COVID death": "Non-COVID death",
        "Pericarditis": "Pericarditis",
        "Myocarditis": "Myocarditis",
    }
    changes = []
    for r in school["rows"]:
        if r["age"] != "12–15" or r["dose"] != "1" or r["value"] is None:
            continue
        assert r["base"] == r["controlBase"] == 410463
        changes.append(
            _ci(
                labels[r["group"]],
                r,
                "410,463 per group. The study excluded clinical vulnerability.",
            )
        )
    assert [r["value"] for r in changes] == [-114, -24, 51, 31, 8]
    teens = {
        "tab": "Adolescents",
        "title": "How did risk differ after the first Pfizer dose?",
        "scope": "England · ages 12–15 · first dose vs unvaccinated at entry · first 20 weeks from assignment",
        "unit": "Risk difference per million",
        "note": "Negative means fewer events in the vaccinated group. Sparse events limit precision. COVID death had no estimate.",
        "source": "Andrews et al. · OpenSAFELY, Table 2",
        "url": _source(data, "review-open"),
        "kind": "interval",
        "reference": 0,
        "decimals": 0,
        "rows": changes,
    }
    return [denmark, myocarditis, teens]


def charts(data: Path) -> dict:
    def load(name):
        return json.loads((data / (name + ".json")).read_text(encoding="utf-8"))

    return {
        "vaccine-audit": _trial_audit(load),
        "real-world-outcomes": _outcomes(load),
        "day-zero-mortality": _day_zero(load("dayzero/trials")),
        "covid-vaccine-comparison": _risks(load),
    }
