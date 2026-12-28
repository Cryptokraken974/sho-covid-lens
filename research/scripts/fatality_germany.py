"""Reproduce the German pediatric IFR series from the archived PMC XML.

Run with Python 3.11+. Retain published rounding and check each reported risk
against the death count and estimated infection denominator in the same row.
"""

import json
import re
import xml.etree.ElementTree as ET
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/fatality"
OUT = ROOT / "data/fatality/germany.json"
KEY = "germany-children"
PMC = "PMC9374569.2"
SOURCES = [
    {
        "id": KEY + suffix,
        "file": f"{KEY}.{ext}",
        "url": f"https://pmc-oa-opendata.s3.amazonaws.com/{PMC}/{PMC}.{ext}",
        "title": "Severe COVID-19 and PIMS-TS in children in Germany" + label,
        "issuer": "Sorg et al. · European Journal of Pediatrics",
        "date": "2022-08-13",
    }
    for ext, suffix, label in [
        ("pdf", "", ""),
        ("xml", "-xml", " · machine-readable tables"),
    ]
]
TABLES = {"id": KEY, "at": "Tables 1–2 · Death due to COVID-19", "page": 6}
ASSUMPTIONS = {
    "id": KEY,
    "at": "Comorbidity assumptions and reported fatalities",
    "page": 4,
}
METHOD = {"id": KEY, "at": "SARS-CoV-2 KIDS serosurvey", "page": 2}
AGES = {"< 5": "0–4", "5–11": "5–11", "12–17": "12–17", "Total": "0–17"}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def parse_row(cells, number):
    age = AGES[cells[0]]
    location = f"Table {number} · {cells[0]} · Death due to COVID-19"
    residents = int(cells[1].replace(",", ""))
    base, lower_base, upper_base = map(
        int, re.findall(r"\d+", cells[2].replace(",", ""))
    )
    for count, prevalence in zip(
        (base, lower_base, upper_base), (0.108, 0.087, 0.129), strict=True
    ):
        check(abs(count - residents * prevalence) < 1, location)
    deaths = int(cells[7])
    if deaths:
        # The study reports rates per ten thousand. Divide by 100 for percent.
        rates = [Decimal(n) for n in re.findall(r"\d+\.\d+", cells[8])]
        for rate, denominator in zip(
            rates, (base, upper_base, lower_base), strict=True
        ):
            check(round(deaths * 10000 / denominator, 2) == float(rate), location)
        value, low, high = [float(rate / 100) for rate in rates]
        note = "Rate and bounds retain published rounding. The interval varies estimated infections and holds deaths fixed."
    else:
        check(cells[8] == "-", location)
        # Only the interval/rate is absent. The count column explicitly says 0.
        value, low, high = 0, None, None
        note = "Zero deaths were reported. The table gives no rate interval. The observed zero cannot rule out a small risk."
    return {
        "age": age,
        "sex": "Both",
        "condition": "All" if number == 1 else "No recorded comorbidity",
        "value": value,
        "low": low,
        "high": high,
        "deaths": deaths,
        "base": base,
        "at": location,
        "note": note,
    }


def extract():
    root = ET.parse(RAW / f"{KEY}.xml")
    tables = [t for t in root.findall(".//table-wrap") if t.find("caption") is not None]
    check(len(tables) == 2, "Check the source table layout")
    rows = []
    for number, table in enumerate(tables, 1):
        headers = " ".join(table.find(".//thead").itertext())
        check("Death due to COVID-19" in headers, "Missing death column")
        check(
            ("without comorbidities" in " ".join(table.find("caption").itertext()))
            == (number == 2),
            "Check table populations",
        )
        subset = []
        for tr in table.findall(".//tbody/tr"):
            cells = [
                " ".join("".join(td.itertext()).split()) for td in tr.findall("td")
            ]
            subset.append(parse_row(cells, number))
        total, *bands = subset
        check(len(bands) == 3 and total["age"] == "0–17", "Check age groups")
        check(
            total["deaths"]
            == sum(b["deaths"] for b in bands)
            == (14 if number == 1 else 3),
            "Check death counts",
        )
        check(
            abs(total["base"] - sum(b["base"] for b in bands)) <= 1,
            "Check denominator rounding",
        )
        rows.extend([*bands, total])
    # The paper applies the registry share without comorbidity to each age.
    for all_ages, no_condition in zip(rows[:4], rows[4:], strict=True):
        check(
            all_ages["age"] == no_condition["age"]
            and abs(all_ages["base"] * (1 - 462 / 1602) - no_condition["base"]) < 1,
            "Check subgroup estimates",
        )
    return rows


def main():
    series = {
        "id": KEY,
        "title": "Germany · children by health history",
        "study": "Sorg et al. 2022",
        "country": "Germany",
        "period": "Mar 2020 – May 2021",
        "population": "Children aged 0–17 in Germany before broad pediatric vaccination. The subgroup without a recorded condition is part of the total.",
        "measure": "IFR",
        "unit": "%",
        "interval": "95% CI",
        "numerator": "Deaths attributed to COVID-19 by the reporting physician. National surveillance identified 14 deaths. The pediatric hospital registry captured 13.",
        "denominator": "Estimated infections from a 10.8% antibody prevalence applied to each age band. The authors assumed 71.2% of infected children had no relevant pre-existing condition.",
        "method": "The antibody survey recruited 10,358 inpatients and outpatients at 14 pediatric hospitals. The health history estimate came from 1,602 children in a separate hospital registry.",
        "limitations": "Hospital patients may differ from children in the community. The intervals reflect uncertainty in seroprevalence alone. Differences between totals and subgroups cannot reliably identify deaths with a condition.",
        "refs": [TABLES, ASSUMPTIONS, METHOD, {"id": KEY + "-xml", "at": "Tables 1–2"}],
        "rows": extract(),
    }
    findings = [
        {
            "id": "germany-pediatric-rate",
            "title": "Fourteen pediatric deaths in Germany’s early waves",
            "summary": "The study reported 14 deaths attributed to COVID-19 among about 1.48 million estimated infections in children through May 2021.",
            "evidence": "There were 8 deaths at ages 0–4, 4 at 5–11 and 2 at 12–17. The published rates were approximately 19, 7 and 4 per million infections respectively.",
            "interpretation": "These are estimated risks per infection. The denominator includes children who may never have had a positive PCR test.",
            "limitations": "The study applied a common seroprevalence to all three age bands. Its intervals hold the small death counts fixed and therefore omit an important source of uncertainty.",
            "seriesIds": [KEY],
            "refs": [TABLES, METHOD],
        },
        {
            "id": "germany-pediatric-history",
            "title": "How many infected children had no recorded condition?",
            "summary": "The German study estimated this subgroup from hospital records because the population share was unknown.",
            "evidence": "The authors used the 462 of 1,602 registry patients with a prior condition to estimate that 71.2% of infected children had none. They reported three deaths in the latter group, all under age five.",
            "interpretation": "No deaths were reported at ages 5–17 in this subgroup. That observation leaves open the possibility of rare deaths.",
            "limitations": "The registry captured 13 of the 14 national deaths. Children in hospitals may have more underlying conditions than children in the community.",
            "seriesIds": [KEY],
            "refs": [ASSUMPTIONS, TABLES],
        },
    ]
    OUT.write_text(
        json.dumps(
            {"sources": SOURCES, "series": [series], "findings": findings},
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"{len(series['rows'])} rows · {len(findings)} findings")


if __name__ == "__main__":
    main()
