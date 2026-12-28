"""Rebuild NHS England's final hospital death breakdown from the archived supplement.

Uses openpyxl. Verify cumulative counts against weekly tables, including the
partial final week, then reproduce both published named-condition percentages.
"""

import json
import math
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/fatality/hospital.json"
SOURCE = {
    "id": "hospital-nhs",
    "file": "hospital-nhs.xlsx",
    "date": "2023-03-30",
    "issuer": "NHS England",
    "title": "COVID-19 total announced deaths · final weekly supplement",
    "url": "https://www.england.nhs.uk/statistics/wp-content/uploads/sites/2/2023/03/COVID-19-total-announced-deaths-30-March-2023-supplementary-file.xlsx",
}
PERIOD = "Cumulative through 4pm on 29 Mar 2023"
AGES = ("All ages", "0–19", "20–39", "40–59", "60–79", "80+", "Unknown age")
LABELS = ("At least one condition", "None recorded", "Unknown status")
POPULATION = "Patients reported by NHS providers and NHS-funded services who died in hospitals in England and tested positive for COVID-19. Vaccination history unavailable in these tables."
LIMITS = "A positive test alone does not establish cause of death. There are no counts of surviving patients or all infections here."


def ref(at):
    return {"id": SOURCE["id"], "at": at}


def row(age, condition, deaths, base, at, note=""):
    assert (
        type(deaths) is int and type(base) is int and 0 <= deaths <= base and base > 0
    )
    return {
        "age": age,
        "sex": "Both",
        "condition": condition,
        "deaths": deaths,
        "base": base,
        "value": 100 * deaths / base,
        "low": None,
        "high": None,
        "at": at,
        "note": note,
    }


def series(key, title, numerator, denominator, method, limitations, locations, rows):
    return {
        "id": "hospital-" + key,
        "title": title,
        "study": "NHS England hospital deaths",
        "country": "England",
        "period": PERIOD,
        "population": POPULATION,
        "numerator": numerator,
        "denominator": denominator,
        "measure": "Death share",
        "unit": "%",
        "interval": "Not reported",
        "method": method,
        "limitations": limitations + " " + LIMITS,
        "refs": [ref("Contents · C3:C7"), *[ref(at) for at in locations]],
        "rows": rows,
    }


def presence(book):
    # Tab 2 independently gives total deaths for each age by recorded gender.
    summary = [None, *book["Tab3 Deaths by condition"].values]
    weekly = [None, *book["Tab3a Deaths by condition"].values]
    gender = [None, *book["Tab2 Deaths by gender"].values]
    assert summary[16][3:5] == ("Yes", "No") and summary[16][5].startswith("Unknown")
    assert summary[17][3:7] == (133951, 6194, 0, 140145)
    assert [r[1] for r in summary[19:25]] == [
        "0 - 19 yrs",
        "20 - 39",
        "40 - 59",
        "60 - 79",
        "80+",
        "Unknown age",
    ]
    rows = []
    for i, (age, k) in enumerate(zip(AGES, (17, *range(19, 25)), strict=True)):
        counts = summary[k][3:7]
        assert sum(counts[:3]) == counts[3] == gender[k][7] == sum(gender[k][3:7])
        for n, start in enumerate((24, 32, 40, 16)):
            detail = weekly[start + i]
            assert sum(detail[3:-2]) == detail[-1] == counts[n]
            if i == 0:
                assert sum(r[3 + n] for r in summary[19:25]) == counts[n]
        for j, label in enumerate(LABELS):
            rows.append(
                row(
                    age,
                    label,
                    counts[j],
                    counts[3],
                    f"Tab3 · {'DEF'[j]}{k} / G{k}",
                    "The provider marked No. Medical history may be incomplete."
                    if j == 1
                    else "",
                )
            )
    return series(
        "presence",
        "Hospital deaths · condition status by age",
        "Hospital deaths with a positive test and the selected pre-existing condition status.",
        "All reported positive-test hospital deaths in the selected age group, including unknown condition status.",
        "Divide each provider response by its age-group total. Counts reconcile with all weekly columns and the separate breakdown by gender.",
        "The general status field is separate from individual diagnosis fields. A No response cannot establish prior good health. Three deaths have unknown age.",
        ["Tab3 · B16:G24", "Tab3a · D16:FK46", "Tab2 · B16:H24"],
        rows,
    )


