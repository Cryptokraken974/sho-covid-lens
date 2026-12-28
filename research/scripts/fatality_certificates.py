"""Rebuild England and Wales certificate evidence from archived ONS tables (openpyxl).

Workbook row and column coordinates in this script are 1-based. No age or
condition joins across different ONS tables, editions, or registration periods.
"""

import json
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter as col

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/fatality"
OUT = ROOT / "data/fatality/certificates.json"
ONS = "https://www.ons.gov.uk/file?uri=/peoplepopulationandcommunity/birthsdeathsandmarriages/deaths/datasets/"
PRE = "preexistingconditionsofpeoplewhodiedduetocovid19englandandwales/"
FILES = {
    "pre-quarter22023": PRE
    + "quarter22023/deathsduetocovid19preexisitingconditionsq22023.xlsx",
    "pre-quarter12023": PRE
    + "quarter12023/deathsduetocovid19preexisitingconditionsq120231.xlsx",
    "pre-quarter42022": PRE
    + "quarter42022/deathsduetocovid19preexisitingconditionsq42022.xlsx",
    "pre-quarter32022": PRE + "quarter32022/duetocovid19preexisitingconditionsq3.xlsx",
    "pre-quarter22022": PRE
    + "quarter22022/deathsduetocovid19preexisitingconditionsq2202222072022161924.xlsx",
    "pre-quarter12022": PRE
    + "quarter12022/deathsduetocovid19preexisitingconditions.xlsx",
    "pre-2021final": PRE + "2021final/preexistingconditions2021final4.xlsx",
    "due-2021": "deathsduetocovid19registeredinenglandandwales2020/2021/covid2021reftables1.xlsx",
    "one-july2023": "singleyearofageandaverageageofdeathofpeoplewhosedeathwasduetoorinvolvedcovid19/july2023/coviddeathsbyagejuly2023.xlsx",
}
QUARTERS = {
    "2022q1": "Jan–Mar 2022",
    "2022q2": "Apr–Jun 2022",
    "2022q3": "Jul–Sep 2022",
    "2022q4": "Oct–Dec 2022",
    "2023q1": "Jan–Mar 2023",
    "2023q2": "Apr–Jun 2023",
}
SEXES = ("Both", "Male", "Female")
BANDS = ("All ages", "0–64", "65+")
BURDEN = {
    6: "None recorded",
    0: "1 condition",
    1: "2 conditions",
    2: "3 conditions",
    3: "4 conditions",
    4: "5+ conditions",
}
ANNUAL = "pre-2021final"
GROUPED = "due-2021"
SINGLE = "one-july2023"
PREFIX = "certificates-"
DUE = "Registered deaths with COVID-19 as underlying cause (U07.1, U07.2 or U10.9)."
MENTION = "Death certificates mentioning COVID-19 anywhere, including underlying causes and post-COVID code U09.9."
REGISTRATIONS = "England and Wales registrations including non-residents. Vaccination status unavailable in these tables."
CERT_RULE = "ONS counts the last Part I condition only when it clearly preceded COVID-19, plus Part II contributors. R53 and R54 are excluded."
SOURCES, SERIES, FINDINGS = [], [], []


def tables(key, title, *names):
    filename = PREFIX + key + ".xlsx"
    book = openpyxl.load_workbook(RAW / filename, read_only=True, data_only=True)
    date = datetime.strptime(book.worksheets[0]["A4"].value, "Released: %d %B %Y")
    SOURCES.append(
        {
            "id": PREFIX + key,
            "title": title,
            "issuer": "Office for National Statistics",
            "date": date.date().isoformat(),
            "url": ONS + FILES[key],
            "file": filename,
        }
    )
    data = [[None] + [(None, *r) for r in book[name].values] for name in names]
    book.close()
    return data


def ref(key, at):
    return {"id": PREFIX + key, "at": at}


def share(age, sex, deaths, base, at, condition="All"):
    assert type(deaths) is int and type(base) is int and 0 <= deaths <= base
    return {
        "age": age,
        "sex": sex,
        "condition": condition,
        "value": 100 * deaths / base if base else None,
        "low": None,
        "high": None,
        "base": base,
        "deaths": deaths,
        "at": at,
        "note": "No certificates mentioned COVID-19 in this group." if not base else "",
    }


