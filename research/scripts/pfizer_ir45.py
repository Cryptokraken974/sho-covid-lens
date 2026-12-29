"""Apply the three exact terms in Moderna IR45 to the Pfizer S1 trial.

Run from research with Poppler and the restricted datasets used by
pfizer_safety_tables plus pfizer-verification/listing.pdf and pfizer-ir45/
(public correspondence and safety PDFs, original basenames, private mode).
python -m scripts.pfizer_ir45 RESTRICTED > data/trial-integrity/pfizer_ir45.json

The information request identifies the comparison rule. It was sent to
Moderna. Only aggregate verification results are emitted.
"""

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

from scripts.pfizer_assessments import read_diaries
from scripts.pfizer_day0 import BOX, KEY, ROOT, dates, pair, read, require, unique_index
from scripts.pfizer_mi import ACUTE, GENERIC, LINK, MI, population
from scripts.pfizer_mi_followup import stamp
from scripts.pfizer_safety_tables import ADAE_FIELDS, ADSL_FIELDS, classify, populations
from scripts.pfizer_serious_narratives import LISTINGS, TOKEN, bbox, clean, extract

TERMS = {"Chest pain": 10008479, "Chest discomfort": 10008469, GENERIC: MI[GENERIC]}
CODES = {**TERMS, ACUTE: MI[ACUTE]}
SUMMARY = "STN-125742_0_0-Section-2.7.4-summary-clin-safety.pdf"
SUMMARY_SHA = "6277dfae0bf073de652310926850db130e133ae59c7b08a3558ff3eefa808ac5"
CHECK_PAGES = {"month1": [89, 89, 82, 82], "blind": [128, 128, 121, 120]}


def intervals(z):
    z = z.copy()
    z["dose"] = 1 + z.when.ge(z.VAX102DT).astype(int)
    z["ref"] = z.VAX101DT.where(z.dose.eq(1), z.VAX102DT)
    z["day"] = z.when - z.ref
    z["first_day"] = z.when - z.VAX101DT
    z["in_blind"] = z.when.between(z.VAX101DT, z.BDCSRDT)
    z["eligible"] = z.in_blind & z.day.between(0, 27)
    return z


def select(s, ae, ad, flags):
    wanted = ae.AEDECOD.isin(CODES)
    require(
        ae.AEPTCD.isin(CODES.values()).eq(wanted).all()
        and ae.loc[wanted, "AEDECOD"].map(CODES).eq(ae.loc[wanted, "AEPTCD"]).all(),
        "Check term coding",
    )
    z = ae[wanted].join(population(s), on=KEY, how="inner", validate="m:1")
    z["when"] = dates(z.AESTDTC)
    require(
        z.when.notna().all() and z.AECAT.eq("ADVERSE EVENT").all(),
        "Review partial dates",
    )
    cols = [
        "AEDECOD",
        "AETERM",
        "AESER",
        "AEOUT",
        "AESTDTC",
        "AEREL",
        "VAXNO",
        "ASTDT",
        "AETPDOS",
    ]
    z = z.merge(
        ad[[*LINK, *cols]], on=LINK, how="left", validate="1:1", suffixes=("", "_ad")
    )
    require(
        all(z[k].eq(z[k + "_ad"]).all() for k in cols if k + "_ad" in z)
        and z.when.eq(z.ASTDT).all(),
        "Analysis event mismatch",
    )
    z = intervals(
        z.merge(flags[[*LINK, "month1", "blind"]], on=LINK, how="left", validate="1:1")
    )
    cases = z[z.eligible & z.AEDECOD.isin(TERMS)]
    require(
        cases.dose.eq(cases.VAXNO).all()
        and cases.month1.all()
        and cases.blind.all()
        and cases.vac.eq(cases.TRT01AN.eq(8)).all(),
        "Check dose or safety populations",
    )
    zero = cases[cases.day.eq(0)]
    onset = pd.to_datetime(zero.AESTDTC, format="%Y-%m-%dT%H:%M", errors="coerce")
    inj = zero.VAX101TM.where(zero.dose.eq(1), zero.VAX102TM)
    gap = onset.dt.hour * 60 + onset.dt.minute - inj / 60
    require(gap.gt(0).all() and gap.eq(zero.AETPDOS).all(), "Review same-day ordering")
    return z, cases


def dose_counts(z):
    return {"dose1": pair(z, z.dose.eq(1)), "dose2": pair(z, z.dose.eq(2))}