def named(book):
    table = [None, *book["Tab4 Deaths by cond (detail)"].values]
    weekly = [None, *book["Tab4a Deaths by cond (detail)"].values]
    groups = [[], []]
    for i, k in enumerate((16, 17, *range(19, 28))):
        start, condition, deaths, unknown, total, p_all, p_known = table[k][1:8]
        detail = weekly[17 + i]
        assert detail[1:3] == (start, condition)
        assert detail[4] == total and sum(detail[5:-2]) == detail[-1] == deaths
        if i < 2:
            missing = weekly[30 + i]
            assert (
                missing[2] == condition and sum(missing[5:-2]) == missing[-1] == unknown
            )
        else:
            assert unknown == 0
        assert (
            total
            == {"2020-03-24": 140145, "2020-03-31": 138549, "2020-05-01": 119731}[
                start.date().isoformat()
            ]
        )
        assert deaths + unknown <= total
        note = f"Field introduced {start.day} {start.strftime('%b %Y')}. Unknown or unreported for {unknown:,} of {total:,} deaths."
        for j, (base, published, expr) in enumerate(
            ((total, p_all, f"F{k}"), (total - unknown, p_known, f"(F{k} − E{k})"))
        ):
            value = row(
                "All ages", condition, deaths, base, f"Tab4 · D{k} / {expr}", note
            )
            assert math.isclose(value["value"], published * 100, abs_tol=1e-10)
            groups[j].append(value)
    return [
        series(
            key,
            title,
            "Hospital deaths with a positive test and the selected recorded condition.",
            denominator,
            "Use each field’s introduction date and eligible total. NHS collects mental health treatment and learning disability or autism separately. Cross-checked the reported percentages against counts and weekly totals.",
            "Conditions overlap. The table has no age split for individual conditions. Provider records can be incomplete. Excluding missing responses can change the mix of patients.",
            ["Tab4 · B15:H27 and notes 30–34", "Tab4a · B17:FM31"],
            group,
        )
        for key, title, denominator, group in [
            (
                "named",
                "Hospital conditions · all eligible deaths",
                "All reported positive-test hospital deaths since each field was introduced, including unknown and unreported status.",
                groups[0],
            ),
            (
                "known",
                "Hospital conditions · known status only",
                "Reported positive-test hospital deaths since each field was introduced, excluding unknown and unreported status for that field.",
                groups[1],
            ),
        ]
    ]


def findings():
    return [
        {
            "id": "hospital-age",
            "title": "The share with no recorded condition varies by age",
            "summary": "Among hospital patients in England who died with a positive COVID-19 test, providers marked no pre-existing condition more often at younger ages.",
            "evidence": "Through 29 March 2023, 48 of 167 people aged 0–19 (28.7%) and 2,505 of 76,289 aged 80+ (3.3%) were marked No. Across all ages the total was 6,194 of 140,145 (4.4%).",
            "interpretation": "The percentages describe the patients who died. They cannot tell us how often infected people of any age died.",
            "limitations": "The hospital series requires a positive test. COVID-19 need not have initiated the fatal sequence. The records may omit illnesses and the youngest group had relatively few deaths.",
            "seriesIds": ["hospital-presence"],
            "refs": [ref("Tab3 · C4:C8 and D17:G24"), ref("Tab4 · notes 32–34")],
        },
        {
            "id": "hospital-missing",
            "title": "The denominator changes with missing information",
            "summary": "The overall condition field has zero unknown responses, yet two separately collected fields have thousands of missing responses.",
            "evidence": "Mental health treatment was recorded for 2,889 of 140,145 deaths (2.06%). Excluding 29,468 missing responses gives 2,889 of 110,677 (2.61%). Learning disability or autism had 21,992 unknown or unreported responses.",
            "interpretation": "Both percentages reproduce NHS figures. They answer different questions about the same deaths.",
            "limitations": "The true frequency among unreported cases is unknown. Several conditions may be recorded for one patient, and providers began collecting different fields at different dates.",
            "seriesIds": ["hospital-named", "hospital-known", "hospital-presence"],
            "refs": [ref("Tab3 · F17"), ref("Tab4 · B15:H27 and notes 30–34")],
        },
    ]


def main():
    book = openpyxl.load_workbook(
        ROOT / "data/raw/fatality" / SOURCE["file"], read_only=True, data_only=True
    )
    cover = book["Contents"]
    assert cover["C4"].value == "All data up to 4pm 29 March 2023"
    assert (
        cover["C7"].value == "30 March 2023" and "tested positive" in cover["C3"].value
    )
    data = {
        "sources": [SOURCE], "series": [presence(book), *named(book)], "findings": findings()
    }
    book.close()
    OUT.write_text(
        json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
