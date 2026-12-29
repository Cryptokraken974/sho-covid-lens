"""Reproduce the Pfizer C4591001 S1 safety table populations and adverse event counts.

python -m scripts.pfizer_safety_tables RESTRICTED > data/trial-integrity/pfizer_safety_tables.json
eligibility(root) is for local joins only. Never publish event-level inputs or flags.
"""

import argparse
import json
from pathlib import Path

from scripts.pfizer_assessments import read_diaries
from scripts.pfizer_day0 import (
    BOX,
    KEY,
    ROOT,
    manifest,
    pair,
    read,
    require,
    unique_index,
)

ADSL_FIELDS = "TRT01AN VAX101DT VAX102DT BDCSRDT AGEGR1N AGEGR1 DS3KFL PHASEN SAFFL HIVFL MULENRFL"
ADAE_FIELDS = "AESEQ AECAT AEDECOD AETERM AESER AESDTH ATOXGRN ATOXGR AREL AEOUT AEACN AESUBJDC VPHASEN ASTDT ASTDTF V01DT V02OBDT UNBLNDDT SAFFL TRT01AN VAX101DT BDCSRDT"
EVENT = [KEY, "AESEQ"]


def load(root):
    root = Path(root)
    dirs = [root, root / "pfizer-day0", root / "trial-integrity-20261229"]
    meta = next(
        f
        for f in json.loads((ROOT / "files.json").read_text())
        if f["id"] == "pfizer-adae"
    )
    p = unique_index(read(dirs, "s1", ADSL_FIELDS))
    a = read_diaries(dirs, "adae", ADAE_FIELDS, meta)
    require(
        a.AESEQ.notna().all()
        and not a.duplicated(EVENT).any()
        and a[KEY].isin(p.index).all(),
        "Unresolved event key",
    )
    require(
        a.TRT01AN.fillna(-1).eq(a[KEY].map(p.TRT01AN).fillna(-1)).all(),
        "Inconsistent arm",
    )
    return p, a, meta


def populations(p):
    p = p.copy()
    p["vac"] = p.TRT01AN.eq(8)
    p["month1"] = (
        p.PHASEN.ne(1)
        & p.AGEGR1N.isin([2, 5])
        & p.MULENRFL.ne("Y")
        & p.SAFFL.eq("Y")
        & p.HIVFL.ne("Y")
        & p.TRT01AN.isin([8, 9])
    )
    p["blind"] = (
        p.month1 & p.PHASEN.isin([2, 3, 4]) & p.VAX101DT.notna() & p.BDCSRDT.notna()
    )
    p["six_months"] = p.month1 & p.DS3KFL.eq("Y") & p.vac
    return p


def classify(p, a):
    flags = a[EVENT].copy()
    flags["adult_scope"] = a[KEY].isin(p.index[p.month1])
    ae = a.AECAT.eq("ADVERSE EVENT") & a.SAFFL.eq("Y") & a.ASTDT.notna()
    require(a.loc[ae, "AETERM"].ne("").all(), "Unexpected blank term")
    flags["month1"] = (
        ae
        & flags.adult_scope
        & a.VPHASEN.isin([1, 2])
        & a.ASTDT.le(a.V01DT)
        & (a.UNBLNDDT.isna() | a.UNBLNDDT.gt(a.ASTDT))
    )
    flags["blind"] = (
        ae
        & a[KEY].isin(p.index[p.blind])
        & a.VPHASEN.gt(0)
        & a.ASTDT.between(a.VAX101DT, a.BDCSRDT)
    )
    flags["six_months"] = (
        ae
        & a[KEY].isin(p.index[p.six_months])
        & a.VPHASEN.gt(0)
        & a.ASTDT.le(a.V02OBDT)
    )
    for window in ["month1", "blind", "six_months"]:
        for name, mask in {
            "severe": a.ATOXGRN.eq(3),
            "grade4": a.ATOXGR.eq("GRADE 4"),
            "serious": a.AESER.eq("Y"),
            "related": a.AREL.eq("RELATED"),
            "withdrawal": a.AEACN.eq("DRUG WITHDRAWN") | a.AESUBJDC.eq("Y"),
            "fatal": a.AEOUT.eq("FATAL"),
            "nonserious": a.AESER.eq("N"),
        }.items():
            flags[f"{window}_{name}"] = flags[window] & mask
    return flags