def by_term(cases):
    return [
        {"term": name, **dose_counts(cases[cases.AEDECOD.eq(name)])} for name in TERMS
    ]


def printed_counts(page, term):
    matched = []
    for row in page.splitlines():
        line = " ".join(row.split())
        if line.startswith(term + " "):
            # Remove rounded percentages and confidence intervals.
            value = re.sub(r"\([^)]*\)|\b\d+\.\d+\b", "", line[len(term) :])
            matched.append([int(k) for k in value.split()])
    require(len(matched) == 1 and len(matched[0]) == 2, "Review printed safety row")
    return matched[0]


def tables(folder, p, ad, flags):
    pages = extract(folder / SUMMARY, SUMMARY_SHA)
    joined = ad[ad.AEDECOD.isin(CODES)].merge(
        flags[[*LINK, "month1", "blind"]], on=LINK, validate="1:1"
    )
    joined["vac"] = joined.TRT01AN.eq(8)
    out = {}
    for window, indices in CHECK_PAGES.items():
        subset = joined[joined[window]]
        values = {}
        for name, n in zip(CODES, indices, strict=True):
            z = subset[subset.AEDECOD.eq(name)]
            counts = pair(z.drop_duplicates(KEY))
            require(
                counts == printed_counts(pages[n - 1], name), "Sponsor table mismatch"
            )
            values[name] = counts
        exact = subset[subset.AEDECOD.isin(TERMS)]
        out[window] = {
            "n": pair(p, p[window]),
            "people_by_term": values,
            "events_three_terms": pair(exact),
            "people_three_terms": pair(exact.drop_duplicates(KEY)),
            "printed_cells_matched": 2 * len(values),
        }
    return out


def printed_rows(words, keys):
    """Extend the S1 listing layout check with dose and relative day columns."""
    starts = [y - 11.52 for y, x, t in words if t == "C4591001" and 90 < x < 135]
    events = [
        (y, t[0])
        for y, x, t in words
        if 680 < x < 705 and re.fullmatch(r"[YN]/[YN]", t)
    ]
    labels = defaultdict(list)
    for y, x, t in words:
        token = TOKEN.search(t) if 90 < x < 135 else None
        if token:
            candidates = [s for s in starts if 0 < y - s < 325]
            if candidates:
                labels[max(candidates)].append(token[0])
    for i, (y, serious) in enumerate(events):
        before = [u for u in starts if u <= y + 1]
        if not before or len(labels[max(before)]) != 1:
            continue
        start = max(before)
        key = labels[start][0]
        if key not in keys or y - start > 590:
            continue
        stop = events[i + 1][0] if i + 1 < len(events) else y + 80
        band = [(x, t) for yy, x, t in words if abs(y - yy) < 1]
        onset = [
            t.lower()
            for x, t in band
            if 365 <= x < 390 and re.fullmatch(r"\d{2}[A-Z]{3}20\d\d", t)
        ]
        dose = [int(t) for x, t in band if 345 <= x < 365 and re.fullmatch("[1234]", t)]
        day = [
            int(t.split("/")[0])
            for x, t in band
            if 420 <= x < 460 and re.fullmatch(r"\d+/.*", t)
        ]
        if len(onset) != 1 or len(dose) != 1 or len(day) != 1:
            continue
        fragments = sorted(
            (round(yy), x, t)
            for yy, x, t in words
            if y - 0.9 <= yy < stop - 0.9 and 180 <= x < 340
        )
        text = clean(" ".join(t for _, _, t in fragments))
        yield key, onset[0], text, serious, dose[0], day[0]


def listing(folder, cases):
    name, section, digest = LISTINGS["s1"]
    path = folder / name
    pages = extract(path, digest)
    keys = set(cases.SUBJID)
    hits = [
        i
        for i, p in enumerate(pages, 1)
        if section in p and keys.intersection(TOKEN.findall(p))
    ]
    # Subject headers and wrapped rows may span adjacent pages.
    selected = sorted(
        {
            i + k
            for i in hits
            for k in (-1, 0, 1)
            if 1 <= i + k <= len(pages) and section in pages[i + k - 1]
        }
    )
    words = sorted(word for i in selected for word in bbox(path, i))
    printed = Counter(printed_rows(words, keys))
    expected = [
        (
            r.SUBJID,
            stamp(r.when),
            clean(r.AEDECOD + r.AETERM),
            r.AESER,
            r.dose,
            r.day + 1,
        )
        for r in cases.itertuples()
    ]
    require(len(set(expected)) == len(cases), "Ambiguous event key")
    matched = cases[[printed[k] == 1 for k in expected]]
    return {
        **dose_counts(matched),
        "matched": len(matched),
        "missing": sum(printed[k] == 0 for k in expected),
        "ambiguous": sum(printed[k] > 1 for k in expected),
    }


