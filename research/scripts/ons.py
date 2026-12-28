"""Rebuild the ONS mortality comparison from the two immutable source snapshots.
Run from the repo root with Python 3 and openpyxl. No patient-level data.
"""

import calendar
import hashlib
import json
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/outcomes"
OUT = ROOT / "data/outcomes"
BASE = "https://www.ons.gov.uk/peoplepopulationandcommunity/birthsdeathsandmarriages/deaths/"
PERIOD = "deathsoccurringbetween1april2021and31may2023"
VERSIONS = BASE + "datasets/deathsbyvaccinationstatusengland/" + PERIOD
BULLETIN = BASE + "bulletins/deathsinvolvingcovid19byvaccinationstatusengland/" + PERIOD
XLS = VERSIONS.replace(".uk/", ".uk/file?uri=/")
FILES = [
    (
        "ons.xlsx",
        "Deaths by vaccination status, England · corrected tables",
        XLS + "/referencetableaug2023.xlsx",
    ),
    (
        "ons-v1.xlsx",
        "Deaths by vaccination status, England · superseded tables",
        XLS + "/previous/v1/referencetableaug2023.xlsx",
    ),
    ("ons.html", "Deaths involving COVID-19 · bulletin with correction", BULLETIN),
    (
        "ons-bulletin-v1.html",
        "Deaths involving COVID-19 · original bulletin",
        BULLETIN + "/previous/v1",
    ),
    ("ons-versions.html", "Release history and correction notice", VERSIONS),
]
MONTHS = [f"{2021 + i // 12}-{i % 12 + 1:02d}" for i in range(3, 29)]
CAUSE = {
    "All causes": "all",
    "Deaths involving COVID-19": "covid",
    "Non-COVID-19 deaths": "other",
}
DOSES = {
    "Unvaccinated": "none",
    "Ever vaccinated": "ever",
    "Second dose, between 21 days and 6 months ago": "2mid",
    "Second dose, at least 6 months ago": "2late",
}
for i, label in enumerate(
    ["First dose", "Second dose", "Third dose or booster", "Fourth dose or booster"], 1
):
    DOSES[label + ", less than 21 days ago"] = f"{i}early"
    DOSES[label + ", at least 21 days ago"] = f"{i}plus"


def read(path):
    book = openpyxl.load_workbook(path, read_only=True)
    records = {}
    try:
        # Table 5 includes registrations outside the linked cohort. It has no matching person-time.
        for table in range(1, 5):
            rows = book[f"Table {table}"].values
            for _ in range(3):
                next(rows)
            names = next(rows)
            for row, values in enumerate(rows, 5):
                if not any(values):
                    continue
                r = dict(zip(names, values))
                sex, age = r.get("Sex", "Both"), r.get("Age group", "All")
                cause = CAUSE[r["Cause of Death"]]
                month = f"{r['Year']}-{list(calendar.month_name).index(r['Month']):02d}"
                status = r["Vaccination status"].replace(
                    "or extra booster", "or booster"
                )
                dose = DOSES[status]
                key = (sex, age, cause, dose, month)
                if key in records or month not in MONTHS:
                    raise ValueError(key)
                n, py, rate, flag, lo, hi = values[names.index("Count of deaths") :][:6]
                if (
                    not ((isinstance(n, int) and n >= 0) or n == "<3")
                    or not isinstance(py, int)
                    or py < 0
                    or flag not in (None, "u")
                ):
                    raise ValueError((key, values))
                if (rate, lo, hi) == ("x", "x", "x"):
                    rate = lo = hi = None
                elif n == "<3" or not (lo <= rate <= hi and py > 0):
                    raise ValueError((key, values))
                records[key] = [row, n, py, rate, lo, hi, int(flag == "u")]
    finally:
        book.close()
    return records


