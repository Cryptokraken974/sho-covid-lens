"""Generate aggregate, source-specific tables for the public explorer."""

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import duckdb
import numpy as np
from ade_inputs import product
from dayzero_czech import (
    DIGEST,
    EXACT,
    OUT,
    PRIV,
    PRODUCTS,
    ROOT,
    WEEK,
    histogram,
    make_table,
    report,
)
from dcci import MAIN, matrix
from older import BRANDS, PERIODS, TIME, N, Study, cohort, prepare


def save(name, table):
    print(name, len(table["rows"]), "aggregate comparisons", flush=True)
    (OUT / f"explorer_{name}.json").write_text(
        json.dumps(table, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        + "\n"
    )


def daily(db, path, work):
    raw = Path(work) / "daily.csv"
    with raw.open("wb") as stream:
        subprocess.run(["tar", "-xOf", str(path)], stdout=stream, check=True)
    make_table(db, raw, False)
    table = report(False, db, explorer_product=product)
    ref = json.loads((ROOT / "data/ade/timing.json").read_text())
    assert table["stats"]["cohort"] == ref["cohort"]
    index = {tuple(r[:6]): r[6:] for r in table["rows"]}
    for r in ref["rows"]:
        if r[2:6] != [0, 0, 0, 0]:
            continue
        dose = "Dose 5+" if r[1] == 5 else f"Dose {r[1]}" if r[1] else "Latest"
        values = index[PRODUCTS[r[0]], "All", "All", "All", "0", dose]
        assert values[:4] == r[6:10] and values[7:9] == [r[11], r[10]]
    save("daily", table)


AGE = [
    ("All", 7, 101),
    *((f"{a}–{a + 9}", a, a + 9) for a in range(7, 87, 10)),
    ("87–101", 87, 101),
    ("87–91", 87, 91),
    ("92–96", 92, 96),
    ("97–101", 97, 101),
]
FIELDS = [
    "product",
    "age",
    "sex",
    "period",
    "window",
    "dose",
    "health",
    "vDeaths",
    "vTime",
    "cDeaths",
    "cTime",
    "R",
    "S",
    "varianceTerm",
    "vExcludedTime",
    "vExcludedDeaths",
    "weight",
]


def weekly(db, path, work):
    # The independent weekly source has first positive, DCCI and death WEEK.
    # Treat a default score on a placeholder as missing by requiring infection 1.
    prepare(db, path, last_birth=2010)
    assert (
        db.sql(
            "select count(*) from src where score is null or score not between 0 and 5"
        ).fetchall()[0][0]
        == 0
    )
    ref = json.loads((ROOT / "data/dcci/analysis.json").read_text())
    for score in range(6):
        weekly_score(db, ref, score)


def weekly_score(db, ref, score):
    label = str(score) if score < 5 else "5+"
    d = cohort(db, f"score={score} and {MAIN}")
    st = Study(d)
    ages = np.zeros(st.ng, int)
    ages[st.g] = 2017 - d["birth"]  # lower bound of 5-year age band in 2021
    groups = [
        (age, sex, (ages >= lo) & (ages <= hi) & ((st.sexes == j) if j else True))
        for age, lo, hi in AGE
        for j, sex in enumerate(["All", "Female", "Male"])
    ]
    rows = []

    def record(v, a, brand, dose, window):
        if v.sum() < 100:
            return
        m = matrix(v, a, st.t0, st.d0)
        for i, period in enumerate(PERIODS):
            bygroup = m[:, :, TIME == i].sum(axis=2) if i else m.sum(axis=2)
            for age, sex, mask in groups:
                val = bygroup[:, mask].sum(axis=1)
                if val[1] + val[7] < 100:
                    continue
                rows.append(
                    [
                        brand,
                        age,
                        sex,
                        period,
                        window,
                        dose,
                        label,
                        *[
                            round(float(x), 10) if j in (4, 5, 6, 9) else int(x)
                            for j, x in enumerate(val)
                        ],
                    ]
                )

    for number in range(6):
        dose = f"Dose {number}" if number else "First"
        start = d["d" + str(number or 1)]
        # A later dose in the same week owns the entire week. Count only
        # time in the selected dose, even for dose 5 if a sixth is given.
        stop = (
            st.end
            if not number
            else np.minimum.reduce(
                [st.end] + [d[f"d{i}"] for i in range(number + 1, 8)]
            )
        )
        use = st.take & (start < stop)
        codes = d["p" + str(number or 1)]
        selections = [
            np.flatnonzero(use & (np.isin(codes, c) if number else (d["brand"] == j)))
            for j, c in enumerate(BRANDS, 1)
        ]
        for window, lo, hi in [
            ("0+", 0, N),
            ("0", 0, 1),
            ("1", 1, 2),
            ("2+", 2, N),
        ]:
            totalV, totalD = np.zeros_like(st.v), np.zeros_like(st.a)
            for b, idx in zip(PRODUCTS[1:], selections, strict=True):
                x, y = start[idx], stop[idx]
                v, a = histogram(
                    st.g[idx],
                    np.minimum(x + lo, y),
                    np.minimum(x + hi, y),
                    st.dead[idx],
                    st.ng,
                    N,
                )
                record(v, a, b, dose, window)
                totalV += v
                totalD += a
            if not number and window == "0+":
                assert np.array_equal(totalV, st.v) and np.array_equal(totalD, st.a)
            record(totalV, totalD, PRODUCTS[0], dose, window)
    key = ["All three", "87–101", "All", "All", "0+", "First", label]
    (check,) = [r[7:] for r in rows if r[:7] == key]
    prev = ref["signals"][score]["values"]
    assert np.allclose(check, prev[:9] + [prev[13]], rtol=0, atol=1e-8)
    save(f"weekly{score}", {"columns": FIELDS, "rows": rows})


def run(kind):
    name = EXACT if kind == "daily" else WEEK
    path = Path(os.environ.get("CVL_INPUTS", PRIV)) / name
    assert not path.is_symlink() and (path.stat().st_mode & 0o077) == 0
    assert hashlib.sha256(path.read_bytes()).hexdigest() == DIGEST[name]
    with tempfile.TemporaryDirectory() as work, duckdb.connect() as db:
        db.execute("set threads=5")
        db.execute("set temp_directory=?", [work])
        db.execute("set memory_limit='4GB'")
        (daily if kind == "daily" else weekly)(db, path, work)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=["daily", "weekly"])
    run(parser.parse_args().source)