S38 = "125742_S38_M5_c4591001-508-safety-tables.pdf"
S38_SHA = "dc53b0920a65c464fc2ddc2627517636654e943ab2f3c075b36bb821e82a9be7"
CORRESPONDENCE_SHA = "71f034fb9b8883094c370432e95e1d010897788046d979e24409301c05b2f022"
OTHER = {
    "125742_S1_M1_meeting-correspondence.pdf",
    "43A_STN-125742.0-4AUG21-LRP-FU-IR-2.pdf",
    "125742_S26_M1_fda-bnt-cl.pdf",
    "125742_S10_M1_appendix-1.pdf",
    "125742_S89_M1_comments-advice-req.pdf",
    "125742_S105_M1_req-comments-advice-bpdr.pdf",
}


def correspondence(folder):
    """Match the original archive basenames. File counts are not request counts."""
    files = sorted(
        p
        for p in folder.glob("*.pdf")
        if p.name in OTHER
        or (
            "125742" in p.name
            and re.search(r"Telecon|125742_S\d+_M1_.*res?ponse", p.name, re.IGNORECASE)
        )
    )
    digests = hashlib.sha256()
    hits = Counter()
    for path in files:
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        digests.update((path.name + " " + checksum + "\n").encode())
        text = clean(" ".join(extract(path, checksum)))
        hits["scant_text_manual_review"] += int(len(text) <= 100)
        for key in [
            "chestpain",
            "chestdiscomfort",
            "myocardialinfarct",
            "within28days",
            "28daysofany",
        ]:
            hits[key] += int(key in text)
        hits["three_terms"] += int(all(clean(name) in text for name in TERMS))
        hits["telecon"] += int("telecon" in path.name.lower())
        hits["response"] += int(bool(re.search(r"res?ponse", path.name, re.IGNORECASE)))
        hits["information_request_filename"] += int(
            "information-reques" in path.name.lower()
        )
    require(
        digests.hexdigest() == CORRESPONDENCE_SHA, "Review changed correspondence set"
    )
    return {"pdfs": len(files), **hits, "manifest_sha256": digests.hexdigest()}


def response(folder, s, ad):
    pages = extract(folder / S38, S38_SHA)
    headers = all(
        all(
            f"{arm}/Dose {dose}" in " ".join(page.split())
            for arm in ["BNT162b2 (30 μg)", "Placebo"]
            for dose in [1, 2]
        )
        for page in pages[12:15]
    )
    t = pages[26]
    require(
        "Table.T" in t and "Table.U" in pages[27] and headers, "Review S38 pagination"
    )
    # Skip the phase 2/3 header and retain the # after-unblinding flag.
    printed = Counter(re.findall(r"\b[1-4]/\d+#?", t.split("Investigator", 2)[-1]))
    z = ad[
        ad.AESER.eq("Y")
        & ad.AREL.eq("RELATED")
        & ad[KEY].isin(s.index[s.SAF1FL.eq("Y") & s.AGEGR1N.isin([2, 5])])
    ].copy()
    doses = ["VAX101DT", "VAX102DT", "VAX201DT", "VAX202DT"]
    actual = Counter()
    related_mi = 0
    for _, r in z.iterrows():
        ref = s.loc[r[KEY], doses[int(r.VAXNO) - 1]]
        suffix = "#" if r.ASTDT >= r.UNBLNDDT else ""
        item = f"{int(r.VAXNO)}/{int(r.ASTDT - ref + 1)}{suffix}"
        actual[item] += 1
        if r.AEDECOD == GENERIC:
            require(
                suffix == "#"
                and r.ASTDT - ref > 27
                and f"{GENERIC} {item}" in " ".join(t.split()),
                "Review S38 infarction timing",
            )
            related_mi += 1
    require(printed == actual and related_mi == 1, "Check S38 table T")
    # Table U relative day is anchored to date of death, not symptom onset.
    u = "\n".join(
        line
        for page in pages[27:31]
        for line in page.splitlines()
        if "C4591001 " in line
    )
    deaths = Counter(re.findall(r"\b[1-4]/\d+", u))
    d = s[
        s.SAFFL.eq("Y")
        & s.AGEGR1N.isin([2, 5])
        & s.PHASEN.ne(1)
        & s.DTHDT.notna()
        & s.VAX101DT.notna()
    ]
    shot = d[doses].notna().sum(axis=1)
    elapsed = d.DTHDT - d[doses].max(axis=1)
    require(
        deaths
        == Counter(
            f"{int(a)}/{int(b) + 1}" for a, b in zip(shot, elapsed, strict=True)
        ),
        "Check S38 table U",
    )

    def counts(values):
        return {
            key: sum(n for v, n in values.items() if v.startswith(key + "/"))
            for key in "1234"
        }

    return {
        "table_q_both_doses": headers,
        "table_t_related_serious": counts(printed),
        "table_u_deaths": counts(deaths),
        "table_t_related_mi_after_unblinding_outside_window": related_mi,
        "dose_day_multisets_match": True,
    }


