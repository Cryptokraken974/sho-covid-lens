"""Audit post-placebo C4591001 myocardial infarction reports in S1.

Use from research with the inputs for pfizer_mi and pfizer_mi_cases.
python -m scripts.pfizer_mi_followup RESTRICTED > data/trial-integrity/pfizer_mi_followup.json

Only separate margins leave the restricted workspace. Optional --private takes
a new file in an owner-only directory outside any checkout. Keep it private.
"""

import argparse
import json
import os
import re
from collections import Counter
from pathlib import Path

import pandas as pd

from scripts.pfizer_assessments import read_diaries
from scripts.pfizer_day0 import BOX, KEY, ROOT, dates, read, require, unique_index
from scripts.pfizer_mi import LINK, MI, events, population
from scripts.pfizer_mi_cases import MH
from scripts.pfizer_serious_narratives import MONTHS, SUPPORT_SHA256, pages_for

FIELDS = {
    "s1": "SUBJID SEX AGE TRT01AN TRT01P VAX101DT VAX102DT VAX101TM VAX102TM VAX101 VAX102 BDCSRDT DTHDT AGEGR1N PHASEN SAF1FL RAND1FL UNBLNDDT VAX201DT VAX202DT VAX201 VAX202 VAX201TM VAX202TM STCSRDT AAI1EFFL",
    "ae": "AESEQ AEDECOD AEOUT AESTDTC AEENDTC AESER AECAT AETERM AESDTH AELLT AEPTCD AESHOSP AESLIFE AETOXGR AEREL",
    "adae": "AESEQ AEBODSYS AEDECOD AEOUT AESTDTC AEENDTC AESER AETPDOS VAXNO TRT01AN AERELTXT AEREL ATOXGRN AESHOSP AESLIFE AESTDY AEENDY ASTDT AENDT ADURN VPHASE AGEGR1N SAF1FL AREL",
    "suppae": "IDVAR IDVARVAL QNAM QVAL",
    "mh": "MHDECOD MHENRTPT",
    "ex": "EXTRT EXSTDTC EXDOSE EXDOSU",
    "adc19ef": "PARAMCD AVALC ADT FILOCRFL ILD1FL",
}
# Overlapping margins only. These are history codes, never diagnoses inferred
# from physical measurements or events recorded later.
RISKS = {
    "hypertension": {"Hypertension"},
    "diabetes": {
        "Type 1 diabetes mellitus",
        "Type 2 diabetes mellitus",
        "Diabetes mellitus",
    },
    "dyslipidaemia": {"Hypercholesterolaemia", "Hyperlipidaemia", "Dyslipidaemia"},
    "obesity": {"Obesity"},
    "coronary_history": {"Coronary artery disease", "Coronary artery bypass", *MI},
}


def crossed(s, a):
    e = events(population(s), a)
    q = e[e.term.isin(MI) & ~e.vac & e.when.ge(e.UNBLNDDT)].copy()
    require(
        len(q) == q[KEY].nunique() == 2
        and q.VAX201DT.ge(q.UNBLNDDT).all()
        and q.when.between(q.VAX201DT, q.STCSRDT).all()
        and q.VAX201.str.startswith("BNT162b2").all()
        and q.AEPTCD.eq(q.term.map(MI)).all(),
        "Check crossover cohort",
    )
    q["active"] = 1 + q.when.ge(q.VAX202DT).astype(int)
    q["ref"] = q.VAX201DT.where(q.active.eq(1), q.VAX202DT)
    q["offset"] = q.when - q.ref
    return q


