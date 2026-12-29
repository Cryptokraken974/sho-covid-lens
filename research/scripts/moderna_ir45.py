"""Audit P301 FDA request 45. Run python -m scripts.moderna_ir45 PRIVATE_DIRECTORY.

Only aggregate information leaves the restricted input workspace.
"""

import argparse
import hashlib
import itertools
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import pandas as pd

from scripts.mi_narratives import RESPONSE_SHA256, TERMS
from scripts.mi_narratives import SOURCES as REFERENCES
from scripts.moderna_day0 import RELEASE, pair
from scripts.moderna_mi import ARMS, S27, document, iso, load, participants, require
from scripts.moderna_mi import SOURCES as REPORTS
from scripts.moderna_mi_followup import FILES, ID

MI = "Myocardial infarction"
ACUTE = "Acute myocardial infarction"
PAIN = "Chest pain"
DISCOMFORT = "Chest discomfort"
EFFUSION = "Pericardial effusion"
EXTRA = [ACUTE, EFFUSION, "Pericarditis", "Dyspnoea", "Syncope"]
KEYS = [ID, "AESEQ"]
FIELDS = [
    "AESEQ",
    "AEDECOD",
    "AESTDTC",
    "AEOUT",
    "AESER",
    "AEREL",
    "AETOXGR",
    "AESDTH",
    "AESHOSP",
    "AETERM",
]


def subset(a, p):
    z = a[a.AEDECOD.isin(TERMS + EXTRA) & a[ID].isin(p.index)].copy()
    z["start"] = iso(z.AESTDTC)
    z["arm"] = z[ID].map(p.TRT01P)
    z["actual"] = z[ID].map(p.TRT01A)
    z["first"] = (z.start - z[ID].map(p.TR01SDT)).dt.days
    z["second"] = (z.start - z[ID].map(p.DOSE2DT)).dt.days
    z["dose"] = z.second.ge(0).astype(int) + 1
    z["elapsed"] = z.second.where(z.second.ge(0), z["first"])
    z["within"] = z.elapsed.between(0, 27)
    z["asked"] = z.AEDECOD.isin(TERMS)
    z["blind"] = z.start.between(z[ID].map(p.TR01SDT), z[ID].map(p.stop))
    return z


INDEX = Path(__file__).resolve().parents[1] / "data/trial-integrity/files.json"


def read_response(root):
    path = root / "moderna-mi" / "mi_response45.pdf"
    require(
        path.is_file()
        and not path.stat().st_mode & 0o077
        and hashlib.sha256(path.read_bytes()).hexdigest() == RESPONSE_SHA256,
        "Check IR45 response version",
    )
    text = subprocess.check_output(["pdftotext", "-layout", str(path), "-"]).decode()
    pattern = r"^\s*(mRNA-|Placebo)\s+([MF])\s+(\d+)\*?\s+(Chest pain|Chest|Myocardial)\s+([12])\s+(\d+)\s+(\S+)\s+(?:(MILD|MODERATE|SEVERE)\s+)?([YN])\s+.*?\s+(NOT RELATED|RELATED)\s*$"
    result = []
    for line in text.splitlines():
        m = re.match(pattern, line)
        if m:
            arm, sex, age, word, dose, day, outcome, grade, serious, related = (
                m.groups()
            )
            result.append(
                (
                    ARMS[int(arm == "Placebo")],
                    sex,
                    int(age),
                    {"Chest pain": PAIN, "Chest": DISCOMFORT, "Myocardial": MI}[word],
                    int(dose),
                    int(day),
                    outcome,
                    grade,
                    serious,
                    related,
                )
            )
    require(len(result) == 19, "Check IR45 response parsing")
    return result


def released(root, k, fields):
    item = next(
        z
        for z in json.loads(INDEX.read_text())
        if z["id"] == "moderna-p301-" + k + "-ae"
    )
    data = load(
        root,
        k,
        fields,
        inputs={k: (item["id"] + ".xpt", item["reference"], item["sha256"])},
    )
    return data


CHECKS = {
    "clinical.pdf": "01a8c920d541bb11f7ac7f7ce432d0522e4639266b3bcbe2b8f3f17b82404202",
    "define.xml": "eb8343cb5d813bb551644bdfbf11895f77b94fd8a5f9cc5b7ef792853e933280",
}
BINS = {
    "0": (0, 0),
    "1–6": (1, 6),
    "7–13": (7, 13),
    "14–20": (14, 20),
    "21–27": (21, 27),
}
ADDITIONAL = [
    "SEX",
    "AGE",
    "D28FL",
    "TR01SDTM",
    "DOS2DTM",
    "AEMAFL",
    "PPROTFL",
    "SAFFL",
    "TRTEMFL",
    "APERIOD",
    "AESLIFE",
    "ATOXGR",
    "ASEV",
    "ASTDY",
    "MRDSTDY",
    "MDOSREF",
]