def add(
    key,
    title,
    period,
    rows,
    source,
    location,
    numerator,
    denominator,
    method,
    limitations,
    population=REGISTRATIONS,
    rate=False,
):
    assert len({(r["age"], r["sex"], r["condition"]) for r in rows}) == len(rows)
    SERIES.append(
        {
            "id": PREFIX + key,
            "title": title,
            "study": "ONS death registrations",
            "country": "England and Wales",
            "period": period,
            "population": population,
            "numerator": numerator,
            "denominator": denominator,
            "measure": "Population rate" if rate else "Death share",
            "unit": "per 100,000" if rate else "%",
            "interval": "95% CI" if rate else "Not reported",
            "method": method,
            "limitations": limitations,
            "refs": [
                ref(source, location),
                ref(source, "Definitions and Notes worksheets"),
            ],
            "rows": rows,
        }
    )


def preexisting(period, source, named, burden):
    annual = source == ANNUAL
    year = int(period[:4])
    label = QUARTERS.get(period, period)
    top = 30 if annual else 20
    named_tab, burden_tab = ("1a", "2a") if annual else ("1", "2")
    names, counts = [], []
    for s, sex in enumerate(SEXES if annual else ("Both",)):
        j = 7 + 68 * s + 33 * (2021 - year) if annual else 6
        i = 5 + 8 * s + 24 * (2021 - year) if annual else 5
        if annual:
            assert named[j][1] == burden[i][1] == year
            assert burden[i][2] == ("Persons", "Males", "Females")[s]
        assert (
            "All deaths" in named[j][1 + annual] or "All COVID" in named[j][1 + annual]
        )
        for age, x in zip(BANDS, (3, 4, 5) if annual else (4, 2, 3)):
            y = x + annual
            total = named[j][x]
            base = sum(burden[i + offset][y] for offset in BURDEN)
            assert named[j + top + 1][x] == burden[i + 6][y]
            if not annual:
                assert total == base
            if age == "All ages" and sex == "Both":
                assert total - base == {"2020": 23, "2021": 4}.get(period, 0)
            for offset, condition in BURDEN.items():
                addr = f"{burden_tab} · {col(y)}{i + offset} / sum of {col(y)}{i}–{i + 4} and {col(y)}{i + 6}"
                row = share(age, sex, burden[i + offset][y], base, addr, condition)
                if offset == 6:
                    assert (
                        abs(row["value"] - burden[i + 7][y] * (1 if annual else 100))
                        <= 0.050001
                    )
                counts.append(row)
            for k in [*range(j + 1, j + top + 1), j + top + 2]:
                name = named[k][1 + annual]
                # ONS varies punctuation by quarter. Retain the published category.
                name = (
                    name.replace("Symptoms signs", "Symptoms, signs")
                    .replace("trachea bronchus", "trachea, bronchus")
                    .replace("lymphoid haematopoietic", "lymphoid, haematopoietic")
                )
                if k == j + top + 2:
                    assert "none ranked" in name
                    name = f"Only conditions outside the top {top}"
                row = share(
                    age,
                    sex,
                    named[k][x],
                    total,
                    f"{named_tab} · {col(x)}{k} / {col(x)}{j}",
                    name,
                )
                assert (
                    abs(row["value"] - named[k][x + 3] * (1 if annual else 100))
                    <= 0.050001
                )
                names.append(row)
    for data in (names, counts):
        lookup = {(r["condition"], r["sex"], r["age"]): r["deaths"] for r in data}
        for (c, s, a), n in lookup.items():
            if a == "All ages":
                assert n == lookup[c, s, "0–64"] + lookup[c, s, "65+"]
            if (
                s == "Both"
                and (c, "Male", a) in lookup
                and (c, "Female", a) in lookup
                and not c.startswith("Only conditions")
            ):
                assert n == lookup[c, "Male", a] + lookup[c, "Female", a]

    population = (
        "Non-neonatal deaths (age over 28 days) due to COVID-19. " + REGISTRATIONS
    )
    exclusions = (
        "ONS excludes ambiguous certificate sequences here. "
        if annual or period >= "2022q3"
        else ""
    )
    if annual:
        exclusions += (
            "This removes "
            + ("23" if year == 2020 else "4")
            + " registrations relative to the named table. "
        )
    status = "" if annual else "Quarterly release. Later totals can differ. "
    add(
        "burden-" + period,
        "Number of pre-existing conditions · " + label,
        label,
        counts,
        source,
        f"Sheet {burden_tab} · {label}, counts and no-condition proportion",
        "Deaths due to COVID-19 with the selected number of recorded pre-existing conditions.",
        "Sum of the six mutually exclusive counts in the same age and sex group.",
        CERT_RULE + " " + exclusions.strip(),
        status
        + "A blank history cannot establish prior good health. The certificate records contributors to death and may omit unrelated diagnoses.",
        population,
    )
    add(
        "named-" + period,
        "Recorded conditions · " + label,
        label,
        names,
        source,
        f"Sheet {named_tab} · {label}, top {top} and residual group",
        "Deaths due to COVID-19 with this recorded pre-existing category.",
        "All deaths due to COVID-19 in this table for the age and sex group.",
        CERT_RULE
        + f" ONS lists the {top} most frequent categories for each reported sex group, then splits them by age.",
        status
        + "One death can appear in several categories. These include symptoms and injuries. An unlisted condition can fall below the ranking cutoff. Shares cannot establish mortality risk among people with each condition.",
        population,
    )