def eligibility(root):
    """Private event-level table flags, keyed by USUBJID and numeric AESEQ."""
    p, a, _ = load(root)
    return classify(populations(p), a)


# Clinical study report (CSR) numbers of participants, in printed order by arm.
# Grade 3, grade 4 and relatedness subrows each require the same qualifying event.
METRICS = (
    "any",
    "related",
    "severe",
    "grade4",
    "serious",
    "serious_related",
    "serious_severe",
    "serious_grade4",
    "withdrawal",
    "withdrawal_related",
    "withdrawal_severe",
    "withdrawal_grade4",
    "fatal",
)
AGES = {"all": None, "16–55": 2, ">55": 5}
CSR = {
    "month1": {
        "all": (
            "29",
            [
                [6617, 5241, 262, 21, 127, 3, 71, 21, 32, 13, 10, 3, 3],
                [3048, 1311, 150, 26, 116, 0, 66, 26, 36, 11, 10, 7, 5],
            ],
        ),
        "16–55": (
            "14.82",
            [
                [4233, 3480, 154, 8, 52, 2, 27, 8, 19, 9, 5, 0, 0],
                [1871, 882, 74, 11, 49, 0, 31, 11, 20, 7, 4, 3, 2],
            ],
        ),
        ">55": (
            "14.83",
            [
                [2384, 1761, 108, 13, 75, 1, 44, 13, 13, 4, 5, 3, 3],
                [1177, 429, 76, 15, 67, 0, 35, 15, 16, 4, 6, 4, 3],
            ],
        ),
    },
    "blind": {
        "all": (
            "31",
            [
                [6947, 5246, 356, 48, 268, 4, 148, 48, 45, 13, 10, 15, 15],
                [3568, 1313, 256, 54, 268, 1, 156, 54, 51, 12, 12, 16, 14],
            ],
        ),
        "16–55": (
            "14.106",
            [
                [4396, 3484, 193, 13, 103, 3, 56, 13, 22, 9, 5, 3, 3],
                [2136, 884, 124, 20, 117, 1, 75, 20, 28, 8, 6, 5, 4],
            ],
        ),
        ">55": (
            "14.107",
            [
                [2551, 1762, 163, 35, 165, 1, 92, 35, 23, 4, 5, 12, 12],
                [1432, 429, 132, 34, 151, 0, 81, 34, 23, 4, 6, 11, 10],
            ],
        ),
    },
    "six_months": {
        "all": ("33", [[3454, 2245, 248, 23, 190, 2, 116, 23, 1, 0, 0, 0, 0]]),
        "16–55": ("14.144", [[2013, 1386, 121, 9, 73, 2, 42, 9, 0, 0, 0, 0, 0]]),
        ">55": ("14.145", [[1441, 859, 127, 14, 117, 0, 74, 14, 1, 0, 0, 0, 0]]),
    },
}

# FDA clinical review Table 25: n, any, non-serious, serious, withdrawal and fatal.
FDA_METRICS = ("n", "any", "nonserious", "serious", "withdrawal", "fatal")
FDA25 = {
    "month1": {
        "all": [[21926, 6617, 6557, 127, 32, 3], [21921, 3048, 2996, 116, 36, 5]],
        "16–55": [[12995, 4233, 4207, 52, 19, 0], [13026, 1871, 1855, 49, 20, 2]],
        ">55": [[8931, 2384, 2350, 75, 13, 3], [8895, 1177, 1141, 67, 16, 3]],
    },
    "blind": {
        "all": [[21926, 6947, 6818, 268, 45, 15], [21921, 3568, 3433, 268, 51, 14]],
        "16–55": [[12995, 4396, 4347, 103, 22, 3], [13026, 2136, 2086, 117, 28, 4]],
        ">55": [[8931, 2551, 2471, 165, 23, 12], [8895, 1432, 1347, 151, 23, 10]],
    },
}