def references(root):
    for name, digest in CHECKS.items():
        p = root / "ir45-checks" / name
        require(
            p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == digest,
            "Regulatory or dictionary version",
        )
    xml = ET.parse(root / "ir45-checks" / "define.xml")
    require(xml.find(".//{*}ProtocolName").text == "mRNA-1273-P301", "Trial")

    def method(k):
        return " ".join(
            xml.find(f".//*[@OID='MT.ADAE.{k}']/.//" + "{*}TranslatedText").text.split()
        )

    require(
        "MRDSTDY<=28" in method("D28FL")
        and "DOS2DTM" in method("MRDSTDY")
        and "DOSE2DT" in method("MRDSTDY"),
        "Check sponsor clock",
    )
    require(
        "Grade 4" in method("ASEV") and "ATOXGR" in method("ASEV"),
        "Analysis grade rule",
    )
    labels = [
        i.attrib["CodedValue"]
        for i in xml.findall(".//*[@OID='CL.ADAE.AESEV']/{*}EnumeratedItem")
    ]
    require(labels == ["MILD", "MODERATE", "SEVERE"], "Text severity scale")


def pages(pdf, first, last):
    command = ["pdftotext", "-layout", "-f", str(first), "-l", str(last), str(pdf), "-"]
    return [
        " ".join(s.split())
        for s in subprocess.check_output(command).decode().split("\f")
    ]


def match_signature(r):
    # The outcome column can wrap. The first token identifies its base category.
    return (
        r.arm,
        r.SEX,
        int(r.AGE),
        r.AEDECOD,
        int(r.dose),
        int(r.MRDSTDY),
        r.AEOUT.split()[0],
        None if pd.isna(r.AESEV) else r.AESEV,
        r.AESER,
        r.AEREL,
    )


def audit_reply(root, q):
    reply = read_response(root)
    rows = list(
        map(
            match_signature,
            q.sort_values(
                ["arm", ID, "AESEQ"], ascending=[False, True, True]
            ).itertuples(),
        )
    )
    keys = [r[:6] for r in rows]
    require(
        len(set(keys)) == len(rows) == len(reply) and Counter(reply) == Counter(rows),
        "Non-unique or unmatched sponsor rows",
    )
    require(reply == rows, "Review reply ordering")
    require(q.AETOXGR.eq("4").eq(q.AESEV.isna()).all(), "Grade pattern")
    descents = []
    for arm in ARMS:
        days = [r[5] for r in reply if r[0] == arm]
        descents.append(sum(x > y for x, y in itertools.pairwise(days)))
    return {
        "rows": len(reply),
        "distinct_keys": len(set(keys)),
        "order_matches_participant_sort": rows == reply,
        "onset_order_reversals": descents,
        "grade_blank": pair(q.arm, q.AESEV.isna()),
        "blank_grade_serious": pair(q.arm, q.AESEV.isna() & q.AESER.eq("Y")),
        "grade4": pair(q.arm, q.AETOXGR.eq("4")),
    }


def matched(z, other, fields):
    """Match as multisets. A repeated event must have enough source rows."""

    def counts(a):
        return Counter(a[fields].fillna("").itertuples(index=False, name=None))

    return sum((counts(z) & counts(other)).values())


def groups(x):
    return {"rows": pair(x.arm), "people": pair(x.drop_duplicates(ID).arm)}


def describe(x):
    unique = x.drop_duplicates(ID)
    return {
        **groups(x),
        "medically_attended": pair(x.arm, x.AEMAFL.eq("Y")),
        "serious": pair(x.arm, x.AESER.eq("Y")),
        "hospitalized": pair(x.arm, x.AESHOSP.eq("Y")),
        "life_threatening": pair(x.arm, x.AESLIFE.eq("Y")),
        "related": pair(x.arm, x.AEREL.eq("RELATED")),
        "fatal": pair(x.arm, x.AEOUT.eq("FATAL")),
        "resolved": pair(x.arm, x.AEOUT.eq("RECOVERED/RESOLVED")),
        "unresolved": pair(x.arm, x.AEOUT.eq("NOT RECOVERED/NOT RESOLVED")),
        "grade": {str(g): pair(x.arm, x.AETOXGR.eq(str(g))) for g in range(1, 5)},
        "onset": {
            k: pair(x.arm, x.elapsed.between(*limits)) for k, limits in BINS.items()
        },
        "term": {t: groups(x[x.AEDECOD.eq(t)]) for t in TERMS},
        "sex": {s: pair(unique.arm, unique.SEX.eq(s)) for s in ("M", "F")},
        "age": {
            k: pair(unique.arm, unique.AGE.between(*v))
            for k, v in {
                "18–39": (18, 39),
                "40–54": (40, 54),
                "55–64": (55, 64),
                "65+": (65, 130),
            }.items()
        },
    }