def grouped():
    due, mentions = tables(
        GROUPED,
        "Deaths due to COVID-19 registered in England and Wales · 2020 and 2021",
        "2a",
        "2b",
    )
    for year in ("2020", "2021"):
        rows, rates = [], []
        j = 7 + 63 * (2021 - int(year))
        for s, sex in enumerate(SEXES):
            x = 4 + 5 * s
            for tab in (due, mentions):
                assert tab[j][x] == sum(tab[k][x] for k in range(j + 1, j + 21))
            for k in range(j, j + 21):
                assert due[k][1:4] == mentions[k][1:4]
                assert due[k][1:3] == (int(year), "England and Wales")
                assert all(t[k][4] == t[k][9] + t[k][14] for t in (due, mentions))
                age = (
                    due[k][3]
                    .replace(" to ", "–")
                    .replace("Under 1", "<1")
                    .replace(" and over", "+")
                )
                deaths, value, flag, low, high = due[k][x : x + 5]
                rows.append(
                    share(age, sex, deaths, mentions[k][x], f"2a / 2b · {col(x)}{k}")
                )
                note = ""
                if value == "[x]":
                    assert low == high == "[x]" and deaths < 10
                    value = low = high = None
                    note = "ONS withheld the rate for fewer than 10 deaths."
                else:
                    assert low <= value <= high
                    if flag == "[u]":
                        note = (
                            "ONS flags this rate as unreliable (fewer than 20 deaths)."
                        )
                rates.append(
                    {
                        "age": age,
                        "sex": sex,
                        "condition": "All",
                        "deaths": deaths,
                        "base": None,
                        "value": value,
                        "low": low,
                        "high": high,
                        "at": f"2a · {col(x)}{k}:{col(x + 4)}{k}",
                        "note": note,
                    }
                )
        add(
            "underlying-" + year,
            "Underlying cause among mentions · " + year,
            year,
            rows,
            GROUPED,
            f"Sheets 2a and 2b · rows {j}–{j + 20}",
            DUE,
            MENTION,
            "Divide deaths due to COVID-19 by those involving it in the same registration year, age and sex group.",
            "A contributing cause can matter even when another condition initiated the fatal sequence. Small denominators make percentages unstable.",
        )
        add(
            "rates-" + year,
            "Mortality per 100,000 · " + year,
            year,
            rates,
            GROUPED,
            f"Sheet 2a · rows {j}–{j + 20}",
            DUE,
            "General population per 100,000. ONS does not list the population count in this table.",
            "ONS annual rates by age and sex, with published 95% confidence limits. All ages uses the 2013 European Standard Population.",
            "These population rates reflect the chance of infection as well as severity. Do not divide death counts by the standardised rate to infer a population.",
            rate=True,
        )


