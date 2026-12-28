"""Recompute the older-age external comparisons from official, public aggregates.

Run from repository root with Python 3, openpyxl and Poppler pdftotext.
No individual records or guesses for suppressed cells enter the primary result.
"""

import calendar
import hashlib
import itertools
import json
import math
import re
import subprocess
from collections import defaultdict
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/older/external.json"
RAW = ROOT / "data/raw/older/external"
ONS = "peoplepopulationandcommunity/birthsdeathsandmarriages/deaths/"
DATES = "deathsoccurringbetween1april2021and31may2023"
CBS = "https://www.cbs.nl/-/media/_pdf/2022/25/"
FILES = [
    (
        "ons.xlsx",
        "ONS · Deaths by vaccination status, England, corrected Tables 2 and 4 and notes",
        f"https://www.ons.gov.uk/file?uri=/{ONS}datasets/deathsbyvaccinationstatusengland/{DATES}/referencetableaug2023.xlsx",
        "8756f708a76a267bad58fcf4582175d51ff4ae8a44f3a24d5dd767b5647af438",
    ),
    (
        "ons.html",
        "ONS · Linked mortality cohort and vaccination status definitions, section 4",
        f"https://www.ons.gov.uk/{ONS}bulletins/deathsinvolvingcovid19byvaccinationstatusengland/{DATES}",
        "9990d8bcd092060763f11597abfc4bdd0da6dace73c16b351d323a25a844d0f0",
    ),
    (
        "netherlands.pdf",
        "CBS and RIVM · Appendix 4, Table S.5.3.2 and Figure S6.3.1, pp. 5–6 and 16",
        CBS + "sterfte_oversterfte_bijlage-4.pdf",
        "82850365fb42d8c35be0f562740f2ff04b0eed54671d5801f7dcf981ab9104fe",
    ),
    (
        "netherlands-methods.pdf",
        "CBS and RIVM · Mortality and excess mortality, definitions and models, pp. 59–62 and 70",
        CBS + "sterfte-en-oversterfte-in-2020-en-2021.pdf",
        "0fea1d3dfeb6c3ef3fe101e43bd10d34092062cdd1ec87a85866607256504bd2",
    ),
]
AGES = ("80–89", "90+")
SEXES = ("Male", "Female")
OVERLAP = "Apr 2021 – Dec 2022"
PERIODS = ("2021 H1", "2021 H2", "2022 H1", "2022 H2", "2023 H1")
DOSES = ("1", "2", "3", "4+")
WINDOWS = ("0–20", "21+")
STATUS = {
    f"{label}, {time}": (dose, window)
    for label, dose in zip(
        (
            "First dose",
            "Second dose",
            "Third dose or booster",
            "Fourth dose or booster",
        ),
        DOSES,
        strict=True,
    )
    for time, window in zip(
        ("less than 21 days ago", "at least 21 days ago"), WINDOWS, strict=True
    )
}
CONTROL = ("Unvaccinated", "0+")


def provenance():
    inputs = []
    for name, title, url, expected in FILES:
        contents = (RAW / name).read_bytes()
        if hashlib.sha256(contents).hexdigest() != expected:
            raise ValueError(f"Different source edition: {name}")
        inputs.append(
            {
                "id": "external-" + name.split(".")[0] + "-" + name.split(".")[1],
                "title": title,
                "url": url,
                "file": name,
                "sha256": expected,
                "bytes": len(contents),
            }
        )
    return inputs


def england(pool_sexes=False):
    """Create one stratum per month, age group and sex, with a single control."""
    book = openpyxl.load_workbook(RAW / "ons.xlsx", read_only=True)
    records = defaultdict(dict)
    try:
        sheet = "Table 2" if pool_sexes else "Table 4"
        table = book[sheet].values
        for _ in range(3):
            next(table)
        headers = next(table)
        for line, row in enumerate(table, 5):
            r = dict(zip(headers, row, strict=True))
            if r["Cause of Death"] != "All causes":
                continue
            age = r["Age group"].replace("-", "–")
            if age not in AGES:
                continue
            year = r["Year"]
            month = list(calendar.month_name).index(r["Month"])
            sex = r.get("Sex", "Both")
            status = r["Vaccination status"]
            key = (f"{year}-{month:02d}", age, sex)
            state = CONTROL if status == "Unvaccinated" else STATUS[status]
            deaths, time = r["Count of deaths"], r["Person-years"]
            if not (
                (deaths == "<3" or isinstance(deaths, int) and deaths >= 0)
                and isinstance(time, int)
                and time >= 0
                and state not in records[key]
            ):
                raise ValueError(f"Unexpected {sheet} row {line}")
            records[key][state] = (deaths, time)
    finally:
        book.close()
    months = [f"{2021 + i // 12}-{i % 12 + 1:02d}" for i in range(3, 29)]
    categories = ("Both",) if pool_sexes else SEXES
    if set(records) != set(itertools.product(months, AGES, categories)):
        raise ValueError("Missing or unexpected ONS strata")
    for cells in records.values():
        if set(cells) != {CONTROL, *STATUS.values()}:
            raise ValueError("Missing ONS dose cells")
        if not all(isinstance(v, int) and v > 0 for v in cells[CONTROL]):
            raise ValueError("Expected complete unvaccinated strata")
    return records