def build():
    src = []
    for name, title, url in FILES:
        content = (RAW / name).read_bytes()
        src.append(
            {
                "id": name,
                "title": title,
                "issuer": "ONS",
                "file": name,
                "url": url,
                "date": "2023-08-25" if "v1" in name else "2023-08-29",
                "sha256": hashlib.sha256(content).hexdigest(),
                "bytes": len(content),
            }
        )
    current, old = read(RAW / "ons.xlsx"), read(RAW / "ons-v1.xlsx")
    if current.keys() != old.keys():
        raise ValueError("Versions have different coverage")
    series = {}
    counts = {
        k: 0
        for k in [
            "deathsChanged",
            "exposureChanged",
            "rateChanged",
            "unavailable",
            "unreliable",
        ]
    }
    for key, rec in current.items():
        prev = old[key]
        for field, index in [
            ("deathsChanged", 1),
            ("exposureChanged", 2),
            ("rateChanged", 3),
        ]:
            counts[field] += rec[index] != prev[index]
        counts["unavailable"] += rec[3] is None
        counts["unreliable"] += rec[6]
        s = "|".join(key[:-1])
        series.setdefault(s, [None] * 26)[MONTHS.index(key[-1])] = rec + (
            [prev] if prev != rec else []
        )
    if any(None in a for a in series.values()):
        raise ValueError("Incomplete series")

    def sample(data, c, d, m):
        return data["Both", "All", c, d, m]

    def comparisons(c, d):
        rows = []
        for m in MONTHS:
            a, b, z = [
                sample(dct, c, dose, m)
                for dct, dose in ((current, "none"), (current, d), (old, d))
            ]
            if a != sample(old, c, "none", m):
                raise ValueError("Check original unvaccinated baseline")
            if a[3] is not None and b[3] is not None:
                rows.append((m, a, b, z))
        return {
            "months": len(rows),
            "lower": sum(b[3] < a[3] for _, a, b, z in rows),
            "higherCounts": sum(b[1] > a[1] for _, a, b, z in rows),
            "higherCrude": sum(b[1] * a[2] > a[1] * b[2] for _, a, b, z in rows),
            "originalLower": sum(
                z[3] is not None and z[3] < a[3] for _, a, b, z in rows
            ),
            "exceptions": [m for m, a, b, z in rows if b[3] >= a[3]],
        }

    # Count identities are checked only in the all-population unsuppressed table.
    # Do not back-calculate any withheld values in smaller strata.
    checks = {"deathTotals": 0, "doseTotals": 0, "maxPersonYearsGap": 0}
    doses = [v for v in DOSES.values() if v != "2plus"]
    for m in MONTHS:
        for d in doses:
            a, b, c = [sample(current, k, d, m) for k in ("all", "covid", "other")]
            if a[1] != b[1] + c[1] or not a[2] == b[2] == c[2]:
                raise ValueError((m, d))
            checks["deathTotals"] += 1
        for c in CAUSE.values():
            total = sample(current, c, "ever", m)
            parts = [
                sample(current, c, d, m) for d in doses if d not in ("ever", "none")
            ]
            if total[1] != sum(p[1] for p in parts):
                raise ValueError((m, c))
            checks["doseTotals"] += 1
            checks["maxPersonYearsGap"] = max(
                checks["maxPersonYearsGap"], abs(total[2] - sum(p[2] for p in parts))
            )
    # Compare one copy of exposure (repeated by cause), never add the same time twice.
    removed = fourth = largest = 0
    for m in MONTHS:
        change = (
            sample(old, "covid", "3plus", m)[2]
            - sample(current, "covid", "3plus", m)[2]
        )
        exposure = sum(sample(current, "covid", d, m)[2] for d in ("4early", "4plus"))
        removed += change
        fourth += exposure
        largest = max(largest, abs(change - exposure))
    checks.update(removed=removed, fourth=fourth, largestResidual=largest)
    return {
        "sources": src,
        "months": MONTHS,
        "tables": {
            "1": "Both/All",
            "2": "Both/age band",
            "3": "sex/All",
            "4": "sex/age band",
        },
        "key": "sex|age|cause|status, in months order",
        "columns": [
            "sheet row",
            "deaths",
            "person-years",
            "age-standardised per 100,000 person-years",
            "lower 95% CI",
            "upper 95% CI",
            "unreliable",
            "original row if changed (same columns)",
        ],
        "doses": {v: k for k, v in DOSES.items()},
        "causes": {v: k for k, v in CAUSE.items()},
        "audit": dict(
            rows=len(current),
            **counts,
            **checks,
            booster=comparisons("covid", "3plus"),
            other=comparisons("other", "3plus"),
            fourthDose=comparisons("covid", "4plus"),
            ever=comparisons("covid", "ever"),
            all=comparisons("all", "ever"),
        ),
        "series": series,
    }


if __name__ == "__main__":
    data = build()
    print(data["audit"])
    (OUT / "ons.json").write_text(json.dumps(data, separators=(",", ":")) + "\n")