def single():
    (data,) = tables(
        SINGLE,
        "Deaths due to or involving COVID-19 by single year of age · July 2023 edition",
        "1",
    )
    assert data[4][3:] == (
        "Aged under 1",
        *(f"Aged {i}" for i in range(1, 105)),
        "Aged 105 and over",
        "Total",
    )
    periods = {
        "2020": "Mar–Dec 2020",
        "2021": "2021",
        "2022": "2022",
        "2023h1": "Jan–Jun 2023",
    }
    months = {key: [] for key in periods}
    # Exclude July 2023 to end at the last full quarter in the condition tables.
    for i in range(8, 128, 3):
        a, b, c = data[i : i + 3]
        assert a[1] == b[1] == c[1].replace("Februrary", "February")  # Sheet 1, A58
        assert (a[2], b[2], c[2]) == (
            "All causes",
            "Involving COVID-19",
            "Due to COVID-19",
        )
        assert all(sum(r[3:-1]) == r[-1] for r in (a, b, c))
        assert all(d <= m <= t for t, m, d in zip(a[3:], b[3:], c[3:]))
        month = datetime.strptime(a[1], "%B %Y")
        assert month.year * 12 + month.month == 2023 * 12 + 6 - (i - 8) // 3
        months["2023h1" if month.year == 2023 else str(month.year)].append(i)
    for key, index in months.items():
        rows = []
        loc = f"Sheet 1 · rows {min(index)}–{max(index) + 2}"
        for age, x in [
            ("All ages", 109),
            ("<1", 3),
            *((str(i), i + 3) for i in range(1, 105)),
            ("105+", 108),
        ]:
            due = sum(data[i + 2][x] for i in index)
            mention = sum(data[i + 1][x] for i in index)
            rows.append(
                share(age, "Both", due, mention, f"{loc} · {col(x)} · due / involving")
            )
        status = "Provisional counts in this edition. " if key >= "2022" else ""
        add(
            "single-" + key,
            "Underlying cause by single age · " + periods[key],
            periods[key],
            rows,
            SINGLE,
            loc,
            DUE,
            MENTION,
            "Sum monthly counts for each age before dividing. Deaths are grouped by registration date. The last age group includes everyone aged 105 and older.",
            status
            + "Zero mentions leave the share undefined. Small counts give unstable percentages. Single ages cannot be linked to the broad pre-existing condition groups.",
        )


def audit():
    rows = {s["id"].removeprefix(PREFIX): s["rows"] for s in SERIES}
    assert len(rows) == 24 and sum(len(r) for r in rows.values()) == 1832
    for field in ("deaths", "base"):
        for year in ("2020", "2021"):
            # Compare regrouped single-year totals with the published age bands.
            single_ages = rows["single-" + year][1:]
            grouped_ages = rows["underlying-" + year][:21]
            edges = [0, 1, *range(5, 91, 5), 106]
            for i, group in enumerate(grouped_ages[1:]):
                assert (
                    sum(r[field] for r in single_ages[edges[i] : edges[i + 1]])
                    == group[field]
                )
    for key, expected in {
        "single-2020": (73766, 81795),
        "single-2021": (67350, 77727),
        "single-2022": (22001, 33494),
        "single-2023h1": (7963, 11754),
        "burden-2020": (9409, 73743),
        "burden-2021": (9545, 67346),
        "named-2020": (18420, 73766),
        "named-2021": (14159, 67350),
    }.items():
        assert (rows[key][0]["deaths"], rows[key][0]["base"]) == expected
    assert [
        (r["deaths"], r["base"])
        for r in rows["burden-2021"]
        if r["condition"] == "None recorded" and r["sex"] == "Both"
    ] == [(9545, 67346), (2807, 10475), (6738, 56871)]
    assert (
        sum(rows["named-" + k][0]["base"] for k in QUARTERS if k.startswith("2022"))
        == 22310
    )
    assert (
        sum(rows["named-" + k][0]["base"] for k in QUARTERS if k.startswith("2023"))
        == 8063
    )


def finding(key, title, summary, evidence, interpretation, limitations, series, refs):
    FINDINGS.append(
        {
            "id": PREFIX + key,
            "title": title,
            "summary": summary,
            "evidence": evidence,
            "interpretation": interpretation,
            "limitations": limitations,
            "seriesIds": [PREFIX + s for s in series],
            "refs": refs,
        }
    )