def stage(root):
    p = participants(root)
    raw = load(root, "ae", [*FIELDS, "AESEV"])
    ad = load(root, "adae", [*FIELDS, "AESEV", *ADDITIONAL], inputs=FILES)
    a = subset(ad, p)
    a = a[a.blind]
    b = a[a.asked].copy()
    require(
        raw.loc[raw.AEDECOD.isin(TERMS), ID].isin(p.index).all(), "Missing participants"
    )
    s = subset(raw, p)
    s = s[s.blind & s.asked]
    require(
        s.start.notna().all() and len(s) == len(b) == 95, "Check all requested terms"
    )
    joined = b.merge(s, on=KEYS, validate="1:1")
    require(len(joined) == len(s), "Raw to analysis linkage")
    for field in [*FIELDS[1:], "AESEV"]:
        left, right = [joined[field + "_" + suffix].fillna("") for suffix in ("x", "y")]
        if field == "AETERM":
            left = left.str.replace(r"\s+", " ", regex=True)
            right = right.str.replace(r"\s+", " ", regex=True)
        require(left.eq(right).all(), "Discordant event field")
    require(
        b.SAFFL.eq("Y").all() and b.TRTEMFL.eq("Y").all() and b.APERIOD.eq(1).all(),
        "Part A safety population",
    )
    require(
        b.ASTDY.eq(b["first"] + 1).all()
        and b.MDOSREF.eq("Vaccination " + b.dose.astype(str)).all(),
        "Trial clocks",
    )
    clocks = pd.to_datetime(b.AESTDTC, errors="coerce", format="%Y-%m-%dT%H:%M")
    require(clocks.isna().eq(b.AESTDTC.str.len().eq(10)).all(), "Time precision")
    dose_clock = b.DOS2DTM.where(b.dose.eq(2), b.TR01SDTM)
    delta = (clocks - dose_clock).dt.days.fillna(b.elapsed)
    require(
        delta.eq(b.MRDSTDY - 1).all()
        and b.within.eq(delta.between(0, 27)).all()
        and b.D28FL.eq("Y").fillna(False).eq(b.within).all(),
        "Check 28-day marker",
    )
    require(
        b.AETOXGR.eq("4").eq(b.AESEV.isna()).all()
        and b.ASEV.isin(["Grade 4", "Grade 5"]).eq(b.AETOXGR.eq("4")).all(),
        "Grade check",
    )
    z = b[b.within].copy()
    require(z.actual.eq(z.arm).all(), "Review as-treated reassignment")
    q = z[z.dose.eq(1)]
    d = z[z.dose.eq(2)]
    require(
        len(q) == 19 and len(d) == 29 and not d[ID].isin(q[ID]).any(), "Dose allocation"
    )
    return p, a, b, z, q, d