def verify_events(q, ad, supp):
    z = q.merge(ad, on=LINK, how="left", validate="1:1", suffixes=("", "_ad"))
    require(
        all(z[k].eq(z[k + "_ad"]).all() for k in q if k + "_ad" in z),
        "Event analysis disagreement",
    )
    alt = supp[supp.IDVAR.eq("AESEQ") & supp.QNAM.eq("AERELTXT")].copy()
    alt["AESEQ"] = pd.to_numeric(alt.IDVARVAL)
    z = z.merge(alt[[*LINK, "QVAL"]], on=LINK, how="left", validate="1:1")
    require(
        z.AEREL.eq(z.AREL).all()
        and z.AERELTXT.eq(z.QVAL).all()
        and pd.to_numeric(z.AETOXGR).eq(z.ATOXGRN).all()
        and z.AESDTH.eq("Y").eq(z.fatal).all(),
        "Check assessment",
    )
    require(
        z.VAXNO.eq(z.active + 2).all()
        and z.ASTDT.eq(z.when).all()
        and dates(z.AEENDTC).eq(z.AENDT).all()
        and z.AESTDY.eq(z.when - z.VAX101DT + 1).all()
        and z.AEENDY.eq(z.AENDT - z.VAX101DT + 1).all()
        and z.ADURN.eq(z.AENDT - z.when + 1).all()
        and z.AESTDTC.str.len().eq(10).all()
        and z.AETPDOS.isna().all(),
        "Check study day, duration or clock precision",
    )
    return z.sort_values("active")


def stamp(sas):
    t = pd.Timestamp("1960-01-01") + pd.Timedelta(days=int(sas))
    return f"{t.day:02}{MONTHS[t.month - 1]}{t.year}"


def verify_doses(r, ex, text):
    seq = ex[ex[KEY].eq(r[KEY])].sort_values("EXSTDTC")
    require(len(seq) == 3 + int(pd.notna(r.VAX202DT)), "Unexpected exposure sequence")
    for n, inj in enumerate(seq.itertuples(), 1):
        col = ["VAX101", "VAX102", "VAX201", "VAX202"][n - 1]
        product = "Placebo" if n <= 2 else "BNT162b2"
        t = pd.Timestamp(inj.EXSTDTC)
        calendar = (t.normalize() - pd.Timestamp("1960-01-01")).days
        seconds = t.hour * 3600 + t.minute * 60 + t.second
        profile = f"{n} {product.lower()} {stamp(calendar)} ({int(calendar - r.VAX101DT + 1)}) {t:%H:%M}"
        require(
            inj.EXTRT == product
            and r[col].startswith(product)
            and inj.EXDOSE == (0 if n <= 2 else 30)
            and inj.EXDOSU == "mcg"
            and calendar == r[col + "DT"]
            and seconds == r[col + "TM"]
            and profile in text,
            "Injection disagreement",
        )


def match_card(text, r):
    # pdftotext interleaves columns on a wrapped row. Require the exact
    # multiset of words across its preferred and verbatim term columns.
    def tokens(value):
        return Counter(re.findall(r"\b[a-z-]+\b", value.lower()))

    for line in re.findall(
        r"\d+ card (.*?)(?= \d+ [a-z]{3,5} | adverse events |$)", text
    ):
        span = line.split(" tc/", 1)[0]
        if (
            stamp(r.when) in span
            and stamp(r.AENDT) in span
            and span.count(stamp(r.when)) == 1 + int(r.when == r.AENDT)
            and f"{int(r.ADURN)} {int(r.ATOXGRN)}" in span
            and tokens(span) == tokens(r.AEDECOD + " " + r.AETERM)
        ):
            return True
    return False


def verify_profile(r, pages, ex, history):
    text = " ".join(pages)
    verify_doses(r, ex, text)
    require(
        sum(match_card(page, r) for page in pages) == 1,
        "Missing or ambiguous narrative",
    )
    require(
        re.search(
            rf"\b{int(r.AGE)} .{{1,60}} {r.SEX.lower()} vital signs - baseline", text
        )
        and all(name.lower() in text for name in history.MHDECOD),
        "History or age disagreement",
    )
    marker = f"{int(r.VAXNO)} {int(r.offset + 1)} y"
    # Check the alternative cause after removing dose/day and end date
    # interleaved by the adjacent columns in the original profile.
    flat = text.replace(marker, "").replace(f"({stamp(r.AENDT)})", "")
    rationale = f"{r.AEREL.lower()}/other: {r.AERELTXT.lower()}"
    require(
        marker in text and rationale in " ".join(flat.split()),
        "Profile assessment disagreement",
    )


