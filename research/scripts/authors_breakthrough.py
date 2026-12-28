"""Recompute the anonymized Marseille case series, exposing aggregates only.

Input: supplementary table 1 of Fournier et al., Front Microbiol 2022.
The workbook has a dose-to-test interval, no dose-to-death interval.
"""

import hashlib
import json
from collections import defaultdict
from itertools import product
from pathlib import Path

import numpy as np
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
FILE = Path.home() / ".covid-lens-inputs/ihu-14960.xlsx"
SOURCE = {
    "title": "Fournier et al. including Didier Raoult · Supplementary table 1",
    "url": "https://pmc-oa-opendata.s3.amazonaws.com/PMC8803903.1/Table_1.xlsx",
    "article": "https://pmc.ncbi.nlm.nih.gov/articles/PMC8803903/",
    "doi": "10.3389/fmicb.2021.796807",
    "sha256": "748269ffdaada48c2fd70d132b5a5402e97b36f341de4b05283948de16b597e2",
    "period": "18 January – 13 August 2021",
    "sheet": "Complete data",
    "file": FILE.name,
}
LABELS = [
    [
        "All variants",
        "Alpha + Delta",
        "Alpha",
        "Delta",
        "Marseille-4",
        "Other or unknown",
    ],
    ["All ages", "Under 55", "55+", "0–17", "18–39", "40–54", "55–69", "70–79", "80+"],
    ["Both", "Female", "Male"],
    [
        "All patients",
        "Unvaccinated",
        "Any dose",
        "Partial",
        "Complete",
        "Pfizer",
        "Moderna",
        "AstraZeneca",
        "Other or mixed",
        "Unknown product",
    ],
    ["Any dose count", "1", "2+"],
    ["Any interval", "1–6", "7–13", "14–27", "28+", "Unknown delay"],
]
COLUMNS = [
    "cohort",
    "age",
    "sex",
    "product",
    "dose",
    "delay",
    "cases",
    "deaths",
    "icu",
    "hospital",
]
BRANDS = {
    "pfizer-biontech": 5,
    "moderna": 6,
    "astrazeneca": 7,
    "johnson&johnson": 8,
    "spoutnik v": 8,
    "astrazeneca/pfizer-biontech": 8,
    "na": 9,
    "none": 9,
}
VARIANTS = {"Alpha/20I": 2, "Delta/21A": 3, "Marseille-4/20A.EU2": 4}


def read():
    if FILE.stat().st_mode & 0o077:
        raise ValueError("Workbook must be private")
    with FILE.open("rb") as f:
        assert hashlib.file_digest(f, "sha256").hexdigest() == SOURCE["sha256"]
    book = load_workbook(FILE, read_only=True, data_only=True)
    try:
        it = book[SOURCE["sheet"]].values
        next(it)
        header = next(it)
        assert (
            header[8:10] == ("DEATH", "VACCINATED")
            and header[-1] == "Fullly vaccinated"
        )
        rows = list(it)
        assert len(rows) == 14960
        return rows
    finally:
        book.close()


def indexes(row):
    # The workbook uses both text and numeric zeros in its vaccination column.
    var = VARIANTS.get(row[4], 5)
    age = row[2]
    band = 3 + sum(age >= v for v in [18, 40, 55, 70, 80])
    assert row[1] in (0, 1) and 0 <= age <= 103
    assert all(x in [0, 1] for x in row[6:9])
    assert int(row[9]) in [0, 1]
    if int(row[9]):
        dose = row[11]
        assert dose in [1, 2, 3] and row[15] in [0, 1]
        brand = BRANDS[str(row[10]).strip().lower()]
        elapsed = row[11 + dose]
        if elapsed is None:
            lag = 5
        else:
            assert isinstance(elapsed, int) and elapsed >= 1
            lag = 1 + sum(elapsed >= v for v in [7, 14, 28])
        statuses = [0, 2, 3 + row[15], brand]
        numbers = [0, min(dose, 2)]
        delays = [0, lag]
    else:
        assert row[11] is None
        statuses, numbers, delays = [0, 1], [0], [0]
    return product(
        [0, 1, var] if var in [2, 3] else [0, var],
        [0, 1 + int(age >= 55), band],
        [0, 1 + row[1]],
        statuses,
        numbers,
        delays,
    )