def audit(root):
    folder = root / "pfizer-ir45"
    dirs = [root, root / "pfizer-day0", root / "trial-integrity-20261229"]
    meta = {
        item["id"].removeprefix("pfizer-"): item
        for item in json.loads((ROOT / "files.json").read_text())
    }
    s = unique_index(
        read(
            dirs,
            "s1",
            ADSL_FIELDS
            + " SUBJID TRT01P VAX101TM VAX102TM VAX201DT VAX202DT DTHDT RAND1FL SAF1FL",
        )
    )
    p = populations(s)
    a = read(dirs, "ae", "AESEQ AEDECOD AEPTCD AECAT AESTDTC AETERM AESER AEOUT AEREL")
    ad = read_diaries(
        dirs, "adae", ADAE_FIELDS + " AEREL AESTDTC VAXNO AETPDOS", meta["adae"]
    )
    flags = classify(p, ad)
    z, q = select(s, a, ad, flags)
    first = q[q.first_day.between(0, 27)]
    extra = z[z.month1 & ~z.eligible & z.AEDECOD.isin(TERMS)]
    summary = tables(folder, p, ad, flags)
    filled = response(folder, s, ad)
    appendix = listing(root / "pfizer-verification", q)
    scan = correspondence(folder)
    require(
        appendix["matched"] == len(q)
        and scan["three_terms"] == 0
        and scan["pdfs"] == 169,
        "Review listing or correspondence scope",
    )
    return {
        "trial": "C4591001",
        "order": ["BNT162b2", "Placebo"],
        "rows": by_term(q),
        **dose_counts(q),
        "events": pair(q),
        "people": pair(q.drop_duplicates(KEY)),
        "dose1_calendar": pair(first),
        "overlap_after_dose2": pair(first, first.dose.eq(2)),
        "day0": pair(q, q.day.eq(0)),
        "day28_outside": pair(z, z.in_blind & z.AEDECOD.isin(TERMS) & z.day.eq(28)),
        "serious": pair(q, q.AESER.eq("Y")),
        "fatal": pair(q, q.AEOUT.eq("FATAL")),
        "investigator_related": pair(q, q.AEREL.eq("RELATED")),
        "acute_mi_separate": dose_counts(z[z.eligible & z.AEDECOD.eq(ACUTE)]),
        "adae_matches": len(q),
        "listing": appendix,
        "tables": summary,
        "additional_month1_events": pair(extra),
        "s38": filled,
        "correspondence": scan,
        "methods": METHODS,
        "findings": FINDINGS,
        "sources": SOURCES
        + [
            {
                "title": "Pfizer C4591001 S1 " + ("ADSL" if k == "s1" else k.upper()),
                "url": BOX + meta[k]["reference"],
            }
            for k in ["s1", "ae", "adae"]
        ],
        "sha256": {
            "s38": S38_SHA,
            "summary": SUMMARY_SHA,
            "listing": LISTINGS["s1"][2],
            **{k: meta[k]["sha256"] for k in ["s1", "ae", "adae"]},
        },
    }