def period_label(month):
    return month[:4] + (" H1" if int(month[-2:]) <= 6 else " H2")


def summarize(records, age, sex, period, dose, window):
    """Report crude rates plus a stratified incidence rate ratio.

    Summing the selected mutually exclusive exposure states before matching is
    essential. A control contributes once per stratum, even for the Any estimate.
    """
    exposed = [
        state
        for state in STATUS.values()
        if dose in ("Any", state[0]) and window in ("0+", state[1])
    ]
    n = k = t = u = used = excluded = withheld = skipped_time = 0
    r = s = var = r0 = r2 = s_full = 0.0
    for (month, group, gender), cells in sorted(records.items()):
        if (
            age not in ("80+", group)
            or sex not in ("Both", gender)
            or (
                month > "2022-12"
                if period == OVERLAP
                else period not in ("All", period_label(month))
            )
        ):
            continue
        b, y = cells[CONTROL]
        a = x = count_unknown = all_time = 0
        for state in exposed:
            events, years = cells[state]
            all_time += years
            if events == "<3":
                count_unknown += 1
                skipped_time += years
            elif years > 0:
                a += events
                x += years
            elif events:
                raise ValueError("Known deaths with zero published person-time")
        withheld += count_unknown
        # Sensitivity only, assuming 0 or 2 events for every '<3' cell.
        # Include all displayed time. No private cell counts are recovered.
        if all_time:
            r0 += a * y / (all_time + y)
            r2 += (a + 2 * count_unknown) * y / (all_time + y)
            s_full += b * all_time / (all_time + y)
        if not x:
            excluded += 1
            continue
        used += 1
        n += a
        t += x
        k += b
        u += y
        r += a * y / (x + y)
        s += b * x / (x + y)
        var += (a + b) * x * y / (x + y) ** 2
    if not used:
        return None
    ratio = r / s
    low = high = None
    if min(n, k) >= 10:
        expansion = math.exp(1.959963984540054 * math.sqrt(var / (r * s)))
        low, high = ratio / expansion, ratio * expansion
    return {
        "country": "England",
        "age": age,
        "sex": sex,
        "period": period,
        "dose": dose,
        "window": window,
        "vDeaths": n,
        "vTime": t,
        "cDeaths": k,
        "cTime": u,
        "vRate": 1000 * n / t,
        "cRate": 1000 * k / u,
        "ratio": ratio,
        "low": low,
        "high": high,
        "strata": used,
        "excluded": excluded,
        "suppressedCells": withheld,
        "omittedYears": skipped_time,
        "sensitivityZero": r0 / s_full,
        "sensitivityTwo": r2 / s_full,
        "R": r,
        "S": s,
        "varianceTerm": var,
    }


