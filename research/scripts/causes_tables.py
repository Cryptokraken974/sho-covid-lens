"""Verify source versions, extract mortality estimates and check interval arithmetic."""

import hashlib
import json
import re
import subprocess
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/causes"
RAW = ROOT / "data/raw/causes"
SOURCES = [
    {
        "name": "ons.xlsx",
        "label": "ONS workbook · tables 7–9",
        "url": "https://www.ons.gov.uk/file?uri=/peoplepopulationandcommunity/birthsdeathsandmarriages/deaths/datasets/riskofdeathfollowingcovid19vaccinationorpositivesarscov2testinyoungpeopleengland/8december2020to25may2022/referencetablesccs.xlsx",
        "sha256": "ee5ea3103ffc60169f863ae2c43e090483a61b9ccf182cb471a693e5f2f0e64f",
    },
    {
        "name": "vsd.pdf",
        "label": "US VSD · table 5",
        "url": "https://stacks.cdc.gov/view/cdc/158686/cdc_158686_DS1.pdf",
        "sha256": "0552d8d13b42fbc98362757e2ca3ca9f7e6645c58c4440a416377380c96b0ddb",
    },
    {
        "name": "florida.pdf",
        "label": "Florida · tables 2–3, archived copy",
        "url": "https://physiciansforinformedconsent.org/fl-dept-health-cardiac-related-mortality-following-COVID-19-vaccination.pdf",
        "sha256": "baae6f3f3fd4fc835f0a234ba869f8965b5233176851e77943c1e85af6ae6345",
    },
]


def lines(name, page):
    out = subprocess.check_output(
        [
            "pdftotext",
            "-layout",
            "-f",
            str(page),
            "-l",
            str(page),
            str(RAW / name),
            "-",
        ],
        encoding="utf-8",
    )
    return [" ".join(line.split()) for line in out.splitlines() if line.strip()]


def states():
    data = []
    page = lines("vsd.pdf", 16)
    for endpoint, prefix in [
        ("Cardiac", "cardiac-related mortality§"),
        (
            "Cardiac without prior cancer or heart disease",
            "cardiac-related mortality without pre-existing cancer and heart",
        ),
        ("All causes", "all-cause mortality "),
    ]:
        rows = [s for s in page if s.startswith(prefix)]
        assert len(rows) >= 2
        for product, s in zip(("Pfizer", "Moderna"), rows[:2], strict=True):
            terms = re.findall(r"(\d+\.\d+) \((\d+\.\d+)[–-](\d+\.\d+)\)", s)
            assert len(terms) == 4
            for i, term in enumerate(terms):
                data.append(
                    {
                        "outcome": endpoint,
                        "product": product,
                        "dose": 1 + i % 2,
                        "days": [14, 28][i // 2],
                        "ratio": float(term[0]),
                        "low": float(term[1]),
                        "high": float(term[2]),
                    }
                )
    return data


def florida():
    data = []
    for page, sex in [(6, "Male"), (7, "Female")]:
        rows = lines("florida.pdf", page)
        for i, s in enumerate(rows):
            if not s.startswith("Baseline period"):
                continue
            label = rows[i - 1]
            assert sex.lower() in label
            age = label.split(",")[0].replace(" ", "").replace("-", "–")
            kind = (
                "Other or unknown"
                if "not mRNA" in label
                else "mRNA"
                if "mRNA" in label
                else "All"
            )
            b, time = map(float, re.findall(r"\d+(?:\.\d+)?", s))
            a, start, ri, lo, hi = map(float, re.findall(r"\d+(?:\.\d+)?", rows[i + 1]))
            n = int(a + b)
            # Florida states a 25-week observation with no censoring at death.
            calc1 = n * 28 / 1000
            calc2 = n * 147 / 1000
            data.append(
                {
                    "sex": sex,
                    "age": age,
                    "product": kind,
                    "early": int(a),
                    "late": int(b),
                    "earlyK": start,
                    "lateK": time,
                    "expectedEarlyK": calc1,
                    "expectedLateK": calc2,
                    "flag": max(abs(start - calc1), abs(time - calc2)) > 0.005001,
                    "crude": round(a * time / (b * start), 4),
                    "ratio": ri,
                    "low": lo,
                    "high": hi,
                }
            )
    assert len(data) == 22
    return data


def england():
    book = load_workbook(RAW / "ons.xlsx", read_only=True, data_only=True)
    data = []
    for table in (7, 8, 9):
        sheet = book[f"Table {table}"]
        for i, r in enumerate(sheet.values, 1):
            if r[0] != "Cardiac registered deaths":
                continue
            if table == 7:
                _, dose, period, ratio, lo, hi, p = r
                group, product = "Persons", "All"
            else:
                _, a, b, dose, ratio, lo, hi, p = r
                period = "Weeks 1-12"
                group, product = (b, "All") if table == 8 else (a, b)
            data.append(
                {
                    "table": table,
                    "row": i,
                    "group": group,
                    "product": product,
                    "dose": dose.split()[0],
                    "period": period,
                    "ratio": ratio,
                    "low": lo,
                    "high": hi,
                    "p": p,
                }
            )
    book.close()
    return data


def main():
    for source in SOURCES:
        assert (
            hashlib.sha256((RAW / source["name"]).read_bytes()).hexdigest()
            == source["sha256"]
        )
    out = {
        "sources": SOURCES,
        "england": england(),
        "us": states(),
        "florida": florida(),
    }
    print("English estimates", len(out["england"]), "US estimates", len(out["us"]))
    print("Flagged person-time", [r for r in out["florida"] if r["flag"]])
    (OUT / "tables.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    main()