def positive_history(s, cc):
    adult = s[
        s.VAX201.str.startswith("BNT162b2")
        & s.AGEGR1N.isin([2, 5])
        & s.SAF1FL.eq("Y")
        & s.TRT01AN.eq(9)
        & s.VAX201DT.le(s.STCSRDT)
    ]
    pos = cc[
        cc.PARAMCD.eq("C19ONST")
        & cc.AVALC.eq("POS")
        & cc.FILOCRFL.eq("Y")
        & cc.ILD1FL.eq("Y")
    ]
    z = pos.join(adult, on=KEY, how="inner", validate="1:1")
    blind = z.ADT.between(z.VAX101DT, z.BDCSRDT)
    predose = z.ADT.between(z.VAX101DT, z.VAX201DT - 1)
    eligible = predose & z.AAI1EFFL.eq("Y")
    return (
        adult.index,
        z[blind].set_index(KEY).ADT,
        {
            "sponsor_table_21_n": len(adult),
            "positive_by_blinded_end": int(blind.sum()),
            "positive_before_crossover": int(predose.sum()),
            "positive_before_crossover_all_available": int(eligible.sum()),
            "fda_prior_covid_n": 852,
        },
    )


def private_case(r, hist, ad, prior):
    current = hist.loc[hist.MHENRTPT.eq("ONGOING"), "MHDECOD"].tolist()
    previous = hist.loc[hist.MHENRTPT.eq("BEFORE"), "MHDECOD"].tolist()
    require(len(hist) == len(current) + len(previous) > 0, "Check history timing")
    reason = re.sub(r" in \d{4}\.?$", "", r.AERELTXT.strip())
    if reason.lower() in {"unknown", ""}:
        reason = None
    notes = [
        f"Grade {int(r.ATOXGRN)}. Recorded duration {int(r.ADURN)} calendar day(s), inclusive. Onset time unavailable."
    ]
    if reason is None:
        notes.append("The alternate cause field says unknown.")
    if r[KEY] in prior:
        notes.append(
            f"Protocol-confirmed COVID onset {int(r.VAX201DT - prior[r[KEY]])} days before first active dose. FDA p. 76 agrees with the investigator. Its timing counts the injection as day 1."
        )
    else:
        notes.append(
            "No qualifying blinded COVID onset found. No individual FDA assessment identified."
        )
    other = ad[
        ad[KEY].eq(r[KEY]) & ad.AESEQ.ne(r.AESEQ) & ad.ASTDT.between(r.ref, r.STCSRDT)
    ].sort_values("ASTDT")
    if len(other):
        timeline = [
            f"day {int(o.ASTDT - r.ref)} {o.AEDECOD}" for o in other.itertuples()
        ]
        notes.append(
            "Other event onsets from this dose include "
            + ", ".join(timeline)
            + ". Sequence alone cannot establish cause."
        )
    return {
        "cohort": "crossover",
        "product": "Pfizer",
        "dose": int(r.active),
        "injection": int(r.VAXNO),
        "day": int(r.offset),
        "from_first": int(r.when - r.VAX201DT),
        "age": int(r.AGE),
        "sex": r.SEX,
        "term": r.AELLT,
        "preferred_term": r.AEDECOD,
        "serious": bool(r.serious),
        "fatal": bool(r.fatal),
        "hospitalized": r.AESHOSP == "Y",
        "grade": int(r.ATOXGRN),
        "related": r.AEREL,
        "reason": reason,
        "conditions": current,
        "past_history": previous,
        "outcome": r.AEOUT,
        "prior_confirmed_covid": r[KEY] in prior,
        "notes": " ".join(notes),
    }