def netherlands():
    """Read published death counts, thousands of days and adjusted model HRs.

    These are months since entering an exposure state, not calendar months.
    Keep the crude calculation distinct from the original calendar-time model.
    """
    text = subprocess.check_output(
        [
            "pdftotext",
            "-layout",
            "-f",
            "5",
            "-l",
            "6",
            str(RAW / "netherlands.pdf"),
            "-",
        ],
        text=True,
    ).replace("‐", "-")
    if "S.5.3.2" not in text or "ongeacht" not in text:
        raise ValueError("Dutch all-cause table was not located")
    pattern = re.compile(
        r"^(<1931 \(90 \+\)|1931-1950 \(70-89 jaar\)|Wlz hoog 70\+|Wlz laag 70\+)\s+"
        r"(Ongevaccineerd|Basisserie deels|Basisserie m\d+|Booster m\d+)\s+"
        r"(\d+)\s+(\d+)\s+(NA|(-?\d+(?:\.\d+)?)% \((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\))$"
    )
    table = defaultdict(list)
    for line in text.splitlines():
        match = pattern.match(line.strip())
        if not match:
            continue
        band, label, days, deaths, _, ve, lb, ub = match.groups()
        days = int(days) * 1000
        n = int(deaths)
        record = {"status": label, "days": days, "deaths": n, "rate": 365250 * n / days}
        if ve is not None:
            record.update(
                hazardRatio=round(1 - float(ve) / 100, 4),
                low=round(1 - float(ub) / 100, 4),
                high=round(1 - float(lb) / 100, 4),
            )
        table[band].append(record)
    if len(table) != 4 or any(len(rows) != 14 for rows in table.values()):
        raise ValueError("Dutch table groups changed")
    result = []
    for group, rows in table.items():
        if [row["status"] for row in rows] != [
            "Ongevaccineerd",
            "Basisserie deels",
            *(f"Basisserie m{i}" for i in range(1, 11)),
            "Booster m1",
            "Booster m2",
        ]:
            raise ValueError(group)
        ref = rows[0]
        events = sum(row["deaths"] for row in rows[1:])
        days = sum(row["days"] for row in rows[1:])
        result.append(
            {
                "group": group,
                "period": "1 Jan 2021 – 31 Jan 2022",
                "vDeaths": events,
                "vDays": days,
                "cDeaths": ref["deaths"],
                "cDays": ref["days"],
                "vRate": 365250 * events / days,
                "cRate": ref["rate"],
                "crudeRatio": events * ref["days"] / (days * ref["deaths"]),
                "rows": rows,
            }
        )
    return result


def check_pooled(records, pooled):
    """Compare only public totals and cells. Never derive a suppressed count."""
    checked = 0
    delta = 0
    for (month, age, _), group in pooled.items():
        for state, (n, years) in group.items():
            parts = [records[month, age, gender][state] for gender in SEXES]
            delta = max(delta, abs(years - sum(part[1] for part in parts)))
            if n == "<3" or any(part[0] == "<3" for part in parts):
                continue
            if n != sum(part[0] for part in parts):
                raise ValueError(f"Unmatched ONS count in {month}, {age}, {state}")
            checked += 1
    if delta > 1:
        raise ValueError(
            "Sex-specific and combined person-years do not agree within rounding"
        )
    # Repeat key comparisons with coarser sex grouping to reduce suppression.
    grouped = [
        summarize(pooled, age, "Both", period, dose, window)
        for age in ("80+", *AGES)
        for period in ("All", OVERLAP)
        for dose, window in (("Any", "0+"), ("1", "0–20"))
    ]
    return {"countChecks": checked, "maxTimeDifference": delta, "rows": grouped}


def results(rows, dutch, pooled):
    def get(age="80+", period="All", dose="Any", window="0+"):
        return next(
            r
            for r in rows
            if r["sex"] == "Both"
            and (r["age"], r["period"], r["dose"], r["window"])
            == (age, period, dose, window)
        )

    def ci(r, decimals=2):
        return f"{r['ratio']:.{decimals}f} ({r['low']:.{decimals}f}–{r['high']:.{decimals}f})"

    overall = get()
    matching = get(period=OVERLAP)
    early = get(dose="1", window="0–20")
    first = get(period="2021 H1", dose="1", window="0–20")
    later = get(dose="1", window="21+")
    pooled_all, pooled_first = pooled["rows"][:2]
    nl = next(r for r in dutch if r["group"] == "<1931 (90 +)")
    late = nl["rows"][11]
    return [
        {
            "title": "England’s overall ratio was below one",
            "detail": f"April 2021 to May 2023, all products and later doses included. The ratio at 80+ was {ci(overall, 3)}, with {ci(get('80–89'))} at 80–89 and {ci(get('90+'))} at 90+. Restricting to April 2021 through December 2022 gave {ci(matching, 3)}. Pooling sexes before matching gives {ci(pooled_all)} over the full period. Infection history and health profiles cannot be matched here.",
        },
        {
            "title": "At 90+, the difference narrowed",
            "detail": f"At 90+ the ratio for all vaccinated time reached {ci(get('90+', '2022 H2'))} in July–December 2022 and {ci(get('90+', '2023 H1'))} in January–May 2023. Both intervals include one. Time since vaccination, infection waves and who remained unvaccinated changed together.",
        },
        {
            "title": "Missing cells matter most after dose one",
            "detail": f"At 80+, days 0–20 after dose one gave {ci(early)}. Only {early['strata']} of 104 strata contributed. Dropping cells with few deaths can inflate this estimate. Pooling sexes first gave {ci(pooled_first)}. April–June 2021 alone gave {ci(first)} with over 99% of published time retained. The series misses time before April, including much of the initial rollout.",
        },
        {
            "title": "Current dose changes the question",
            "detail": f"At 80+, the ratio from day 21 while still on one dose was {ci(later)}. Days 0–20 after doses two, three and four or more gave "
            + ", ".join(f"{get(dose=d, window='0–20')['ratio']:.2f}" for d in DOSES[1:])
            + ", respectively. Deferral during illness and surviving to the next dose can separate these groups.",
        },
        {
            "title": "Dutch rates were lower overall at 90+",
            "detail": f"From January 2021 through January 2022, people born before 1931 outside the listed long-term care groups had {nl['vDeaths']:,} deaths in {nl['vDays'] / 1e6:.3f} million vaccinated days and {nl['cDeaths']:,} in {nl['cDays'] / 1e6:.3f} million unvaccinated days. The crude ratio without calendar adjustment was {nl['crudeRatio']:.2f}. The source’s adjusted hazard ratio for month ten in the fully vaccinated primary series was {late['hazardRatio']:.2f} ({late['low']:.2f}–{late['high']:.2f}).",
        },
        {
            "title": "Dutch first-week estimates were below one",
            "detail": "At 90+ outside those care groups, the Dutch first-week all-cause hazard ratios after the first mRNA or vector dose both lie below one versus unvaccinated time. Figure S6.3.1 gives no exact event totals. The weekly numerical tables measure non-COVID deaths. Selection around the appointment remains possible.",
        },
    ]