METHODS = [
    "Apply FDA’s Moderna P301 request as a comparison rule to Pfizer C4591001 S1. Select the first phase 2/3 enrollment with a recorded dose 1 by original assignment. Keep onset from first injection through the individual blinded end, with trial cutoff 13 March 2021.",
    "Use the exact preferred terms Chest pain, Chest discomfort and Myocardial infarction. Keep Acute myocardial infarction separate because it has a different code. The three-term event total is not an infarction count.",
    "Day 0 is the injection date. For each event count days 0–27 from the latest dose once, resetting at dose 2. Compare with a fixed 28-day interval from dose 1 even if dose 2 has occurred. Verify same-day ordering with available clock times and ADAE minutes.",
    "Match participant and event sequence across AE and ADAE. Check the term, onset, recorded outcome, seriousness, relatedness and dose number. In S1 Appendix 16.2.7.4.1 match participant, preferred and investigator terms, onset date, seriousness, dose and inclusive relative day. A printed day 1 means elapsed day 0.",
    "Recreate Pfizer clinical safety tables 6 and 8 for ages 16+ by administered arm using the safety-table script. Table 6 runs through the protocol month-one visit after dose 2. Table 8 spans blinded follow-up. Compare distinct people per preferred term to printed numerators, including acute infarction as a separate check.",
    "Check the July 22 FDA request and Pfizer S38 reply. Confirm both dose columns for solicited reactions in Q. Compare dose and inclusive relative-day frequencies in T (investigator-related serious events, including the unblinding marker) and U (deaths). Count study injections, including placebo. Tables T and U extend past unblinding. These checks allow repeated dose/day pairs. They do not establish case identity.",
    "Search extractable text in the BLA 125742 correspondence files from the Pfizer document archive. Include Telecon files, Module 1 response files and six additional correspondence or attachment files selected by name in the script. Normalize case, punctuation and whitespace. Review hits in context. Six pages in five files with little extractable text were visually inspected. The same request can appear in multiple files and image-only content can escape text search.",
]
FINDINGS = [
    "All 34 qualifying reports in 33 people appear in both ADAE and the adverse event appendix. The appendix explicitly includes all 14 dose 2 events. These sources show no blanket omission of second-dose reports.",
    "Twenty reports followed dose 1 before another injection. Counting the first 28 days from dose 1 instead gives 25 because five followed dose 2 within that interval.",
    "Pfizer’s month-one table includes three additional placebo reports beyond day 27. It also counts a repeated chest discomfort report once per person. The printed term counts match after using the original definitions.",
    "The investigator-related infarction in Pfizer S38 table T was flagged as occurring on or after unblinding, beyond 27 days from the last dose. It falls outside this comparison.",
    "No Pfizer request for the same three terms within 28 days by dose was identified in the correspondence examined. The July request and S38 reply concern different tables. The response includes both doses in table Q, investigator-related serious events in T and deaths in U. Pfizer S41 discusses a 28-day acute infarction window for a separate postmarketing study. These findings do not establish that every exchange was available or complete.",
]
SOURCES = [
    {
        "title": "FDA to Moderna · IR45, January 13, 2022",
        "url": "https://phmpt.org/wp-content/uploads/2025/05/84_BLA-125752-0_01-13-2022_Telecon_Information-Reques.pdf",
    },
    {
        "title": "Pfizer S1 · adverse event appendix 16.2.7.4.1, ZIP",
        "url": "https://icandecide.org/wp-content/uploads/2022/07/125742_S1_M5_5351_c4591001-interim-mth6-adverse-events.zip",
    },
    {
        "title": "Pfizer clinical safety summary · tables 6 and 8, pp. 82, 89, 120–121, 128",
        "url": "https://phmpt.org/wp-content/uploads/2021/12/STN-125742_0_0-Section-2.7.4-summary-clin-safety.pdf#page=82",
    },
    {
        "title": "FDA to Pfizer · July 22 request, clinical table templates",
        "url": "https://icandecide.org/wp-content/uploads/2023/09/30A_BLA-125742-0_07-22-2021_Telecon_Information-Reques.pdf",
    },
    {
        "title": "Pfizer S38 · follow-up 4 on the July request",
        "url": "https://icandecide.org/wp-content/uploads/2023/09/125742_S38_M1_response-22jul2021.pdf",
    },
    {
        "title": "Pfizer S38 · submitted safety tables Q–U, pp. 13–31",
        "url": "https://icandecide.org/wp-content/uploads/2023/01/125742_S38_M5_c4591001-508-safety-tables.pdf#page=13",
    },
    {
        "title": "Pfizer S41 · C4591009 postmarketing protocol",
        "url": "https://icandecide.org/wp-content/uploads/2023/08/125742_S41_M1_response-10aug2021.pdf",
    },
    {
        "title": "Pfizer correspondence · archive index",
        "url": "https://icandecide.org/pfizer-documents/",
    },
]

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    try:
        result = audit(cli.parse_args().root)
    except Exception:  # noqa: BLE001 - prevent parser messages from releasing records
        raise SystemExit(
            "Check file permissions, inputs, eligibility and PDF agreement."
        ) from None
    print(json.dumps(result, ensure_ascii=False, indent=2))