def margins(rows):
    def split(keys, choose):
        counts = Counter(choose(row) for row in rows)
        require(set(counts) <= set(keys), "Unexpected grouping")
        return {key: counts[key] for key in keys}

    def timing(row):
        return next(
            key
            for last, key in [
                (6, "0–6"),
                (13, "7–13"),
                (27, "14–27"),
                (float("inf"), "28+"),
            ]
            if row["day"] <= last
        )

    return {
        "n": len(rows),
        "dose": split(["1", "2"], lambda x: str(x["dose"])),
        "age": split(["16–55", ">55"], lambda x: ">55" if x["age"] > 55 else "16–55"),
        "sex": split(["M", "F"], lambda x: x["sex"]),
        "timing": split(["0–6", "7–13", "14–27", "28+"], timing),
        "risks": {
            key: sum(
                bool(terms.intersection(x["conditions"] + x["past_history"]))
                for x in rows
            )
            for key, terms in RISKS.items()
        },
        **{
            key: sum(x[key] for x in rows)
            for key in ("serious", "hospitalized", "fatal", "prior_confirmed_covid")
        },
        "related": sum(x["related"] == "RELATED" for x in rows),
        "unrelated": sum(x["related"] == "NOT RELATED" for x in rows),
        "stated_alternative": sum(x["reason"] is not None for x in rows),
        "unknown_alternative": sum(x["reason"] is None for x in rows),
        "verified_profiles": len(rows),
    }


