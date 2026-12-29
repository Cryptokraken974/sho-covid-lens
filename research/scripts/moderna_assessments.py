"""Audit P301 Part A missed assessments, distinct fatal outcomes and observation time.

Run as a module from research. The only output is a disclosure-limited aggregate.
"""

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

import pandas as pd

from scripts.moderna_day0 import (
    ARMS,
    INPUTS,
    RELEASE,
    iso,
    load,
    pair,
    require,
    subjects,
)

EXTRA = {
    "adae": (
        "moderna-p301-s3-adae.jmp",
        "2204343338332",
        "09c71604c710619abf69d250b00871a66efdf447de1d54feb5e6a86cb16e82e4",
    ),
    "mh": (
        "moderna-p301-s3-mh.jmp",
        "2204343383932",
        "ffb6ada623a0ae13c7353b79e6dec6e4514766a5604f009587ea3d1c6d4f4211",
    ),
    "admh": (
        "moderna-p301-s3-admh.jmp",
        "2204343388732",
        "0514552e0c80a51054f7526f88b11fc06e9ca5164010c39852e819fb95650db8",
    ),
    "dd": (
        "moderna-p301-s3-dd.xpt",
        "2204343379132",
        "c2151a533340d92b5aec43acd468648f3690cba65131a64dd08bc9b67b48ffe7",
    ),
    "ho": (
        "moderna-p301-s3-ho.xpt",
        "2204342591932",
        "3832f64bfccff8c8a6d5969c6ee335c986b48832d11d40deed2266e1ea33d3eb",
    ),
}
REVIEW = "01a8c920d541bb11f7ac7f7ce432d0522e4639266b3bcbe2b8f3f17b82404202"
SOURCES = [
    {
        "title": "SPIKEVAX clinical review · Deaths, Table 37 and footnotes",
        "url": "https://www.fda.gov/media/156342/download#page=79",
    },
    {
        "title": "P301 · Statistical analysis plan, Part A",
        "url": "https://cdn.clinicaltrials.gov/large-docs/27/NCT04470427/SAP_001.pdf#page=32",
    },
    {
        "title": "On the Need for Landmark Analysis or Time-dependent Covariates",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC10175158/",
    },
] + [
    {"title": "P301 S3 · " + k.upper(), "url": RELEASE + item[1]}
    for k, item in {**INPUTS, **EXTRA}.items()
    if k in {"adsl", "dm", "ex", "ae", "addv", *EXTRA}
]
BINS = [-1, 0, 6, 13, 27, 55, 89, 119, 999]
BANDS = ["Day 0", "1–6", "7–13", "14–27", "28–55", "56–89", "90–119", "120+"]
AGE = ["18–64", "65–74", "75+"]
RISK = ["RSKF" + str(k) for k in range(1, 7)]
CONDITIONS = [
    "Hypertension",
    "Chronic obstructive pulmonary disease",
    "Depression",
    "Coronary artery disease",
    "Hypercholesterolaemia",
    "Type 2 diabetes mellitus",
    "Anxiety",
]


def check_review(pdf, dead):
    """Match published relative-day fields without retaining a crosswalk."""
    require(
        hashlib.sha256(pdf.read_bytes()).hexdigest() == REVIEW, "Review PDF version"
    )
    text = subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"], text=True)
    table = text.split("Table 37. Deaths From Dose 1 Through")[1].split(
        "Source: Adapted"
    )[0]
    tuples = Counter(
        re.findall(r"(mRNA-1273|Placebo)\s+(\d+)/([MF])\s+(\d)\s+(\d+)", table)
    )

    def match_key(r):
        return (
            r.TRT01P,
            str(int(r.AGE)),
            r.SEX,
            "2" if pd.notna(r.DOSE2DT) else "1",
            str((r.DTHDT - r.latest).days + 1),
        )

    observed = Counter(match_key(r) for r in dead.itertuples())
    require(
        all(tuples[k] == count == 1 for k, count in observed.items()),
        "Nonunique or absent FDA match",
    )
    # In the layout extraction the updated cause wraps on both sides of
    # a line containing only the matching demographics and relative day.
    revised = re.search(
        r"Head injury \(updated to .toxicity to\s+(mRNA-1273|Placebo)\s+(\d+)/([MF])\s+(\d)\s+(\d+)\s+various agents.b\)",
        table,
    )
    unknown = set(
        re.findall(
            r"(mRNA-1273|Placebo)\s+(\d+)/([MF])\s+(\d)\s+(\d+)\s+Deathe\b", table
        )
    )
    require(
        revised
        and "e. Unknown cause of death" in text
        and "b. Updated with information received after the database lock" in text,
        "Review footnotes",
    )
    revised_ids = [
        r.Index for r in dead.itertuples() if match_key(r) == revised.groups()
    ]
    unknown_ids = [r.Index for r in dead.itertuples() if match_key(r) in unknown]
    return len(observed), revised_ids, unknown_ids