def comparison(row, metrics, expected):
    require(
        all(len(arm) == len(metrics) for arm in expected),
        "Incomplete published comparison",
    )
    diffs = []
    for arm, values in enumerate(expected):
        for metric, printed in zip(metrics, values, strict=True):
            if row[metric][arm] != printed:
                diffs.append(
                    {
                        "arm": ["BNT162b2", "Placebo"][arm],
                        "metric": metric,
                        "printed": printed,
                        "reconstructed": row[metric][arm],
                    }
                )
    count = len(metrics) * len(expected)
    return {"checked": count, "matched": count - len(diffs), "differences": diffs}


def summarize(p, a, flags, window, age):
    active = p[window]
    if AGES[age] is not None:
        active = active & p.AGEGR1N.eq(AGES[age])
    q = p[active]
    n_arms = 1 if window == "six_months" else 2
    table, printed = CSR[window][age]
    f = flags[flags[window] & flags[KEY].isin(q.index)].copy()
    f["vac"] = f[KEY].map(q.vac)

    def people(mask):
        return pair(q, q.index.isin(f.loc[mask, KEY]))[:n_arms]

    row = {
        "age": age,
        "csr_table": table,
        "n": pair(q)[:n_arms],
        "event_records": pair(f)[:n_arms],
        "any": people(f[window]),
    }
    for metric in [*METRICS[1:], "nonserious"]:
        mask = f[window]
        for term in metric.split("_"):
            mask = mask & f[f"{window}_{term}"]
        row[metric] = people(mask)
    row["grade_3_or_4"] = people(f[f"{window}_severe"] | f[f"{window}_grade4"])
    row["serious_or_severe"] = people(f[f"{window}_serious"] | f[f"{window}_severe"])
    row["day_zero"] = people(a.loc[f.index, "ASTDT"].eq(a.loc[f.index, "VAX101DT"]))
    row["partial_onset_records"] = pair(f, a.loc[f.index, "ASTDTF"].ne(""))[:n_arms]
    row["csr_comparison"] = comparison(row, METRICS, printed)
    if window in FDA25:
        row["fda_comparison"] = comparison(row, FDA_METRICS, FDA25[window][age])
    return row


def audit(root):
    p, a, meta = load(root)
    p = populations(p)
    flags = classify(p, a)
    windows = {w: {age: summarize(p, a, flags, w, age) for age in AGES} for w in CSR}
    checks = {}
    for name in ("csr", "fda"):
        items = [
            row[f"{name}_comparison"]
            for group in windows.values()
            for row in group.values()
            if f"{name}_comparison" in row
        ]
        checks[name] = {
            k: sum(item[k] for item in items) for k in ("checked", "matched")
        }
    base = (
        p.SAFFL.eq("Y") & p.PHASEN.ne(1) & p.MULENRFL.ne("Y") & p.TRT01AN.isin([8, 9])
    )
    return {
        "order": ["BNT162b2", "Placebo"],
        "checks": checks,
        "age_12_15_outside_16plus": pair(p, base & p.AGEGR1N.eq(1) & p.HIVFL.ne("Y")),
        "hiv_positive_outside_16plus_analysis": pair(
            p, base & p.AGEGR1N.isin([2, 5]) & p.HIVFL.eq("Y")
        ),
        "windows": windows,
        "methods": METHODS,
        "sha256": {"adae": meta["sha256"], "adsl": manifest()["s1"]["sha256"]},
        "sources": [
            {"title": "Pfizer C4591001 S1 ADAE", "url": BOX + meta["reference"]},
            {
                "title": "Pfizer C4591001 S1 ADSL",
                "url": BOX + manifest()["s1"]["reference"],
            },
        ]
        + SOURCES,
    }