def save_private(path, rows):
    parent = path.parent.resolve(strict=True)
    require(
        not parent.is_relative_to(Path(__file__).resolve().parents[2])
        and not any((d / ".git").exists() for d in [parent, *parent.parents])
        and parent.stat().st_uid == os.getuid()
        and not parent.stat().st_mode & 0o077,
        "Use an owner-only location outside a checkout",
    )
    payload = json.dumps(rows, ensure_ascii=False, indent=2)
    require(
        not re.search(r"\d{4,}|\d+[a-z]{3}\d+|\d+/\d+", payload, re.IGNORECASE),
        "Check private output for identifying details",
    )
    fd = os.open(parent / path.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write(payload + "\n")


def audit(root, private=None):
    folder = root / "pfizer-verification"
    dirs = [root, root / "pfizer-day0", root / "trial-integrity-20261229", folder]
    meta = {
        item["id"].removeprefix("pfizer-"): item
        for item in json.loads((ROOT / "files.json").read_text())
    }
    meta["mh"] = {**MH, "reference": "2199083965902"}

    def fetch(k):
        if k in {"s1", "ae", "adc19ef"}:
            return read(dirs, k, FIELDS[k])
        return read_diaries(dirs, k, FIELDS[k], meta[k])

    s = unique_index(fetch("s1"))
    q = crossed(s, fetch("ae"))

    def selected(k):
        frame = fetch(k)
        return frame[frame[KEY].isin(q[KEY])].copy()

    full = fetch("adae")
    sae = full[
        full.SAF1FL.eq("Y")
        & full.AGEGR1N.isin([2, 5])
        & full.TRT01AN.eq(9)
        & full.AESER.eq("Y")
        & full.VAXNO.isin([3, 4])
    ].copy()
    ad = full[full[KEY].isin(q[KEY])].copy()
    del full
    q = verify_events(q, ad, selected("suppae"))
    mh = selected("mh")
    ex = selected("ex")
    pages = pages_for(folder / "support.pdf", set(q.SUBJID))
    adult, prior, checks = positive_history(s, fetch("adc19ef"))
    checks.update(
        {
            "sponsor_table_21_any_sae": sae[KEY].nunique(),
            "sponsor_table_21_cardiac": sae.loc[
                sae.AEBODSYS.eq("CARDIAC DISORDERS"), KEY
            ].nunique(),
        }
    )
    cardiac_mi = sae[sae.AEDECOD.isin(MI)]
    require(
        sae[KEY].isin(adult).all()
        and checks["sponsor_table_21_any_sae"] == 65
        and checks["sponsor_table_21_cardiac"] == 8
        and len(cardiac_mi)
        == len(q)
        == len(cardiac_mi.merge(q[LINK], on=LINK, validate="1:1"))
        and q[KEY].isin(adult).all()
        and q.serious.all()
        and q.AEDECOD.value_counts().to_dict() == {name: 1 for name in MI}
        and checks["sponsor_table_21_n"] == 19525,
        "Review Pfizer table 21",
    )
    rows = []
    for _, r in q.iterrows():
        h = mh[mh[KEY].eq(r[KEY])]
        verify_profile(r, pages[r.SUBJID], ex, h)
        rows.append(private_case(r, h, ad, prior))
    public = margins(rows)
    require(
        public["prior_confirmed_covid"] == 1
        and public["unrelated"] == len(rows)
        and checks["positive_before_crossover_all_available"]
        == checks["fda_prior_covid_n"],
        "Review FDA subgroup match",
    )
    if private is not None:
        save_private(private, rows)
    return {
        "trial": "C4591001",
        "groups": {"crossover": public},
        "verification": {**checks, "sponsor_table_21_match": True, "onset_clocks": 0},
        "methods": METHODS,
        "findings": FINDINGS,
        "sources": [
            {
                "title": "Pfizer C4591001 S1 " + ("ADSL" if k == "s1" else k.upper()),
                "url": BOX + meta[k]["reference"],
            }
            for k in FIELDS
        ]
        + SOURCES,
        "sha256": {**{k: meta[k]["sha256"] for k in FIELDS}, "support": SUPPORT_SHA256},
    }


METHODS = [
    "Select post-unblinding infarctions from the S1 phase 2/3 original placebo group through individual study end. Require both a crossover date and a matching administered product. Link raw AE to ADAE and SUPPAE by participant and event sequence.",
    "Compare each injection with EX and the Pfizer profile, including date and time. Trial injections 3 and 4 are active doses 1 and 2. Subtract the most recent active dose date from the AE onset date. Profiles use day 1 for the injection date. Neither onset has a clock time.",
    "Verify the adverse event row in each supporting profile using both term columns, start and stop dates, duration and grade. Check relative day, investigator attribution and alternate cause text against the structured records. These documents share a sponsor source.",
    "Age is at enrollment. Risk flags are overlapping preferred terms in prior or ongoing medical history. Coronary history includes bypass surgery. Later diagnoses and measurements do not supply baseline codes. Each margin stands alone.",
    "Compare Pfizer table 21 for ages 16+ using SAF1FL, AGEGR1N 2 or 5, TRT01AN 9 and receipt of BNT162b2. Count unique participants with serious events in ADAE at VAXNO 3 or 4 and require the infarction records to match the independent AE search.",
    "For prior illness use first positive C19ONST with FILOCRFL and ILD1FL from trial injection 1 through BDCSRDT. Also test onset strictly before crossover and the AAI1EFFL all-available subset.",
]
FINDINGS = [
    "Both reports involved hospitalization and neither was fatal. Investigators assessed both as unrelated. One alternate-cause entry cites medical history and the other says unknown. An investigator assessment cannot rule out a contribution.",
    "Pfizer table 21 agrees on both serious infarction terms, 65 people with serious events overall and 8 with serious cardiac disorders. FDA specifically concurs with an investigator assessment in its prior-COVID subgroup. The FDA timing there matches the profile’s inclusive day number. No equivalent individual FDA assessment for the other report was identified.",
    "The FDA review lists 852 people with prior COVID. Counting before crossover yields 853, or 852 with the all-available efficacy flag. Stopping at the blinded end date yields 846. This numerical match does not establish FDA’s exact selection algorithm. An absent positive endpoint cannot exclude earlier infection.",
    "These two open-label reports cannot establish an excess without comparable observation. They remain outside the blinded placebo event count.",
]
SOURCES = [
    {
        "title": "Pfizer clinical safety summary · table 21, p. 253",
        "url": "https://phmpt.org/wp-content/uploads/2021/12/STN-125742_0_0-Section-2.7.4-summary-clin-safety.pdf#page=253",
    },
    {
        "title": "FDA clinical review · open-label follow-up, pp. 75–76",
        "url": "https://www.fda.gov/media/152256/download#page=76",
    },
    {
        "title": "Pfizer C4591001 S1 · six-month supporting narratives",
        "url": "https://icandecide.org/wp-content/uploads/2023/09/125742_S1_M5_5351_c4591001-interim-mth6-narrative-sensitive.pdf",
    },
]

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("--private", type=Path)
    opts = cli.parse_args()
    try:
        result = audit(opts.root, opts.private)
    except Exception:  # noqa: BLE001 - prevent parser messages from releasing records
        raise SystemExit(
            "Check file permissions, inputs, eligibility and profile agreement."
        ) from None
    print(json.dumps(result, ensure_ascii=False, indent=2))