def findings():
    finding(
        "none",
        "What does “none recorded” mean?",
        "In 2021, a larger share of deaths due to COVID-19 had no pre-existing condition recorded below age 65 than at older ages.",
        "England and Wales, 2021. Under 65, 2,807 of 10,475 (26.8%). Age 65+, 6,738 of 56,871 (11.8%). Overall, 9,545 of 67,346 (14.2%).",
        "These percentages describe people who died. To measure risk after infection we would need the number infected with and without prior conditions in each age group.",
        "The certificate captures conditions contributing to death. Prior illnesses can be absent. ONS excludes neonatal deaths and four certificates with ambiguous sequencing from this count.",
        ["burden-2021", "burden-2020"],
        [
            ref(ANNUAL, "2a · D5:F12, D29:F36 and 1a · C7:E7"),
            ref(ANNUAL, "Definitions 17–21 and Notes 1 and 6"),
        ],
    )
    finding(
        "categories",
        "A death can appear in several categories",
        "The most frequently recorded pre-existing category changed between 2020 and 2021.",
        "In England and Wales in 2020, dementia and Alzheimer’s disease appeared on 18,420 of 73,766 certificates (25.0%) and diabetes on 14,658 (19.9%). In 2021, diabetes appeared on 14,159 of 67,350 (21.0%) and dementia and Alzheimer’s on 11,623 (17.3%).",
        "The diabetes share rose while the count fell. Changes in the total deaths and age mix matter when comparing years.",
        "A certificate can include both conditions. These rankings cannot establish which disease caused more deaths or how many people had both diagnoses.",
        ["named-2020", "named-2021"],
        [ref(ANNUAL, "1a · B40:H42 and B7:H10, Notes 1–2")],
    )
    finding(
        "attribution",
        "When did COVID-19 initiate the fatal sequence?",
        "The share of certificates mentioning COVID-19 that assigned it as the underlying cause varied with the registration period.",
        "England and Wales. March–December 2020, 73,766 of 81,795 (90.2%). In 2021, 67,350 of 77,727 (86.6%). In the July 2023 edition, 22,001 of 33,494 for 2022 (65.7%) and 7,963 of 11,754 for January–June 2023 (67.7%).",
        "The broader count includes contributing causes and the post-COVID code U09.9. A different underlying cause does not establish that the infection was incidental.",
        "Counts for 2022 and 2023 are provisional in this edition. These certificates cannot isolate the effects of variants, vaccination or prior infection.",
        ["single-2020", "single-2021", "single-2022", "single-2023h1"],
        [
            ref(SINGLE, "1 · DE8:DE127, Definitions 11–21 and Notes 1–4"),
            ref(GROUPED, "2a and 2b · D7 and D70"),
        ],
    )
    finding(
        "release",
        "The quarterly totals do not reconcile across releases",
        "Using a different ONS release as the denominator would change the pre-existing condition shares.",
        "The four quarterly reports for 2022 count 8,769 + 5,192 + 4,175 + 4,174 = 22,310 deaths due to COVID-19. The July 2023 age workbook counts 22,001 for the same year, a gap of 309. For January–June 2023 the totals are 8,063 and 7,963, a gap of 100.",
        "Each result here uses the denominator supplied or reconstructed within its own table. The dashboard keeps the two sets of figures separate.",
        "The releases differ in timing and eligibility. The condition series excludes neonates and later quarters exclude line-order anomalies. The age workbook is provisional for both years. Aggregate data cannot explain the full gap or establish misreporting.",
        ["named-" + key for key in QUARTERS] + ["single-2022", "single-2023h1"],
        [ref("pre-quarter" + k[-1] + k[:4], "1 · D6 and Notes") for k in QUARTERS]
        + [ref(SINGLE, "1 · DE8:DE61 and Notes 1–4")],
    )


def main():
    grouped()
    single()
    annual = tables(
        ANNUAL,
        "Pre-existing conditions of people who died due to COVID-19 · final 2020 and 2021",
        "1a",
        "2a",
    )
    for year in ("2020", "2021"):
        preexisting(year, ANNUAL, *annual)
    for period, label in QUARTERS.items():
        key = "pre-quarter" + period[-1] + period[:4]
        preexisting(
            period,
            key,
            *tables(
                key,
                "Pre-existing conditions of people who died due to COVID-19 · " + label,
                "1",
                "2",
            ),
        )
    audit()
    findings()
    OUT.write_text(
        json.dumps(
            {"sources": SOURCES, "series": SERIES, "findings": FINDINGS},
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