def cohort(root):
    d = subjects(root)
    p = d[d.RANDFL.eq("Y") & d.DOSE1FL.eq("Y")].copy()
    require(
        p.stop.notna().all() and p.CUTOFFDT.eq(pd.Timestamp("2021-03-26")).all(),
        "End date",
    )
    p["latest"] = p.DOSE2DT.fillna(p.TR01SDT)
    p["dead"] = p.DTHDT.between(p.TR01SDT, p.stop)
    p["days"] = (p.stop - p.TR01SDT).dt.days + 1
    require(
        p.loc[p.dead, "first"].eq(p.loc[p.dead, "TRT01P"]).all()
        and p.latest[p.dead].le(p.DTHDT[p.dead]).all(),
        "Dose order or product",
    )
    v = load(root, "addv", ["APERIOD", "DVSCAT", "DVSIG", "DVSTDTC", "DVTERM"])
    m = v[
        v.USUBJID.isin(p.index)
        & v.APERIOD.eq(1)
        & v.DVSCAT.eq("Missing Endpoint Assessments")
        & v.DVSIG.eq("SIGNIFICANT")
    ].copy()
    m["day"] = iso(m.DVSTDTC)
    require(m.day.notna().all(), "Missing flag date")
    p["when"] = m.groupby("USUBJID").day.min()
    p["flag"] = p.when.notna()
    p["lag"] = (p.when - p.TR01SDT).dt.days
    return p, m


def tally(p, mask, days=None, events=None):
    if days is None:
        days = p.days
    if events is None:
        events = p.dead
    return {
        "n": pair(p.TRT01P, mask),
        "deaths": pair(p.TRT01P, mask & events),
        "days": [int(days[mask & p.TRT01P.eq(arm)].sum()) for arm in ARMS],
    }


def split_time(p, gap):
    """Each participant can contribute to two intervals. Count each day once."""
    earlier = (p.lag + gap).fillna(p.days).clip(lower=0, upper=p.days).astype(int)
    after = p.days - earlier
    return {
        "after": tally(p, after.gt(0), after),
        "other": tally(p, earlier.gt(0), earlier, p.dead & after.eq(0)),
    }


def landmark(p, day):
    still = p.days.gt(day)
    prior = p.lag.lt(day)
    return {
        key: tally(p, still & mask, p.days - day)
        for key, mask in [("prior", prior), ("other", ~prior)]
    }


def time_checks(p, m):
    active = m.day.between(m.USUBJID.map(p.TR01SDT), m.USUBJID.map(p.stop))
    ever = p.flag
    pre_disclosure = p.DTHDT.le(p.CUTOFFDT) & (p.UBLDDT.isna() | p.DTHDT.lt(p.UBLDDT))
    require((pre_disclosure & ~p.dead).equals(p.DTHDT.gt(p.EOSDT)), "Post-exit death")
    return {
        "consecutive": tally(
            p, p.index.isin(m[m.DVTERM.str.startswith("P07.03")].USUBJID)
        ),
        "within_28_latest": pair(
            p.TRT01P, p.dead & (p.DTHDT - p.latest).dt.days.between(0, 27)
        ),
        "ever": tally(p, ever),
        "never": tally(p, ~ever),
        "all": tally(p, p.days.gt(0)),
        "prior_to_dose": pair(p.TRT01P, p.lag.lt(0)),
        "after_stop": pair(p.TRT01P, p.when.gt(p.stop)),
        "in_window": tally(p, p.index.isin(m[active].USUBJID)),
        "per_protocol": tally(p, ever & p.PPROTFL.eq("Y")),
        "time": {str(gap): split_time(p, gap) for gap in (1, 7, 14, 28, 56)},
        "landmarks": {
            str(day): landmark(p, day) for day in (0, 1, 7, 14, 28, 42, 56, 84)
        },
        "known_deaths": {
            key: {
                "all": pair(p.TRT01P, selection),
                "ever": pair(p.TRT01P, selection & ever),
            }
            for key, selection in [
                ("before_disclosure", pre_disclosure),
                ("through_cutoff", p.DTHDT.le(p.CUTOFFDT)),
                ("all_dates", p.DTHDT.notna()),
            ]
        },
    }