METHODS = [
    "C4591001 S1. Age 16+ safety population, assigned to the administered group by TRT01AN 8 or 9. Use SAFFL=Y, PHASEN other than 1, AGEGR1N 2 or 5, MULENRFL and HIVFL other than Y. The 12–15 group and participants flagged HIV positive are outside these tables. Their absence here says nothing about whether they had adverse events.",
    "Use ADAE records with AECAT=ADVERSE EVENT and an analysis start date (ASTDT). Pfizer derives vaccination phases from dates and available times. Day zero is the first injection date and eligible same-day events are retained. The sponsor's analysis date can be imputed for incomplete source dates. Partial onset counts refer to nonblank ASTDTF. Day zero is based on ASTDT and can include imputed onset dates.",
    "Month 1 uses vaccination phases 1 or 2 through V01DT, before unblinding. V01DT uses the protocol visit with fallback dates such as dose 2 plus 35 days or dose 1 plus 58 days, capped at the day before unblinding. Blinded follow-up uses PHASEN 2, 3 or 4, VPHASEN above zero and VAX101DT through BDCSRDT inclusive.",
    "The six-month table includes only the vaccine arm. It uses DS3KFL=Y for recipients of two planned BNT162b2 doses with at least 168 days of follow-up after dose 2. Include VPHASEN above zero through V02OBDT regardless of unblinding. This selected group cannot measure mortality from first injection in the original cohort.",
    "Each count is a distinct participant unless labelled records. Serious means AESER=Y and severe means grade 3 (ATOXGRN=3). Grade 4 is life-threatening. Related uses the recorded AREL assessment. Withdrawal uses drug withdrawn or AESUBJDC=Y. Fatal uses AEOUT=FATAL in the event window, distinct from all deaths dated in that interval. Subrows such as serious and severe require both properties on the same event. Categories overlap.",
    "Check FDA clinical review table 25 directly against the two blinded windows. Recheck the six-month clinical study report (CSR) counts for all three windows by age and overall. The FDA check repeats the same six denominators across both windows. The CSR check uses participant counts, including the numerators in incidence-rate tables, and excludes rates and percentages. These source comparisons overlap.",
]
REPORT = "https://phmpt.org/wp-content/uploads/2023/04/125742_S1_M5_5351_c4591001-interim-mth6-report-body.pdf"
SOURCES = [
    {
        "title": "FDA clinical review · table 25, p. 57",
        "url": "https://www.fda.gov/media/152256/download#page=57",
    },
    {
        "title": "Pfizer S1 six-month CSR · tables 29, 31, 33, pp. 141, 184, 193",
        "url": REPORT + "#page=141",
    },
    {
        "title": "Pfizer S1 age tables · 14.82–83, 14.106–107, 14.144–145",
        "url": REPORT + "#page=599",
    },
    {
        "title": "Pfizer clinical safety summary · pp. 76, 116 and 170",
        "url": "https://phmpt.org/wp-content/uploads/2021/12/STN-125742_0_0-Section-2.7.4-summary-clin-safety.pdf#page=76",
    },
    {
        "title": "Pfizer S1 analysis reviewer guide · tables 6, 7 and 9",
        "url": "https://phmpt.org/wp-content/uploads/2022/03/125742_S1_M5_c4591001-A-adrg.pdf#page=38",
    },
    {
        "title": "S1 ADaM define.xml · V01DT, BDCSRDT, V02OBDT and DS3KFL",
        "url": BOX + "2199083524302",
    },
    {
        "title": "S1 ADAE derivation SAS · analysis date, grading and vaccination phase",
        "url": BOX + "2199083435502",
    },
    {
        "title": "S1 SAS · adae-s091-all-pd2-p3-saf1, through month 1",
        "url": BOX + "2199083505102",
    },
    {
        "title": "S1 SAS · adae-s092-all-unb-p3-saf, blinded observation",
        "url": BOX + "2199083433102",
    },
    {
        "title": "S1 SAS · adae-s091-all-pd2-p3-saf2, six-month subset",
        "url": BOX + "2199083430702",
    },
]

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    print(json.dumps(audit(cli.parse_args().root), indent=2, ensure_ascii=False))