def build():
    sources = provenance()
    records = england()
    rows = []
    for args in itertools.product(
        ("80+", *AGES),
        ("Both", *SEXES),
        ("All", OVERLAP, *PERIODS),
        ("Any", *DOSES),
        ("0+", *WINDOWS),
    ):
        result = summarize(records, *args)
        if result is not None:
            rows.append(result)
    pooled = check_pooled(records, england(pool_sexes=True))
    dutch = netherlands()
    return {
        "sources": sources,
        "methods": [
            "ONS Table 4, England, 1 April 2021 to 31 May 2023. Use deaths from any cause and published person-years from the linked Census cohort. Age on the first day of each month. The 90+ band is open-ended. First and last half-years are partial. Table 2 repeats the main comparisons by month and age, pooling sexes to reduce suppression.",
            "Status changes on vaccination day. Any dose with 0+ combines available vaccinated time, including later doses. A specific dose ends at the next dose, except 4+ includes subsequent boosters. Days 0–20 and 21+ refer to the current dose. This table cannot isolate week one.",
            "Unvaccinated time ends at the first vaccination. Count each comparator once per month, sex and age band with both groups represented. Rates are crude deaths per 1,000 person-years. Ratios use Mantel–Haenszel weights across those strata. Approximate 95% intervals require ten deaths in each group.",
            "Exclude each suppressed cell and its time. Coverage depends on event counts. Sensitivity scenarios assign zero or two deaths per suppressed cell and include all published time. They omit strata whose entire selected exposure rounds to zero years. These are separate from statistical intervals. No estimates for selections with no shared time.",
            "No control for prior infection, frailty, care settings or differences within age bands. Vaccination history quality, registration delays and exclusions for inconsistent dose sequences affect coverage. These are associations in different cohorts.",
            "Dutch Appendix 4 Table S.5.3.2 gives all-cause deaths and rounded thousands of days. Combine partial vaccination from dose one with listed primary and booster months for crude rates. Full status starts 14 days after dose two or 28 after Janssen, booster status after seven days. Long-term care status varies over time.",
            "Dutch monthly hazard ratios equal 1 minus reported effectiveness as a fraction. The source Cox model uses calendar time, sex, birth year and country of origin within care and age strata. Months since status began cannot reconstruct calendar-specific counts. The first-week comparison is read qualitatively from Figure S6.3.1.",
        ],
        "findings": results(rows, dutch, pooled),
        "sexPooled": pooled,
        "rows": rows,
        "dutch": dutch,
    }


if __name__ == "__main__":
    data = build()
    OUT.parent.mkdir(exist_ok=True, parents=True)
    OUT.write_text(
        json.dumps(data, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        + "\n"
    )
    print(f"{len(data['rows'])} English comparisons, {len(data['dutch'])} Dutch groups")