def history(root, p):
    fields = ["MHCAT", "MHSEQ", "MHENRTPT", "MHDECOD"]

    def general(key):
        data = load(
            root, key, fields + (["MHENTPT"] if key == "mh" else []), inputs=EXTRA
        )
        data = data[data.USUBJID.isin(p.index) & data.MHCAT.eq("GENERAL")]
        result = data.set_index(["USUBJID", "MHSEQ"]).sort_index()
        require(result.index.is_unique, "Duplicate history entry")
        return result

    raw, analysis = general("mh"), general("admh")
    require(
        raw.index.equals(analysis.index)
        and raw[["MHENRTPT", "MHDECOD"]]
        .fillna("")
        .eq(analysis[["MHENRTPT", "MHDECOD"]].fillna(""))
        .all()
        .all(),
        "History disagreement",
    )
    active = raw[raw.MHENRTPT.eq("ONGOING")].reset_index()
    ref = pd.to_datetime(active.MHENTPT, format="%m/%d/%Y")
    require(ref.le(active.USUBJID.map(p.TR01SDT)).all(), "Post-baseline history")

    def has(rows):
        return p.index.to_series().isin(rows.USUBJID)

    risk = p[RISK].notna().any(axis=1)
    require(risk.equals(p.RISKGR1.eq("At Risk")), "Screening risk flags")
    ages = pd.cut(p.AGE, [17, 64, 74, 130], labels=AGE)
    require(ages.notna().all() and p.SEX.isin(["M", "F"]).all(), "Demographics")
    groups = {
        "age": {band: ages.eq(band) for band in AGE},
        "sex": {"Men": p.SEX.eq("M"), "Women": p.SEX.eq("F")},
        "screen": {"At least one risk flag": risk, "No trial risk flag": ~risk},
        "risk": {
            "Diabetes": p.RSKF4.notna(),
            "Significant cardiac disease": p.RSKF2.notna(),
            "Chronic lung disease": p.RSKF1.notna(),
            "Severe obesity": p.RSKF3.notna(),
            "Liver disease or HIV": p.RSKF5.notna() | p.RSKF6.notna(),
        },
        "history": {
            "Any ongoing history": has(active),
            "Ongoing history without trial risk flag": has(active) & ~risk,
            **{term: has(active[active.MHDECOD.eq(term)]) for term in CONDITIONS},
        },
    }
    return groups, len(raw)


