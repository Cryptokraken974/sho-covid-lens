"""Cross-tabulate blinded trial follow-up. See docs/EXPLORER_TRIALS.md."""

import argparse
import itertools
import json
from pathlib import Path

import dayzero_trials as trial
import numpy as np
import pandas as pd
from dayzero_trials import require

OUT = trial.OUT.with_name("explorer_trials.json")
COLUMNS = [
    "product",
    "age",
    "sex",
    "period",
    "window",
    "dose",
    "health",
    "prior",
    "vDeaths",
    "vTime",
    "cDeaths",
    "cTime",
    "vN",
    "cN",
]
WINDOWS = [
    ("0+", 0, None),
    ("0", 0, 0),
    ("1–6", 1, 6),
    ("0–6", 0, 6),
    ("7–13", 7, 13),
    ("0–13", 0, 13),
    ("14–27", 14, 27),
    ("28+", 28, None),
]


def second_injection(product, p):
    """Require a record of a second study injection in the blinded period."""
    if product == "Pfizer":
        # The two releases agree on all four fields in dayzero_trials.pfizer.
        # A lone date without an intervention does not document vaccination.
        require(
            (p.VAX102DT.notna() & p.VAX102.eq("")).sum() == 1
            and not (p.VAX102DT.isna() & p.VAX102.ne("")).any()
            and p.VAX10UDT.notna().equals(p.VAX10U.ne("")),
            "Review Pfizer product and date completeness",
        )
        planned = p.VAX102DT.where(p.VAX102.ne(""))
        extra = p.VAX10UDT.where(p.VAX10UDT.le(p.BDCSRDT))
        require(
            extra.notna().sum() == 1
            and not (extra.notna() & planned.le(p.BDCSRDT)).any(),
            "Review unplanned blinded injections",
        )
        date = pd.to_datetime(
            planned.where(planned.le(p.BDCSRDT)).fillna(extra),
            origin="1960-01-01",
            unit="D",
        )
        expected_gap = 21
    else:
        date = pd.to_datetime(p.DOSE2DT, errors="raise")
        stamp = pd.to_datetime(p.DOS2DTM, errors="raise").dt.normalize()
        require(
            date.notna().equals(p.DOSE2FL.eq("Y"))
            and (date.eq(stamp) | (date.isna() & stamp.isna())).all(),
            "Review Moderna second injection dates",
        )
        expected_gap = 28
    gap = (date - p.start).dt.days
    require(
        not (date.le(p.start) | date.gt(p.end)).any() and gap.median() == expected_gap,
        "Second injection outside follow-up or unexpected spacing",
    )
    return date


def strata(product, p):
    """Only direct evidence of a risk flag or obesity enters Risk recorded."""
    if product == "Pfizer":
        risk = (
            p.COMBODFL.eq("Y")
            | (p.age.ge(16) & p.BMICAT.eq("Obese"))
            | (p.age.lt(16) & p.OBESEFL.eq("Y"))
        )
    else:
        risk = p.RISKGR1.eq("At Risk") | pd.to_numeric(p.BMIBL, errors="coerce").ge(30)
    require(not (risk & p.low).any(), "Contradictory risk flags")
    age = pd.cut(
        p.age,
        [11, 17, 39, 59, 74, 110],
        labels=["12–17", "18–39", "40–59", "60–74", "75+"],
    )
    sex = p.sex.map({"M": "Male", "F": "Female"})
    all_rows = ("All", np.ones(len(p), dtype=bool))

    def levels(values):
        return [all_rows] + [
            (v, values.eq(v).to_numpy(dtype=bool)) for v in sorted(values.unique())
        ]

    health = [
        all_rows,
        (trial.HEALTH, p.low.to_numpy(dtype=bool)),
        ("Risk recorded", risk.fillna(False).to_numpy(dtype=bool)),
    ]
    vaccine = p.vac.to_numpy(dtype=bool)
    for (a, am), (s, sm), (h, hm), (i, im) in itertools.product(
        levels(age), levels(sex), health, levels(p.prior)
    ):
        subset = am & sm & hm & im
        v, c = np.flatnonzero(subset & vaccine), np.flatnonzero(subset & ~vaccine)
        if min(len(v), len(c)) >= 100:
            yield a, s, h, i, v, c


def aggregate(product, p):
    # All dates are integer offsets from each person's first injection.
    last = (p.end - p.start).dt.days.to_numpy(dtype=int)
    died = p.death.eq(p.end).to_numpy(dtype=bool)
    split = (
        second_injection(product, p).fillna(p.end + pd.Timedelta(days=1)) - p.start
    ).dt.days.to_numpy(dtype=int)
    zero = np.zeros_like(last)
    new_year = (pd.Timestamp("2021-01-01") - p.start).dt.days.to_numpy(dtype=int)
    require(
        p.start.dt.year.ge(2020).all() and p.end.dt.year.le(2021).all(),
        "Year bins do not cover the trial",
    )
    groups = list(strata(product, p))
    # A missing second date gives Dose 2 an empty interval even on day zero.
    for dose, origin, end in (
        ("First", zero, last),
        ("Dose 1", zero, split - 1),
        ("Dose 2", split, last),
    ):
        for period, year_start, year_end in (
            ("All", zero, last),
            ("2020", zero, new_year - 1),
            ("2021", new_year, last),
        ):
            for window, lo, hi in WINDOWS:
                left = np.maximum(origin + lo, year_start)
                right = np.minimum(year_end, end)
                if hi is not None:
                    right = np.minimum(right, origin + hi)
                days = np.maximum(0, right - left + 1)
                events = died & (last == right) & (days > 0)
                for age, sex, health, prior, v, c in groups:
                    vn, cn = (
                        int(np.count_nonzero(days[v])),
                        int(np.count_nonzero(days[c])),
                    )
                    if min(vn, cn) < 100:
                        continue
                    yield [
                        product,
                        age,
                        sex,
                        period,
                        window,
                        dose,
                        health,
                        prior,
                        int(events[v].sum()),
                        int(days[v].sum()),
                        int(events[c].sum()),
                        int(days[c].sum()),
                        vn,
                        cn,
                    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private", type=Path, default=trial.PRIVATE)
    parser.add_argument("--dossiers", type=Path, default=trial.DOSSIERS)
    args = parser.parse_args()
    trial.PRIVATE, trial.DOSSIERS = args.private, args.dossiers
    ref = json.loads(trial.OUT.read_text(encoding="utf-8"))
    rows = []

    def observe(product, p):
        rows.extend(aggregate(product, p))

    # Do not replace the export if the input hashes or the original results changed.
    for fn, prior in zip((trial.pfizer, trial.moderna), ref["cohorts"], strict=True):
        require(fn(observe)["rows"] == prior["rows"], "Check original trial totals")
    require(trial.SOURCES == ref["sources"], "Source metadata or input changed")
    result = {"columns": COLUMNS, "rows": rows}
    OUT.write_text(
        json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        + "\n",
        encoding="utf-8",
    )
    print(f"{len(rows):,} trial comparisons")


if __name__ == "__main__":
    main()