def report(root, a, z, d):
    pdf = document(root, "mi_blind.pdf")

    def numbers(page, t):
        text = subprocess.check_output(
            ["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(pdf), "-"],
            text=True,
        )
        require(
            "28 Days After Any Injection" in text and "14.3.1.8.1.1" in text,
            "Wrong sponsor table",
        )
        lines = [l.strip() for l in text.splitlines() if l.strip().startswith(t + " ")]
        require(len(lines) == 1, "Check term in Part A safety table")
        ns = re.sub(r"\([^)]*\)", "", lines[0][len(t) :]).split()[:2]
        return [int(n) for n in ns[::-1]]

    counts = {
        t: numbers(page, t)
        for t, page in [(PAIN, 3015), (DISCOMFORT, 3015), (MI, 2994), (ACUTE, 2994)]
    }
    for t, expected in counts.items():
        require(
            expected == groups(a[a.within & a.AEDECOD.eq(t)])["people"],
            "Sponsor totals",
        )
    date = pages(pdf, 1, 1)[0]
    require("05 August 2021" in date, "Check clinical report date")
    desc = pages(pdf, 293, 293)[0]
    later = pages(pdf, 333, 333)[0]
    require(
        "Day 4 post dose 2" in desc
        and "Day 5 after the second dose" in later
        and "grade 4 chest pain" in later,
        "Check Part A descriptions",
    )
    clinical = root / "ir45-checks" / "clinical.pdf"
    review = pages(clinical, 76, 76)[0]
    sae = pages(clinical, 84, 84)[0]
    require(
        "mRNA recipients (n=10) than placebo recipients (n=5) experienced chest pain"
        in review
        and "recipients (n=5) than placebo recipients (n=2)" in review,
        "Check FDA summary",
    )
    require(
        "chest discomfort" not in review.lower()
        and "3 events of chest pain" in review
        and "59-year-old female" in review
        and "pericardial effusion" in review,
        "Check FDA scope",
    )
    require(
        "chest pain 5 days after Dose 2" in sae
        and "EKG were not obtained" in sae
        and "was possibly related" in sae,
        "Check FDA SAE discussion",
    )
    first_week = z[z.AEDECOD.eq(PAIN) & z.elapsed.le(6)]
    pain = first_week[first_week.AEREL.eq("RELATED")]
    require(
        pair(first_week.arm) == [3, 1]
        and len(pain) == 1
        and pain.dose.eq(2).all()
        and pain.elapsed.eq(3).all()
        and pain.AGE.eq(59).all()
        and pain.SEX.eq("F").all()
        and pain.AETOXGR.eq("4").all()
        and pain.AESER.eq("N").all(),
        "Unique matching chest pain report",
    )
    same = a[
        a[ID].isin(pain[ID])
        & a.AEDECOD.isin([EFFUSION, "Pericarditis"])
        & a.AESER.eq("Y")
    ]
    require(
        len(same) == 2
        and same.AEREL.eq("RELATED").all()
        and same.elapsed.eq(67).all()
        and same.AEDECOD.nunique() == 2,
        "Verify later events",
    )
    all_mi = a[a.AEDECOD.isin([MI, ACUTE]) & a.within]
    require(
        groups(all_mi)["people"] == [5, 2] and all_mi.elapsed.ge(7).all(),
        "Broad MI totals",
    )
    return {
        "sponsor_people": counts,
        "fda_chest_pain": counts[PAIN],
        "fda_mi_broader": groups(all_mi)["people"],
        "week_one_chest_pain_events": pair(first_week.arm),
        "dose2_week_one_related_chest_pain": len(pain),
        "fda_lists_discomfort_count_on_p76": False,
        "distinct_people_beyond_reply": {
            t: groups(d[d.AEDECOD.eq(t)])["people"] for t in TERMS
        },
    }


def filters(b, z, q):
    qkeys = set(q[KEYS].itertuples(index=False, name=None))

    def compare(mask):
        s = b[mask]
        ids = set(s[KEYS].itertuples(index=False, name=None))
        return {
            "dose1": int(s.dose.eq(1).sum()),
            "dose2": int(s.dose.eq(2).sum()),
            "matches_reply": ids == qkeys,
        }

    return {
        "any": compare(b.within),
        "study": compare(b.ASTDY.between(1, 28)),
        "initial": compare(b.within & b.dose.eq(1)),
        "before": compare(b.dose.eq(1)),
        "late": compare(b.within & b.start.le(q.start.max())),
        "protocol": compare(b.within & b.PPROTFL.eq("Y")),
        "week": compare(b.elapsed.between(0, 6)),
        "day28": compare(b.elapsed.between(0, 28)),
        "no_zero": compare(b.elapsed.between(1, 28)),
        "serious": compare(b.within & b.AESER.eq("Y")),
        "attended": compare(b.within & b.AEMAFL.eq("Y")),
        "first_person": compare(
            b.index.isin(z.sort_values("start").drop_duplicates(ID).index)
        ),
    }


def audit(root):
    references(root)
    _, a, b, z, q, d = stage(root)
    confirmed = report(root, a, z, d)
    reply = audit_reply(root, q)
    s27 = released(root, "s27", FIELDS)
    raw = load(root, "ae", FIELDS)
    cols = [ID, *FIELDS[1:]]
    target = raw.merge(z[KEYS], on=KEYS, validate="1:1")
    require(matched(target, s27, cols) == len(z), "Check S27 corroboration")
    earliest = {}
    for name in ("s80", "s5"):
        earlier = released(root, name, FIELDS)
        coarse = [ID, "AEDECOD", "AESTDTC"]
        earliest[name] = [matched(v, earlier, coarse) for v in (q, d)]
    r = d[d.AEREL.eq("RELATED")]
    flag = z[z.AETOXGR.eq("4")]
    require(
        len(flag) == 5 and flag.ASEV.eq("Grade 4").all() and flag.AESEV.isna().all(),
        "Analysis grade check",
    )
    require(not d.AESER.eq("Y").ne(d.AEDECOD.eq(MI)).any(), "Serious set")
    return {
        "trial": "Moderna P301 · Part A",
        "order": ARMS,
        "reply": reply,
        "dose1": describe(q),
        "dose2": describe(d),
        "any": describe(z),
        "related_after_dose2": {
            **groups(r),
            "terms": {t: len(r[r.AEDECOD.eq(t)]) for t in TERMS},
            "days": sorted(r.elapsed.astype(int).tolist()),
            "resolved": int(r.AEOUT.eq("RECOVERED/RESOLVED").sum()),
        },
        "filters": filters(b, z, q),
        "clinical_review": confirmed,
        "checks": {
            "requested_blinded": len(b),
            "blinded_raw_grade4": int(b.AETOXGR.eq("4").sum()),
            "s27": len(target),
            "earlier_match_on_person_term_onset": earliest,
            "sponsor_clock_day_differs": int(z.MRDSTDY.ne(z.elapsed + 1).sum()),
            "day_zero": pair(d.arm, d.elapsed.eq(0)),
            "day_zero_clock_known": int(
                (d.elapsed.eq(0) & d.AESTDTC.str.len().gt(10)).sum()
            ),
            "first_study_day_by_dose": [int(x.ASTDY.min()) for x in (q, d)],
            "last_study_day_by_dose": [int(x.ASTDY.max()) for x in (q, d)],
        },
        "sources": SOURCES,
        "methods": METHODS,
        "findings": FINDINGS,
        "sha256": {**CHECKS, "response": RESPONSE_SHA256},
    }


SOURCES = [
    *[
        r
        for r in REFERENCES
        if "request" in r["title"].lower() or "response" in r["title"].lower()
    ],
    {
        "title": "P301 clinical study report · 5 August 2021 · pages 293, 333, 2994 and 3015",
        "url": REPORTS[1]["url"],
    },
    {
        "title": "FDA clinical review · 28 January 2022 · pages 76 and 84",
        "url": "https://www.fda.gov/media/156342/download",
    },
    {
        "title": "Moderna P301 S3 · analysis variable definitions",
        "url": RELEASE + "2204343196732",
    },
    *[
        {"title": f"P301 S3 · {k.upper()}", "url": RELEASE + FILES[k][1]}
        for k in ("ae", "adae", "adsl", "ex")
    ],
    {"title": "P301 S27 · adverse events", "url": RELEASE + S27[1]},
    *[
        {
            "title": f"P301 earlier release {k} · adverse events",
            "url": "https://fdahhs.ent.box.com/s/jpvuin4b3ijdw412qedj5nvo45r26l15/file/"
            + ref,
        }
        for k, ref in [("S5", "2570264176426"), ("S80", "2570269094332")]
    ],
]
METHODS = [
    "Count event records in Part A, then deduplicate people separately. Compare the three requested preferred terms exactly. Keep acute myocardial infarction separate except to check the broader FDA number.",
    "Read all 19 response rows and match arm, sex, age, term, dose and one-based onset day. Check seriousness, relatedness, severity label including blanks and the first outcome token. Risk-factor prose is outside the match.",
    "Test candidate rules for the exact same event set. The earliest single onset cutoff retaining all reply events must include every event through the latest onset in the reply. A later cutoff can only add events.",
    "Verify the sponsor’s latest-dose day by completed 24-hour periods with recorded times, otherwise calendar dates. Independently count calendar days 0–27. The two windows retain the same rows here.",
    "Check the raw S3 and S27 records as multisets without event sequence, preserving repeats. Earlier EUA matches use only participant, term and onset. These are overlapping releases of the same trial.",
]
FINDINGS = [
    "All 19 reply rows are reproduced by restricting to the initial 28 study days. Filtering explicitly to dose one within the requested window gives the same set. The original code and intent are unknown.",
    "All three blank grade cells coincide with Grade 4. The text severity scale has no Grade 4 label. A separate numeric field supplies the grade. The order follows participant code inside arm instead of ascending onset day.",
    "The earlier sponsor report matches the full per-term person counts. The later FDA review describes a dose-two chest pain event that can be linked to one unique pattern in these records. This does not establish a formal correction or review of every absent row.",
]
if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    print(json.dumps(audit(cli.parse_args().root), ensure_ascii=False, indent=2))