def outcomes(root, p, m, pdf):
    deaths = p[p.dead]
    g = deaths[deaths.flag]
    ae = load(
        root,
        "ae",
        [
            "AEDECOD",
            "AETERM",
            "AEOUT",
            "AESDTH",
            "AESER",
            "AEREL",
            "AESTDTC",
            "AEENDTC",
        ],
    )
    fatal = ae[ae.USUBJID.isin(deaths.index) & ae.AEOUT.eq("FATAL")].copy()
    require(
        set(fatal.USUBJID) == set(deaths.index)
        and fatal.AESDTH.eq("Y").all()
        and fatal.AESER.eq("Y").all()
        and fatal.AEREL.eq("NOT RELATED").all()
        and iso(fatal.AEENDTC).eq(fatal.USUBJID.map(p.DTHDT)).all(),
        "Fatal outcome mismatch",
    )
    causes = fatal.groupby("USUBJID").AEDECOD.apply(
        lambda terms: " + ".join(sorted(set(terms)))
    )
    analysis = load(root, "adae", ["AEDECOD", "AETERM", "AEOUT"], inputs=EXTRA)
    ad = analysis[analysis.USUBJID.isin(g.index) & analysis.AEOUT.eq("FATAL")]
    raw = fatal[fatal.USUBJID.isin(g.index)]

    def counts(rows):
        return Counter(
            zip(
                rows.USUBJID,
                rows.AEDECOD,
                rows.AETERM.str.split().str.join(" "),
                strict=True,
            )
        )

    require(counts(ad) == counts(raw), "Fatal event source and analysis terms disagree")
    matches, updated, unknown = check_review(pdf, deaths)
    pending = set(
        raw.loc[raw.AETERM.str.contains("PENDING AUTOPSY", na=False), "USUBJID"]
    )
    unresolved = set(g.index).intersection(unknown)
    require(
        pending == set(causes[g.index][causes[g.index].eq("Death")].index)
        and len(updated) == len(unresolved) == 1
        and set(updated) | unresolved == pending
        and len(pending) == 2,
        "Review cause linkage",
    )
    revised = causes.copy()
    revised.loc[updated] = "Toxicity to various agents"
    first = iso(fatal.AESTDTC).groupby(fatal.USUBJID).min().reindex(g.index)
    require(g.when.lt(first).all() and first.le(g.DTHDT).all(), "Onset ordering")
    dd = load(root, "dd", ["DDTESTCD", "DDORRES"], inputs=EXTRA)
    dd = dd[dd.USUBJID.isin(g.index)].pivot(
        index="USUBJID", columns="DDTESTCD", values="DDORRES"
    )
    require(
        dd.DTHCAUS.eq("ADVERSE EVENT").all()
        and dd.AUTOPERF.isin(["N", "Y", "UNK"]).sum() == len(g),
        "Death details",
    )
    flags = m[m.USUBJID.isin(g.index)]
    severe = ae[ae.USUBJID.isin(g.index) & ae.AESER.eq("Y")]
    contacts = load(
        root, "ho", ["HODECOD", "HOOCCUR", "HOSTDTC", "HOENDTC"], inputs=EXTRA
    )
    hosp = contacts[
        contacts.USUBJID.isin(g.index)
        & contacts.HODECOD.eq("HOSPITAL")
        & contacts.HOOCCUR.eq("Y")
    ]

    def overlaps(frame, start, end):
        joined = flags.merge(frame, on="USUBJID")
        left, right = iso(joined[start]), iso(joined[end])
        require(
            left.notna().all() and ~(joined.day.ge(left) & right.isna()).any(),
            "Ambiguous interval",
        )
        return joined[joined.day.between(left, right)].USUBJID.nunique()

    diagnostics = {
        "n": len(g),
        "sites": g.SITEID.nunique(),
        "review_matches": matches,
        "pending_autopsy_in_ae": len(pending),
        "review_update": "One pending cause appears as head injury in FDA Table 37 and was revised to toxicity to various agents after database lock. One remains unknown.",
        "all_fatal_rows": len(fatal),
        "fatal_rows": int(fatal.USUBJID.isin(g.index).sum()),
        "autopsy": dd.AUTOPERF.value_counts().to_dict(),
        "hospital_record": hosp.USUBJID.nunique(),
        "hospital_overlap": overlaps(hosp, "HOSTDTC", "HOENDTC"),
        "serious_overlap": overlaps(severe, "AESTDTC", "AEENDTC"),
        "prior_to_first_serious": int(
            g.when.lt(
                iso(severe.AESTDTC).groupby(severe.USUBJID).min().reindex(g.index)
            ).sum()
        ),
        "prior_to_fatal_onset": int(g.when.lt(first).sum()),
        "prior_to_death_28d": int((g.DTHDT - g.when).dt.days.ge(28).sum()),
    }
    timing = {
        "since_first": p.DTHDT - p.TR01SDT,
        "since_latest": p.DTHDT - p.latest,
        "since_second": p.DTHDT - p.DOSE2DT,
        "since_flag": p.DTHDT - p.when,
        "to_fatal_onset": first - g.when,
        "first_flag": p.when - p.TR01SDT,
    }
    groups = {
        "causes": {
            label: causes.reindex(p.index).eq(label)
            for label in sorted(causes[g.index].unique())
        }
    }
    groups["review_causes"] = {
        label: revised.reindex(p.index).eq(label)
        for label in sorted(revised[g.index].unique())
    }
    for key, vals in timing.items():
        band = pd.cut(vals.dt.days, BINS, labels=BANDS).reindex(p.index)
        require(
            band[g.index].notna().sum()
            == (len(g) if key != "since_second" else g.DOSE2DT.notna().sum()),
            "Timing",
        )
        groups[key] = {label: band.eq(label) for label in BANDS}
    return groups, diagnostics


def analyse(root, pdf):
    p, m = cohort(root)
    groups, count = history(root, p)
    events, checks = outcomes(root, p, m, pdf)
    checks["history_rows"] = count
    profiles = {}
    for dimension, levels in groups.items():
        profiles[dimension] = {
            k: {
                "deaths": int((mask & p.dead & p.flag).sum()),
                "people": int((mask & p.flag).sum()),
                "at_entry": pair(p.TRT01P, mask & p.flag),
                "other_deaths": int((mask & p.dead & ~p.flag).sum()),
                "other_people": int((mask & ~p.flag).sum()),
            }
            for k, mask in levels.items()
        }
    for dimension, levels in events.items():
        profiles[dimension] = {
            k: int((mask & p.dead & p.flag).sum()) for k, mask in levels.items()
        }
    return {
        "order": list(ARMS),
        "follow_up": time_checks(p, m),
        "profiles": profiles,
        "checks": checks,
        "sources": SOURCES,
        "sha256": {
            "review": REVIEW,
            **{
                k: file[2]
                for k, file in {**INPUTS, **EXTRA}.items()
                if k in {"adsl", "dm", "ex", "ae", "addv", *EXTRA}
            },
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("review_pdf", type=Path)
    opt = parser.parse_args()
    print(json.dumps(analyse(opt.root, opt.review_pdf), indent=2, ensure_ascii=False))