def estimate(label, data, fields):
    # Unpenalized maximum likelihood and ordinary Wald interval. The study's
    # adjustment used age in years, sex and variant, not the broad age bins.
    x = np.array([[1, *fields(r), int(r[9])] for r in data], dtype=float)
    y = np.array([r[8] for r in data], dtype=float)
    beta = np.zeros(x.shape[1])
    for _ in range(60):
        prob = 1 / (1 + np.exp(-x @ beta))
        info = x.T @ (x * (prob * (1 - prob))[:, None])
        update = np.linalg.solve(info, x.T @ (y - prob))
        beta += update
        if np.max(abs(update)) < 1e-10:
            break
    else:
        raise ArithmeticError("Logistic regression failed to converge")
    bound = 1.95996398454 * np.sqrt(np.linalg.inv(info)[-1, -1])
    values = np.exp([beta[-1], beta[-1] - bound, beta[-1] + bound])
    return {
        "label": label,
        **dict(
            zip(
                ["ratio", "low", "high"],
                (round(float(v), 6) for v in values),
                strict=True,
            )
        ),
    }


def generate(data):
    groups = defaultdict(lambda: [0, 0, 0, 0])
    for row in data:
        for key in indexes(row):
            a = groups[key]
            a[0] += 1
            a[1] += row[8]
            a[2] += row[6]
            a[3] += row[7]
    assert groups[(0,) * 6] == [14960, 284, 238, 1050]
    assert groups[0, 0, 0, 2, 0, 0] == [1156, 15, 9, 70]
    assert groups[0, 0, 0, 2, 0, 1] == [155, 1, 3, 7]
    assert groups[0, 0, 0, 2, 0, 5][0] == 330
    assert groups[1, 0, 0, 2, 0, 0] == [1058, 10, 7, 56]
    assert groups[1, 0, 0, 1, 0, 0] == [10566, 147, 157, 673]
    subset = [r for r in data if VARIANTS.get(r[4]) in (2, 3)]
    models = [
        estimate("Crude", subset, lambda r: []),
        estimate("Age", subset, lambda r: [r[2]]),
        estimate("Age and sex", subset, lambda r: [r[2], r[1]]),
        estimate(
            "Age, sex and variant",
            subset,
            lambda r: [r[2], r[1], int(r[4] == "Alpha/20I")],
        ),
    ]
    assert round(models[-1]["ratio"], 2) == 0.32
    checks = [
        ("Table 1 · deaths in all vaccinated cases", 15, groups[0, 0, 0, 2, 0, 0][1]),
        (
            "Table 2 · vaccinated Alpha deaths under 55 (173 cases)",
            0,
            groups[2, 1, 0, 2, 0, 0][1],
        ),
        (
            "Table 2 · vaccinated Alpha deaths at 55+ (321 cases)",
            7,
            groups[2, 2, 0, 2, 0, 0][1],
        ),
        ("Table 2 · Marseille-4 cases", 2490, groups[4, 0, 0, 0, 0, 0][0]),
        ("Table 3 · Alpha and Delta cases", 11624, len(subset)),
        (
            "Table 3 · deaths, vaccinated Alpha and Delta",
            10,
            groups[1, 0, 0, 2, 0, 0][1],
        ),
    ]
    return {
        "source": SOURCE,
        "labels": LABELS,
        "columns": COLUMNS,
        "rows": [[*k, *v] for k, v in sorted(groups.items()) if v[0] >= 10],
        "models": models,
        "checks": [{"label": k, "published": p, "observed": o} for k, p, o in checks],
        "notes": [
            "Denominators are people who tested positive at IHU Marseille. The recorded outcomes have no uniform death interval in this release. Hospitalizations and ICU admissions may overlap.",
            "Intervals run from the latest dose to a positive test. Among 1,156 vaccinated cases, 330 lack this interval and none of the 826 recorded intervals is zero. Same-day risk is unknown.",
            "Any dose includes every patient coded vaccinated, including partial schedules. Complete follows the workbook flag. Product categories combine spelling variants. Unknown product includes blank and NA. Two or more combines 205 second and two third doses.",
            "All death models compare any dose with no recorded dose among 11,624 Alpha or Delta cases. Age enters continuously. Intervals use conventional 95% Wald limits. Clinical history, vaccination eligibility, calendar timing and detection can confound associations.",
            "All filters overlap. Combinations with fewer than ten positive cases are omitted. An omitted combination cannot be treated as zero.",
        ],
    }


if __name__ == "__main__":
    result = generate(read())
    out = ROOT / "data/authors/breakthrough.json"
    out.parent.mkdir(exist_ok=True, parents=True)
    out.write_text(
        json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        + "\n"
    )
    print("Aggregates:", len(result["rows"]), result["models"], result["checks"])
