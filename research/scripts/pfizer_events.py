"""Trace events in missing, all-negative Pfizer weeks to the S1 safety tables.

Run from research with python -m scripts.pfizer_events RESTRICTED.
Only aggregated margins are exported. No person, date, location or narrative links.
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from scripts import pfizer_safety_tables as safety
from scripts.pfizer_assessments import read_diaries
from scripts.pfizer_day0 import KEY, dates, pair, read, require, unique_index
from scripts.pfizer_diaries import BANDS, MAP, daily, metadata, participants, summaries

EVENT = [KEY, "AESEQ"]
COMMON = [
    "AEDECOD",
    "AECAT",
    "AESER",
    "AEREL",
    "AEOUT",
    "AETOXGR",
    "AESTDTC",
    "AEENDTC",
]
FDA = "https://www.fda.gov/media/152256/download#page="
CSR = "https://icandecide.org/wp-content/uploads/2023/04/125742_S1_M5_5351_c4591001-interim-mth6-report-body-1.pdf#page="
SOURCES = [
    ("FDA · August 2021 clinical review, Tables 24–25", FDA + "57"),
    ("FDA · common unsolicited terms, Table 30", FDA + "63"),
    ("FDA · stable HIV subgroup, Table 41", FDA + "91"),
    (
        "Pfizer · summary of clinical safety §2.7.4.2.4.2.1.1.1",
        "https://phmpt.org/wp-content/uploads/2021/12/STN-125742_0_0-Section-2.7.4-summary-clin-safety.pdf#page=76",
    ),
    ("FDA · ages 12–15, Table 15", "https://www.fda.gov/media/149528/download#page=24"),
    (
        "EMA · ages 12–15, Tables 24–25",
        "https://www.ema.europa.eu/en/documents/variation-report/comirnaty-h-c-5735-ii-0030-epar-assessment-report-variation_en.pdf#page=41",
    ),
    (
        "Pfizer · analysis data reviewer’s guide, safety intervals",
        "https://icandecide.org/wp-content/uploads/2022/03/125742_S1_M5_c4591001-A-adrg.pdf#page=84",
    ),
    ("Pfizer · six-month clinical study report, Table 39", CSR + "248"),
    ("Pfizer · six-month clinical study report, Table 14.166", CSR + "1412"),
    (
        "Pfizer · six-month analysis plan §6.1.1",
        "https://phmpt.org/wp-content/uploads/2022/07/125742_S1_M5_5351_c4591001-interim-mth6-sap.pdf#page=48",
    ),
]
# FDA Table 30, vaccine then placebo, participants with any / severe occurrence.
TABLE30 = {
    "Diarrhoea": ([248, 188], [4, 5]),
    "Nausea": ([274, 87], [1, 2]),
    "Chills": ([1365, 120], [18, 0]),
    "Fatigue": ([1463, 379], [24, 2]),
    "Injection site pain": ([2915, 397], [19, 0]),
    "Pain": ([628, 61], [9, 0]),
    "Pyrexia": ([1517, 77], [38, 1]),
    "Arthralgia": ([268, 102], [4, 6]),
    "Myalgia": ([1239, 168], [21, 3]),
    "Headache": ([1339, 424], [25, 10]),
}
PERIODS = {
    "main": ([21926, 21921], [6617, 3048], [6947, 3568]),
    "youth": ([1131, 1129], [68, 67], [72, 71]),
    "subgroup": ([100, 100], [26, 13], [29, 15]),
}


def inputs(root):
    dirs = [root, root / "pfizer-day0", root / "trial-integrity-20261229"]
    meta = metadata()
    p = participants(dirs)
    q, yes = summaries(dirs, meta, p)
    daily(dirs, meta, p, q, yes)
    q = q[q.negative].reset_index()
    q["clock"] = q.VAX101TM.where(q.dose.eq(1), q.VAX102TM)
    raw = read(dirs, "ae", "AESEQ AESHOSP " + " ".join(COMMON))
    raw = raw[raw.AECAT.eq("ADVERSE EVENT")].merge(q, on=KEY)
    raw["day"] = dates(raw.AESTDTC) - raw.ref
    raw = raw[raw.day.between(0, 6) & (raw.day + raw.ref).le(raw.BDCSRDT)].copy()
    p, a, meta["adae"] = safety.load(root)
    p = safety.populations(p).join(
        unique_index(read(dirs, "s1", "VAX101 VAX102 UNBLNDDT"))
    )
    more = read_diaries(
        dirs,
        "adae",
        "AESEQ AESTDTC AEENDTC AEREL AETOXGR VAXNO AETPDOS AEIMMFL",
        meta["adae"],
    )
    a = a.join(safety.classify(p, a).drop(columns=EVENT)).merge(
        more, on=EVENT, validate="1:1", how="left"
    )
    return (
        q,
        raw,
        p,
        a,
        {k: meta[k]["sha256"] for k in ("ae", "adae", "s1", "ce", "face", "vs")},
    )


def link_events(raw, a):
    e = raw.merge(
        a[
            EVENT
            + COMMON
            + ["ATOXGRN", "AREL", "VAXNO", "AETPDOS", "AEIMMFL", "ASTDT", "TRT01AN"]
        ],
        on=EVENT,
        how="left",
        validate="1:1",
        suffixes=("", "_analysis"),
        indicator=True,
    )
    require(e._merge.eq("both").all(), "Unmatched event")
    for col in COMMON:
        require(e[col].eq(e[col + "_analysis"]).all(), "Analysis changed " + col)
    require(
        e.ATOXGRN.eq(e.AETOXGR.astype(int)).all() and e.AEREL.eq(e.AREL).all(),
        "Analysis grade or attribution",
    )
    require(
        e.VAXNO.eq(e.dose).all()
        and e.TRT01AN.eq(e.vac.map({True: 8, False: 9})).all()
        and e.ASTDT.eq(e.ref + e.day).all(),
        "Dose, date or arm mismatch",
    )
    t = pd.to_datetime(e.AESTDTC, format="%Y-%m-%dT%H:%M", errors="coerce")
    e["delta"] = 1440 * e.day + t.dt.hour * 60 + t.dt.minute - e.clock / 60
    require(
        e.delta.isna().eq(e.AESTDTC.str.len().eq(10)).all()
        and e.delta.dropna().ge(0).all(),
        "Time parsing",
    )
    require(
        e.delta.fillna(-1).eq(e.AETPDOS.fillna(-1)).all()
        and e.AEIMMFL.eq("Y").eq(e.delta.le(30)).all(),
        "Timing mismatch",
    )
    return e


def people(z):
    return pair(z.drop_duplicates(KEY))


def describe(q, e):
    require(
        len(q) == 686
        and len(e) == 84
        and e[[KEY, "dose"]].drop_duplicates().shape[0] == e[KEY].nunique(),
        "Cohort changed",
    )

    def measure(label, z, base=None):
        d = {"label": label, "events": pair(z), "people": people(z)}
        if base is not None:
            d.update(weeks=pair(base), eligible=people(base))
        return d

    out = {"total": measure("All", e, q)}
    for field, key, names in [
        ("dose", "dose", {1: "Dose 1", 2: "Dose 2"}),
        ("age_band", "age", {k: k for k in BANDS}),
        ("SEX", "sex", {"F": "Female", "M": "Male"}),
    ]:
        out[key] = [
            measure(title, e[e[field].eq(val)], q[q[field].eq(val)])
            for val, title in names.items()
        ]
    out["day"] = [measure(f"Day {i}", e[e.day.eq(i)]) for i in range(7)]
    limits = [-1, 30, 120, 360, 1440, 2880, float("inf")]
    buckets = pd.cut(e.delta, limits, labels=False).fillna(6)
    out["hours"] = [
        measure(label, e[buckets.eq(i)])
        for i, label in enumerate(
            [
                "≤30 min",
                ">30 min–2 h",
                ">2–6 h",
                ">6–24 h",
                ">24–48 h",
                ">48 h",
                "Time unknown",
            ]
        )
    ]
    worst = e.sort_values("ATOXGRN").drop_duplicates(KEY, keep="last")
    out["grade"] = [
        dict(
            **measure(label, e[e.ATOXGRN.eq(i)]),
            highest=pair(worst, worst.ATOXGRN.eq(i)),
        )
        for i, label in enumerate(["Mild", "Moderate", "Severe", "Grade 4+"], 1)
    ]
    require(e.ATOXGRN.isin([1, 2, 3]).all(), "Extend severity analysis")
    out["terms"] = []
    for term, z in e.groupby("AEDECOD"):
        row = {"label": term, "count": len(z), "diary": term in MAP.values()}
        if len(z) >= 3:
            row.update(
                measure(term, z), grades=[int(z.ATOXGRN.eq(i).sum()) for i in [1, 2, 3]]
            )
        out["terms"].append(row)
    out["terms"].sort(key=lambda row: -row["count"])
    for key, mask in {
        "serious": e.AESER.eq("Y"),
        "hospital": e.AESHOSP.eq("Y"),
        "related": e.AEREL.eq("RELATED"),
        "resolved": e.AEOUT.eq("RECOVERED/RESOLVED"),
        "diary_terms": e.AEDECOD.isin(MAP.values()),
        "unknown_day0": e.delta.isna() & e.day.eq(0),
        "first_two_days": e.day.le(1),
        "timed": e.delta.notna(),
        "within_24h": e.delta.le(1440),
    }.items():
        out[key] = measure(key, e[mask])
    serious = e[e.AESER.eq("Y")]
    require(
        serious.AEREL.eq("NOT RELATED").all()
        and serious.AESHOSP.eq("Y").all()
        and set(serious.AEDECOD) == {"Acute myocardial infarction", "Fall"},
        "Serious event reconciliation",
    )
    out["serious_severe"] = int(serious.ATOXGRN.eq(3).sum())
    out["outcomes"] = {k: int(v) for k, v in e.AEOUT.value_counts().items()}
    out["median_minutes"] = int(e.delta.median())
    out["multiplicity"] = {
        str(int(k)): int(v)
        for k, v in e.groupby(KEY).size().value_counts().sort_index().items()
    }
    return out


def recount(z, reported):
    observed = people(z)
    remainder = people(z[~z.target])
    return {
        "reported": reported,
        "observed": observed,
        "without": remainder,
        "change": [n - m for n, m in zip(observed, remainder, strict=True)],
    }


def reports(p, a, e):
    a["target"] = a.set_index(EVENT).index.isin(e.set_index(EVENT).index)
    a["vac"] = a.TRT01AN.eq(8)
    base = p.SAFFL.eq("Y") & p.TRT01AN.isin([8, 9])
    scopes = {
        "main": p.month1,
        "youth": base & p.AGEGR1.eq("12-15 Years"),
        "subgroup": base & p.HIVFL.eq("Y") & p.AGEGR1N.isin([2, 5]),
    }
    require(pd.DataFrame(scopes).sum(axis=1).le(1).all(), "Overlap")
    out = {}
    youth_overlap = None
    for name, pop in scopes.items():
        n, m, b = PERIODS[name]
        require(pair(p, pop) == n, "Changed population " + name)
        subset = a[a[KEY].isin(p.index[pop]) & a.AECAT.eq("ADVERSE EVENT")]
        m1 = subset[subset.VPHASEN.isin([1, 2])]
        full = subset[subset.VPHASEN.isin([1, 2, 3, 99])]
        if name == "main":
            for eligible, flag in [(m1, "month1"), (full, "blind")]:
                require(
                    eligible.index.equals(a.index[a[flag]]), "Window definition " + flag
                )
        selected = m1[m1.target]
        if name == "youth":
            youth_overlap = selected.loc[
                selected[KEY].isin(m1.loc[m1.AESER.eq("Y"), KEY]), KEY
            ].nunique()
        out[name] = {
            "n": n,
            "events": len(selected),
            "people": selected[KEY].nunique(),
            "month1": recount(m1, m),
            "blind": recount(full, b),
        }
    require(sum(s["events"] for s in out.values()) == len(e), "Unattributed events")
    for win in ["month1", "blind"]:
        require(
            all(row[win]["reported"] == row[win]["observed"] for row in out.values()),
            "Unreconciled headline",
        )
    m = a[a.month1]
    checks = {}
    for term, (any_count, high) in TABLE30.items():
        z = m[m.AEDECOD.eq(term)]
        checks[term] = {
            "any": recount(z, any_count),
            "severe": recount(z[z.ATOXGRN.ge(3)], high),
            "target": int(z.target.sum()),
        }
    serious = {}
    for win, printed, acute in [
        ("month1", [127, 116], [3, 1]),
        ("blind", [268, 268], [6, 3]),
    ]:
        z = a[a[win] & a.AESER.eq("Y")]
        serious[win] = dict(**recount(z, printed), target=pair(z, z.target))
        for term, expected in [
            ("Acute myocardial infarction", acute),
            ("Fall", [0, 1]),
        ]:
            serious[win][term] = {
                "observed": people(z[z.AEDECOD.eq(term)]),
                "reported": expected,
            }
    second = (
        p.month1 & p.VAX102DT.notna() & p.VAX101.eq(p.VAX102) & p.VAX102DT.le(p.BDCSRDT)
    )
    immediate = []
    for dose, mask, expected in [(1, p.month1, [105, 81]), (2, second, [71, 54])]:
        z = m[m.AEIMMFL.eq("Y") & m.VPHASEN.eq(dose) & m[KEY].isin(p.index[mask])]
        immediate.append(dict(dose=dose, n=pair(p, mask), **recount(z, expected)))
    return {
        "groups": out,
        "common": checks,
        "serious": serious,
        "immediate": immediate,
        "youth_with_any_serious": int(youth_overlap),
    }


def audit(root):
    q, raw, p, a, hashes = inputs(root)
    e = link_events(raw, a)
    return {
        "order": ["BNT162b2", "Placebo"],
        "linked": len(e),
        "matched_fields": COMMON,
        "breakdowns": describe(q, e),
        "reports": reports(p, a, e),
        "sha256": hashes,
        "sources": [{"title": t, "url": u} for t, u in SOURCES],
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("restricted", type=Path)
    print(
        json.dumps(
            audit(cli.parse_args().restricted),
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )
    )
