"""Aggregate Marseille's published 30,423-row release. No individual data leave the private directory."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import expit
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/authors"
PRIVATE = Path.home() / ".covid-lens-inputs"
URL = "https://drelef.org/ihu/"
FILES = [
    (
        "ihu-30423.txt",
        "Database_Cohort_30423_COVID-19_IHU_032923.txt",
        "8acf8da816db0efb0830cc3c56a3403fd4ee17523c81d347b2fbb65a4151ac72",
    ),
    (
        "ihu-30423.xlsx",
        "Metadata_Cohort_30423_COVID-19_IHU_032423.xlsx",
        "016ed225da4c51c3c180d0b68d7b4e3139ef288e612bb9365549daaac312fd19",
    ),
]
SOURCES = [
    {
        "label": "Brouqui, Raoult et al. · tables 1–4",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC10651676/",
    },
    {
        "label": "Journal notice · March 2024",
        "url": "https://pubmed.ncbi.nlm.nih.gov/38799855/",
    },
    {
        "label": "Dryad record · embargoed",
        "url": "https://doi.org/10.5061/dryad.ksn02v78v",
    },
    {"label": "Science Data Bank", "url": "https://doi.org/10.57760/sciencedb.07803"},
    {"label": "Public copy · file checksum", "url": URL + "index.html"},
]
PERIODS = [
    "3 Mar – 15 Jun 2020",
    "16 Jun – 20 Sep 2020",
    "21 Sep – 22 Nov 2020",
    "23 Nov 2020 – 21 Mar 2021",
    "22 Mar – 27 Jun 2021",
    "28 Jun – 21 Sep 2021",
    "22 Sep – 31 Dec 2021",
]
CONDITIONS = [
    "OBESITY",
    "HBP",
    "DIABETE",
    "ASTHMA",
    "COPD",
    "CANCER",
    "IMMUNODEFICIENCY",
    "ChronicCardiacDiseases",
    "AutoImmuneDiseases",
]
AGE = ["Under 50", "50–69", "70–89", "90+"]
GROUPS = ["Recorded vaccinated", "Recorded unvaccinated", "Status missing"]


def load():
    for name, _, sha in FILES:
        path = PRIVATE / name
        assert path.stat().st_mode & 0o077 == 0
        assert hashlib.sha256(path.read_bytes()).hexdigest() == sha
    path = PRIVATE / FILES[0][0]
    # The mirror documents a Windows text checksum. Verify it without changing the saved bytes.
    assert (
        hashlib.md5(
            path.read_bytes().replace(b"\n", b"\r\n"), usedforsecurity=False
        ).hexdigest()
        == "e02f00b866724c2102a8f5faafc82ed7"
    )
    d = pd.read_csv(path, sep="\t", na_values=[" "])
    assert len(d) == 30423 == d.ID.nunique()
    assert (
        d.DEATH.eq(1).equals(d.DEATH_TIME.notna()) and d.DEATH_TIME.dropna().ge(0).all()
    )
    assert d.VACCINATION.isna().sum() == 14360
    assert all(d[k].isna().equals(d.VACCINATION.isna()) for k in CONDITIONS)
    assert d.HCQ.isna().equals(d.AZ.isna()) and d.HCQ.isna().sum() == 221
    assert set(d.PERIOD) == set(range(1, 8)) and set(d.AGE) == {1, 2, 3, 4}
    d["combo"] = (d.HCQ.eq(1) & d.AZ.eq(1)).astype(float).where(d.HCQ.notna())
    d["risk"] = d[CONDITIONS].sum(axis=1, min_count=9)
    d["d42"] = d.DEATH_TIME.le(42).astype(int)
    d["men"] = d.SEX.eq(1).astype(int)
    d["age3"] = d.AGE.clip(upper=3)
    return d


def model(data, fields, terms, description, cut=42, collapse=False, firth=False):
    age = "age3" if collapse else "AGE"
    d = data.dropna(subset=fields)
    x = pd.get_dummies(
        d[[age, "PERIOD", *fields]],
        columns=[age, "PERIOD"],
        drop_first=True,
        dtype=float,
    )
    x.insert(0, "intercept", 1.0)
    a = x.to_numpy(dtype=float)
    assert np.linalg.matrix_rank(a) == a.shape[1]
    y = d.DEATH_TIME.le(cut).to_numpy(dtype=float)
    beta = np.zeros(a.shape[1])
    beta[0] = np.log(y.sum() / (len(y) - y.sum()))

    def objective(b):
        z = a @ b
        loss = float(np.logaddexp(0, z).sum() - y @ z)
        if firth:
            pr = expit(z)
            sign, logdet = np.linalg.slogdet(a.T @ (a * (pr * (1 - pr))[:, None]))
            if sign <= 0:
                return np.inf
            loss -= logdet / 2
        return loss

    for _ in range(80):
        p = expit(a @ beta)
        info = a.T @ (a * (p * (1 - p))[:, None])
        score = a.T @ (y - p)
        if firth:
            leverage = (p * (1 - p)) * np.sum((a @ np.linalg.inv(info)) * a, axis=1)
            score += a.T @ (leverage * (0.5 - p))
        if max(abs(score)) < 1e-7:
            break
        step = np.linalg.solve(info, score)
        for k in range(30):
            candidate = beta + step * 0.5**k
            if objective(candidate) <= objective(beta) + 1e-9:
                beta = candidate
                break
        else:
            raise ArithmeticError("Likelihood did not improve")
    else:
        raise ArithmeticError("Logistic fit failed")
    se = np.sqrt(np.diag(np.linalg.inv(info)))
    rows = []
    for term, reported in terms.items():
        i = x.columns.get_loc(term)
        odds = np.exp(beta[i] + np.array([0, -1, 1]) * norm.ppf(0.975) * se[i])
        rows.append(
            {
                "label": description,
                "term": term,
                "n": len(y),
                "deaths": int(y.sum()),
                "estimate": [round(float(t), 7) for t in odds],
                "published": reported,
            }
        )
    return rows


def analyze(d):
    # Some durations contain fractions of a day. Count completed days in bins.
    days = np.floor(d.DEATH_TIME)
    assert days.le(42).equals(d.DEATH_TIME.le(42))
    assert days.le(27).equals(d.DEATH_TIME.le(27))
    assert days.max() == 682
    known = d[d.VACCINATION.notna()]
    base = ["men", "OUTPATIENT"]
    full = [*base, "VACCINATION", *CONDITIONS, "combo"]
    models = [
        *model(
            d, [*base, "combo"], {"combo": [0.55, 0.45, 0.68]}, "Table 2 · combination"
        ),
        *model(
            known,
            full,
            {"combo": [0.47, 0.29, 0.76], "VACCINATION": [0.29, 0.12, 0.67]},
            "Table 3 · complete records",
            collapse=True,
        ),
        *model(
            d,
            [*base, "HCQ", "AZ", "IVM"],
            {
                "HCQ": [0.55, 0.44, 0.68],
                "AZ": [0.97, 0.69, 1.37],
                "IVM": [1.08, 0.78, 1.49],
            },
            "Table 4 · separate drugs",
        ),
        *model(
            known,
            ["men", "VACCINATION", *CONDITIONS],
            {"VACCINATION": None},
            "Without care or treatment",
            collapse=True,
        ),
        *model(
            known[known.PERIOD >= 5],
            ["men", "VACCINATION", *CONDITIONS],
            {"VACCINATION": None},
            "Periods 5–7 only",
            collapse=True,
        ),
        *model(
            known,
            ["men", "VACCINATION", *CONDITIONS],
            {"VACCINATION": None},
            "Four age bands",
        ),
        *model(
            known,
            full,
            {"VACCINATION": None},
            "Days 0–27 from admission",
            cut=27,
            collapse=True,
        ),
    ]

    penalized = []
    for cohort, fields, terms, collapse in [
        (d, [*base, "combo"], ["combo"], False),
        (known, full, ["combo", "VACCINATION"], True),
        (d, [*base, "HCQ", "AZ", "IVM"], ["HCQ", "AZ", "IVM"], False),
    ]:
        penalized += model(
            cohort,
            fields,
            dict.fromkeys(terms),
            "Firth sensitivity",
            collapse=collapse,
            firth=True,
        )
    for row, fit in zip(models[:6], penalized, strict=True):
        assert (row["term"], row["n"]) == (fit["term"], fit["n"])
        row["firth"] = fit["estimate"]

    def counts(t):
        return [
            len(t),
            int(t.d42.sum()),
            int(t.DEATH_TIME.le(27).sum()),
            int(t.ICU.sum()),
        ]

    def by_v(t):
        return [
            counts(x)
            for x in [
                t[t.VACCINATION == 1],
                t[t.VACCINATION == 0],
                t[t.VACCINATION.isna()],
            ]
        ]

    # Each row describes a marginal breakdown. Non-reportable groups stay blank.
    groups = []

    def add(label, slices):
        for name, t in slices:
            values = by_v(t)
            groups.append(
                {
                    "group": label,
                    "label": name,
                    "values": [v if v[0] >= 10 else None for v in values],
                    "total": counts(t),
                }
            )

    add("Cohort", [("All patients", d), ("Periods 5–7", d[d.PERIOD >= 5])])
    add("Age", [(name, d[d.AGE == i]) for i, name in enumerate(AGE, 1)])
    add("Sex", [("Women", d[d.SEX == 2]), ("Men", d[d.SEX == 1])])
    add("Period", [(name, d[d.PERIOD == i]) for i, name in enumerate(PERIODS, 1)])
    add(
        "Care at entry",
        [
            ("Outpatient first", d[d.OUTPATIENT == 1]),
            ("Direct admission", d[d.OUTPATIENT == 0]),
        ],
    )
    add(
        "Recorded conditions",
        [("None of nine", d[d.risk == 0]), ("At least one", d[d.risk > 0])],
    )
    add(
        "No recorded condition · age",
        [(name, d[(d.AGE == i) & (d.risk == 0)]) for i, name in enumerate(AGE, 1)],
    )
    add(
        "No recorded condition · sex",
        [
            ("Women", d[(d.SEX == 2) & (d.risk == 0)]),
            ("Men", d[(d.SEX == 1) & (d.risk == 0)]),
        ],
    )
    late = d[d.PERIOD >= 5]
    assert late[late.OUTPATIENT == 0].INPATIENT.eq(1).all()
    add(
        "Care · 22 Mar – Dec 2021",
        [
            ("Outpatient first", late[late.OUTPATIENT == 1]),
            ("Direct admission", late[late.OUTPATIENT == 0]),
        ],
    )
    add(
        "Age · 22 Mar – Dec 2021",
        [(name, late[late.AGE == i]) for i, name in enumerate(AGE, 1)],
    )
    add(
        "Sex · 22 Mar – Dec 2021",
        [("Women", late[late.SEX == 2]), ("Men", late[late.SEX == 1])],
    )
    treatments = []
    for name, t in [
        ("HCQ + azithromycin", d[d.combo == 1]),
        ("Other known regimens", d[d.combo == 0]),
        ("Treatment missing", d[d.combo.isna()]),
    ]:
        treatments.append(
            {
                "name": name,
                "all": counts(t),
                "out": counts(t[t.OUTPATIENT == 1]),
                "direct": counts(t[t.OUTPATIENT == 0]),
                "complete": counts(t[t.VACCINATION.notna()]),
            }
        )
    checks = [
        ["Table 1 · participants", 30423, len(d)],
        ["Table 1 · deaths to day 42", 535, int(d.d42.sum())],
        ["Table 2 · known treatment", 30202, int(d.combo.notna().sum())],
        ["Table 3 · complete records", 16063, len(known)],
        ["Table 3 · combination", 12945, int((known.combo == 1).sum())],
        ["Table 3 · other treatment", 3115, int((known.combo == 0).sum())],
        ["Table 3 · reference period", 1, int(known.PERIOD.min())],
        ["Variant recorded", 21664, int(d.VARIANT.notna().sum())],
        [
            "Complete variant and treatment",
            21664,
            len(d.dropna(subset=["VARIANT", "combo"])),
        ],
    ]
    return {
        "columns": ["patients", "through42", "through27", "icu"],
        "groups": GROUPS,
        "rows": groups,
        "models": models,
        "checks": checks,
        "treatments": treatments,
        "deaths": [
            [l, h, int(days.between(l, h).sum())]
            for l, h in [
                (0, 0),
                (1, 6),
                (7, 13),
                (14, 27),
                (28, 41),
                (42, 42),
                (43, 682),
            ]
        ],
        "history": CONDITIONS,
        "sources": SOURCES,
        "inputs": [{"file": n, "url": URL + f, "sha256": s} for n, f, s in FILES],
        "note": "Time starts at IHU admission. Authors report six-week all-cause mortality. Include day 42 to reproduce their totals. Interval bins use completed days, including fractional durations. Vaccination is a binary field, no dose, date or manufacturer. Original Dryad download unavailable. Public mirror verified against its published checksum after restoring CRLF line endings.",
    }


if __name__ == "__main__":
    result = analyze(load())
    OUT.mkdir(exist_ok=True, parents=True)
    (OUT / "ihu.json").write_text(
        json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    )
    for item in result["models"]:
        print(item["label"], item["term"], item["estimate"])
    print(result["deaths"])
