"""Recalculate P301 myocardial infarction counts with sponsor and registry checks.

From research run python -m scripts.moderna_mi PRIVATE_DIRECTORY.
Use the private layout of moderna_day0 plus S27 AE and S3 ADAE/DD from
trial-integrity-20261229. In moderna-mi/ keep the S3 Part A report as
mi_blind.pdf, its first addendum as mi_body.pdf, and the 21 March 2024
ClinicalTrials.gov API v2 NCT04470427 JSON snapshot as mireg.json.
Requires Poppler pdftotext and zstd. Output is aggregate JSON only.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

import pandas as pd

from scripts.mi_windows import summarize
from scripts.moderna_assessments import EXTRA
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

MI = "Myocardial infarction"
ACUTE = "Acute myocardial infarction"
CODES = {MI: 10028596, ACUTE: 10000891}
MENTION = r"(?i)myocard\w*\s*infar|\b(?:N?STEMI|AMI|MI)\b|heart attack"
KEY = ["USUBJID", "AESEQ"]
FIELDS = [
    "AESEQ",
    "AETERM",
    "AELLT",
    "AEDECOD",
    "AESTDTC",
    "AEENDTC",
    "AESER",
    "AESDTH",
    "AEOUT",
    "AEREL",
]
S27 = (
    "moderna-p301-s27-ae.xpt",
    "2204343299932",
    "3b3e5b92287c1b9a2aa69023210fe5133dc655d4228e02d57c63e1b2a55236a9",
)
DOCS = {
    "mi_blind.pdf": "9aaadebb2ac56fb79406f5a1385f84ad746a7fb05dc5ffbb69a6d3ea15c516ea",
    "mi_body.pdf": "d045a5dbdc0fca11d870a9bc0ef996a0d62f0fe8ca706c351ae8304a90c00d04",
    "mireg.json": "816703506cb048e48d9607aea011cd0b722456b63e18ceea5cd505f9ce657749",
}
SOURCES = [
    {
        "title": "FDA SPIKEVAX review, p. 76 · MI within 28 days of any dose",
        "url": "https://www.fda.gov/media/156342/download#page=76",
    },
    {
        "title": "Moderna P301 Part A report · Tables 7-22, 7-23 and 14.3.1.8.1.1, PDF pp. 344–345, 354 and 2994",
        "url": "https://drive.google.com/file/d/1HxYlwRHJ784CvvV-gYjHfkoYaW9LE1Th/view",
    },
    {
        "title": "Moderna P301 addendum 1 · Table 14.3.1.32.1.1, PDF p. 279",
        "url": "https://drive.google.com/file/d/1CsGxS50MnhevSjvSET5TQPuVCeWfqhdR/view",
    },
    {
        "title": "ClinicalTrials.gov NCT04470427 · March 2024 results, serious events in Part A",
        "url": "https://clinicaltrials.gov/study/NCT04470427?tab=results",
    },
    {
        "title": "P301 statistical analysis plan v2, p. 59 · safety collection windows",
        "url": "https://cdn.clinicaltrials.gov/large-docs/27/NCT04470427/SAP_001.pdf#page=59",
    },
]


def document(root, name):
    path = root / "moderna-mi" / name
    require(
        path.is_file() and not path.stat().st_mode & 0o077,
        "Missing or shared reference",
    )
    require(
        hashlib.sha256(path.read_bytes()).hexdigest() == DOCS[name], "Reference version"
    )
    return path


def published(root):
    """Read counts from specific aggregate table rows. Standardize to vaccine first."""

    def counts(path, number, term, n=2):
        text = subprocess.check_output(
            [
                "pdftotext",
                "-layout",
                "-f",
                str(number),
                "-l",
                str(number),
                str(path),
                "-",
            ],
            text=True,
        )
        rows = [
            line.strip()
            for line in text.splitlines()
            if line.strip().startswith(term + " ")
        ]
        require(len(rows) == 1, "Expected one sponsor table row")
        values = re.sub(r"\([^)]*\)", "", rows[0][len(term) :]).split()
        return [int(value) for value in values[:n]]

    blind = document(root, "mi_blind.pdf")
    add = document(root, "mi_body.pdf")
    serious = {
        term: counts(blind, page, term)[::-1]
        for term, page in [(MI, 344), (ACUTE, 345)]
    }
    early = {term: counts(blind, 2994, term)[::-1] for term in CODES}
    related = counts(blind, 354, ACUTE)[::-1]
    open_label = {term: counts(add, 279, term, 3) for term in CODES}
    record = json.loads(document(root, "mireg.json").read_text())
    protocol = record["protocolSection"]
    require(protocol["identificationModule"]["nctId"] == "NCT04470427", "Study")
    events = record["resultsSection"]["adverseEventsModule"]
    groups = {g["title"]: g["id"] for g in events["eventGroups"]}
    cols = [groups[f"Part A (Blinded): {arm}"] for arm in ARMS]
    later = {}
    for event in events["seriousEvents"]:
        if event["term"] in CODES:
            byid = {v["groupId"]: v for v in event["stats"]}
            require(
                [byid[k]["numAtRisk"] for k in cols] == [15184, 15162],
                "Registry denominator",
            )
            later[event["term"]] = [byid[k]["numAffected"] for k in cols]
    require(set(later) == set(CODES), "Registry terms")
    return {
        "sponsor_serious": serious,
        "sponsor_any_dose_28": early,
        "sponsor_related_acute": related,
        "sponsor_open_label": open_label,
        "open_label_order": [
            "Placebo without crossover",
            "Placebo then mRNA-1273",
            "Original mRNA-1273",
        ],
        "registry": later,
        "registry_date": protocol["statusModule"]["lastUpdatePostDateStruct"]["date"],
        "registry_difference": {
            k: [new - old for new, old in zip(later[k], serious[k], strict=True)]
            for k in CODES
        },
        "registry_limit": "The registry followed Part A to its specified transition or last observation and was posted later. It does not expose participant overlap between preferred terms. The aggregate differences cannot identify additional people, reclassification or revisions to individual records.",
    }


def participants(root):
    d = subjects(root)
    p = d[d.RANDFL.eq("Y") & d.DOSE1FL.eq("Y")].copy()
    require(
        p.SAFFL.eq("Y").all()
        and p.stop.notna().all()
        and p.EXTDT.eq(pd.Timestamp("2021-05-04")).all(),
        "Study window",
    )
    require(p.CUTOFFDT.eq(pd.Timestamp("2021-03-26")).all(), "Part A cutoff")
    require(
        not (
            p.stop.gt(p.DTHDT)
            | p.stop.gt(p.EOSDT)
            | p.stop.ge(p.UBLDDT)
            | p.stop.lt(p.DOSE2DT)
        ).any(),
        "End or second dose",
    )
    second = load(root, "ex", ["VISIT", "EXSTDTC"])
    second = second[
        second.VISIT.eq("Visit 2 Day 29") & second.USUBJID.isin(p.index)
    ].set_index("USUBJID")
    require(
        second.index.is_unique
        and iso(second.EXSTDTC).reindex(p.index).eq(p.DOSE2DT).sum()
        == p.DOSE2DT.notna().sum()
        and len(second) == p.DOSE2DT.notna().sum(),
        "Second exposure",
    )
    return p


def coded(frame):
    return frame.AEDECOD.isin(CODES)


def events(root, p):
    a = load(root, "ae", FIELDS)
    raw = a.AETERM.str.contains(MENTION, na=False)
    require(
        a.AEDECOD.str.contains(MENTION, na=False).equals(coded(a)),
        "Additional preferred term",
    )
    require(
        not (a.AELLT.str.contains(MENTION, na=False) & ~coded(a)).any(),
        "Additional lower-level term",
    )
    sel = a[coded(a)].copy()
    require(
        sel.USUBJID.isin(p.index).all() and not sel.duplicated(KEY).any(),
        "Source linkage",
    )
    other = load(root, "s27", FIELDS, inputs={"s27": S27})
    shared = ["USUBJID", *(f for f in FIELDS if f != "AESEQ")]
    rep = sel.merge(other[coded(other)], on=shared, validate="1:1")
    require(
        len(sel) == int(coded(other).sum()) == len(rep), "AE release reconciliation"
    )
    ad = load(
        root,
        "adae",
        [
            "AESEQ",
            "AESTDTC",
            "AESER",
            "AETERM",
            "AEDECOD",
            "AEREL",
            "AEPTCD",
            "APERIOD",
            "ASTDT",
            "D28FL",
            "TRTEMFL",
        ],
        inputs=EXTRA,
    )
    keys = KEY + ["AESTDTC", "AESER", "AETERM", "AEDECOD", "AEREL"]
    e = sel.merge(ad[coded(ad)], on=keys, validate="1:1")
    require(
        len(e) == len(sel) == int(coded(ad).sum())
        and e.AEPTCD.eq(e.AEDECOD.map(CODES)).all(),
        "AE to ADAE",
    )
    # A specific diagnosis in the narrative may be coded under a broader term.
    # Require concordance in the two raw releases and the analysis file.
    candidates = a[raw & ~coded(a)]
    acs = candidates[
        candidates.AEDECOD.eq("Acute coronary syndrome")
        & candidates.AETERM.str.contains(
            "NON ST ELEVATED MYOCARDIAL INFARCTION", regex=False
        )
    ]
    require(
        len(acs) == 1
        and not acs.USUBJID.isin(e.USUBJID).any()
        and len(
            acs.merge(
                other[
                    other.USUBJID.isin(acs.USUBJID)
                    & other.AEDECOD.eq("Acute coronary syndrome")
                ],
                on=shared,
                validate="1:1",
            )
        )
        == 1
        and len(acs.merge(ad, on=keys, validate="1:1")) == 1,
        "Check reported non-ST elevation diagnosis",
    )
    require(
        len(candidates) == 2
        and candidates.loc[candidates.AEDECOD.eq("Nausea"), "USUBJID"]
        .isin(e.USUBJID)
        .all(),
        "Review possible duplicate MI mentions",
    )
    e["id"] = e.USUBJID
    e["term"] = e.AEDECOD
    e["arm"] = e.id.map(p.TRT01P)
    e["start"] = iso(e.AESTDTC)
    require(
        e.start.notna().all() and e.start.eq(pd.to_datetime(e.ASTDT)).all(),
        "Partial or discordant onset",
    )
    e["day"] = (e.start - e.id.map(p.TR01SDT)).dt.days
    e["blind"] = e.start.between(e.id.map(p.TR01SDT), e.id.map(p.stop))
    e["elapsed"] = (e.start - e.id.map(p.DOSE2DT)).dt.days
    e["elapsed"] = e.elapsed.where(e.elapsed.ge(0), e.day)
    e["serious"] = e.AESER.eq("Y")
    e["fatal"] = e.AESDTH.eq("Y")
    e["related"] = e.AEREL.eq("RELATED")
    require(
        e.AESER.isin(["Y", "N"]).all() and e.fatal.eq(e.AEOUT.eq("FATAL")).all(),
        "Outcome definitions",
    )
    require(
        e.blind.eq(e.APERIOD.eq(1)).all() and e.TRTEMFL.eq("Y").all(),
        "Period assignment",
    )
    require(
        e.start.le(e.id.map(p.EXTDT)).all()
        and not (e.start.gt(e.id.map(p.EOSDT)) | e.start.gt(e.id.map(p.DTHDT))).any(),
        "Onset after end",
    )
    return (
        e,
        a[raw & a.USUBJID.isin(p.index)].copy(),
        int(rep.AESEQ_x.ne(rep.AESEQ_y).sum()),
    )


def people(rows):
    return pair(rows.drop_duplicates("id").arm)


def metrics(rows):
    return {
        "events": pair(rows.arm),
        "people": people(rows),
        "serious": people(rows[rows.serious]),
        "fatal": people(rows[rows.fatal]),
        "serious_events": pair(rows.arm, rows.serious),
        "fatal_events": pair(rows.arm, rows.fatal),
    }


def post_unblinding(root, p, e):
    after = e[~e.blind]
    require(
        after.start.gt(after.id.map(p.UBLDDT)).all() and after.APERIOD.eq(2).all(),
        "Unresolved later events",
    )
    ex = load(root, "ex", ["VISIT", "EXTRT", "EXSTDTC"])
    open_label = ex[
        ex.VISIT.str.contains("OL-")
        & ex.EXTRT.eq("mRNA-1273")
        & ex.USUBJID.isin(p.index)
    ].copy()
    open_label["given"] = iso(open_label.EXSTDTC)
    require(open_label.given.notna().all(), "Open-label vaccine dates")
    crossed = p.open_vaccine.le(p.EXTDT) & p.TRT01P.eq("Placebo")
    following = after[after.start.ge(after.id.map(p.open_vaccine))]
    cross = following[following.id.isin(p.index[crossed])]
    links = cross.merge(open_label[["USUBJID", "given"]], on="USUBJID")
    recent = links[(links.start - links.given).dt.days.between(0, 27)]
    return {
        **metrics(after),
        "n_unblinded": pair(p.TRT01P, p.UBLDDT.le(p.EXTDT)),
        "n_crossover": pair(p.TRT01P, crossed),
        "n_open_vaccine": pair(p.TRT01P, p.open_vaccine.le(p.EXTDT)),
        "after_open_vaccine": people(following),
        "after_crossover": people(cross),
        "within_0_27_of_crossover_dose": people(recent),
        "after_march_cutoff": people(after[after.start.gt(after.id.map(p.CUTOFFDT))]),
        "before_or_on_march_cutoff": people(
            after[after.start.le(after.id.map(p.CUTOFFDT))]
        ),
    }


def audit(root):
    p = participants(root)
    e, raw, reordered = events(root, p)
    blinded = e[e.blind]
    later = e[~e.blind]
    pn = pd.DataFrame(
        {
            "vac": p.TRT01P.eq(ARMS[0]),
            "stop": (p.stop - p.TR01SDT).dt.days,
            "dose2": (p.DOSE2DT - p.TR01SDT).dt.days,
        }
    )
    result = summarize(pn, e)
    acs = raw[raw.AEDECOD.eq("Acute coronary syndrome")].copy()
    acs["id"] = acs.USUBJID
    acs["term"] = "ACS with reported NSTEMI"
    acs["day"] = (iso(acs.AESTDTC) - acs.id.map(p.TR01SDT)).dt.days
    acs["serious"] = acs.AESER.eq("Y")
    acs["fatal"] = acs.AEOUT.eq("FATAL")
    require(
        acs.day.between(0, acs.id.map(pn.stop)).all()
        and acs.serious.all()
        and not acs.fatal.any(),
        "Check extra report",
    )
    cols = ["id", "term", "day", "serious", "fatal"]
    alternate = summarize(pn, pd.concat([e[cols], acs[cols]], ignore_index=True))
    for window in result["windows"].values():
        window["per_100k_person_years"] = [
            round(36525000 * n / d, 2) if d else None
            for n, d in zip(window["people"], window["person_days"], strict=True)
        ]
    early = blinded[blinded.elapsed.between(0, 27)]
    require(
        blinded.elapsed.between(0, 27).eq(blinded.D28FL.eq("Y")).all(),
        "Any-dose window flag",
    )
    require(not e.elapsed.eq(0).any(), "Check onset times on injection days")
    require(not e.day.lt(0).any(), "Check predose dates")
    deaths = p.DTHDT.between(p.TR01SDT, p.stop)
    after_mi = blinded[blinded.id.isin(p.index[deaths])]
    fatal = e[e.fatal]
    require(
        fatal.serious.all()
        and iso(fatal.AEENDTC).eq(fatal.id.map(p.DTHDT)).all()
        and fatal.start.le(fatal.id.map(p.DTHDT)).all(),
        "MI-linked death",
    )
    dd = load(root, "dd", ["DDTESTCD", "DDSTRESC"], inputs=EXTRA)
    dd = dd[dd.DDTESTCD.eq("DTHCAUS")]
    require(
        fatal.id.isin(dd.USUBJID).all() and dd.DDSTRESC.eq("ADVERSE EVENT").all(),
        "Death domain",
    )
    docs = published(root)
    require(e.arm.eq(e.id.map(p.TRT01A)).all(), "Check actual-arm comparisons")
    for term in CODES:
        require(
            docs["sponsor_serious"][term]
            == people(blinded[blinded.term.eq(term) & blinded.serious]),
            "Part A report",
        )
        require(
            docs["sponsor_any_dose_28"][term] == people(early[early.term.eq(term)]),
            "28-day report",
        )
        over = later[later.term.eq(term) & later.serious]
        cross = over.start.ge(over.id.map(p.open_vaccine)) & over.arm.eq("Placebo")
        expect = [
            int(over.loc[~cross & over.arm.eq("Placebo"), "id"].nunique()),
            int(over.loc[cross, "id"].nunique()),
            int(over.loc[over.arm.eq(ARMS[0]), "id"].nunique()),
        ]
        require(docs["sponsor_open_label"][term] == expect, "Part B report")
    require(
        docs["sponsor_related_acute"]
        == people(blinded[blinded.term.eq(ACUTE) & blinded.serious & blinded.related]),
        "Related serious MI",
    )
    require(
        people(early) == [5, 2]
        and not early.related.any()
        and not early.elapsed.le(7).any(),
        "FDA review p. 76",
    )
    rd = iso(raw.AESTDTC)
    hits = raw[rd.between(raw.USUBJID.map(p.TR01SDT), raw.USUBJID.map(p.stop))].copy()
    hits["arm"] = hits.USUBJID.map(p.TRT01P)
    hits["id"] = hits.USUBJID
    added = hits[~coded(hits)]
    require(len(raw[coded(raw)]) == len(e), "Coded MI without raw keyword")
    checks = {
        **docs,
        "safety_n_as_treated": pair(p.TRT01A),
        "all_mi_rows": len(e),
        "ae_adae_matches": len(e),
        "s27_matches": len(e),
        "s27_renumbered": reordered,
        "missing_or_partial_onset": pair(e.arm, e.start.isna()),
        "before_first_dose": pair(e.arm, e.day.lt(0)),
        "dose_day": pair(e.arm, e.elapsed.eq(0)),
        "after_blind": people(later),
        "serious_related": people(blinded[blinded.serious & blinded.related]),
        "any_dose_d28_flag": people(blinded[blinded.D28FL.eq("Y")]),
        "any_dose_d28_related": people(early[early.related]),
        "word_search": {
            "raw_rows": len(raw),
            "coded_without_raw_mention": len(e) - int(coded(raw).sum()),
            "blinded_raw_mentions": pair(hits.arm),
            "blinded_raw_people": people(hits),
            "blinded_extra_mentions": pair(added.arm),
            "extra_terms": {k: int(n) for k, n in added.AEDECOD.value_counts().items()},
            "extra_people_without_mi": people(added[~added.id.isin(blinded.id)]),
        },
    }
    inputs = {k: INPUTS[k] for k in ("adsl", "dm", "ex", "ae")}
    inputs.update({"adae": EXTRA["adae"], "dd": EXTRA["dd"], "s27_ae": S27})
    return {
        **result,
        "trial": "P301",
        "order": ARMS,
        "cutoff": "2021-03-26",
        "extract": "2021-05-04",
        "either_dose_0_27": metrics(early),
        "either_dose_0_6": metrics(blinded[blinded.elapsed.le(6)]),
        "post_unblinding": post_unblinding(root, p, e),
        "through_release": metrics(e),
        "followup_checks": {
            "after_death": pair(p.TRT01P, p.stop.gt(p.DTHDT)),
            "after_discontinuation": pair(p.TRT01P, p.stop.gt(p.EOSDT)),
            "after_study_end": pair(p.TRT01P, p.stop.gt(p.EXTDT)),
            "on_or_after_unblinding": pair(p.TRT01P, p.stop.ge(p.UBLDDT)),
            "end_on_recorded_death": pair(p.TRT01P, p.stop.eq(p.DTHDT)),
            "end_on_study_exit": pair(p.TRT01P, p.stop.eq(p.EOSDT)),
        },
        "subtypes": {
            "STEMI": people(blinded[blinded.AELLT.str.startswith("ST segment")]),
            "NSTEMI": people(blinded[blinded.AELLT.str.startswith("Non ST")]),
            "other_acute": people(
                blinded[
                    blinded.term.eq(ACUTE)
                    & ~blinded.AELLT.str.startswith(("ST segment", "Non ST"))
                ]
            ),
            "generic": people(
                blinded[
                    blinded.term.eq(MI) & blinded.AELLT.ne("Old myocardial infarction")
                ]
            ),
            "old": people(blinded[blinded.AELLT.eq("Old myocardial infarction")]),
        },
        "deaths": {
            "all": pair(p.TRT01P, deaths),
            "among_mi": people(after_mi),
            "fatal_mi": people(blinded[blinded.fatal]),
            "other_fatal_ae": people(after_mi[~after_mi.fatal]),
        },
        "sensitivity": {
            "wording": alternate,
            "exclude_old": people(
                blinded[blinded.AELLT.ne("Old myocardial infarction")]
            ),
            "serious_only": people(blinded[blinded.serious]),
            "acute_pt_only": people(blinded[blinded.term.eq(ACUTE)]),
        },
        "verification": checks,
        "methods": METHODS,
        "findings": FINDINGS,
        "sha256": {**{k: v[2] for k, v in inputs.items()}, **DOCS},
        "sources": [
            *SOURCES,
            *[
                {
                    "title": f"FDA release · P301 S3 {k.upper()}"
                    if k != "s27_ae"
                    else "FDA release · P301 S27 AE",
                    "url": RELEASE + v[1],
                }
                for k, v in inputs.items()
            ],
        ],
    }


METHODS = [
    "Moderna COVE P301 S3. Use randomized participants with dose one recorded and group by original assignment. Follow from dose day zero through the earlier of AP01EDT and 26 March 2021 inclusive. Verify that observation ends before unblinding and no later than recorded death or study exit.",
    "Use the MedDRA preferred terms Myocardial infarction and Acute myocardial infarction. Subdivide by coded lower-level term for STEMI and NSTEMI. The other categories do not establish clinical subtype. Search verbatim reports separately for myocardial infarction, heart attack, MI, AMI, STEMI and NSTEMI. A mention alone is insufficient to count a diagnosis.",
    "Each coded event has a full onset date. None began on a blinded injection day, so unknown time of day did not affect assignment. Cumulative windows start at dose one. The any-dose window restarts at the most recent blinded injection. Count distinct people per window and retain event counts separately.",
    "Person-days run through first MI or observed window end inclusive. Rates use 365.25 days per year. Through counts people still followed on the last day. Routine unsolicited events had a 28-day collection window after each dose. Serious and medically attended events were collected throughout follow-up. Complete capture cannot be assumed.",
    "Serious means AESER=Y. Fatal requires AESDTH=Y, a fatal outcome and event end matching the registered death date. DD records an adverse event as the cause category. The specific diagnosis comes from AE. This is a coded association without independent clinical adjudication.",
    "The sponsor uses treatment received. All coded MI cases had matching assigned and received groups. The S27 check uses participant, terms, onset, end and outcome fields because sequence numbers changed. Do not count the second release as another cohort.",
    "Part B is separate through the 4 May 2021 extraction. Identify crossover by original placebo assignment and recorded open-label mRNA-1273 in EX. Compare onset against each open-label injection date. Follow-up length varies and the original placebo group no longer represents an unvaccinated control.",
]
FINDINGS = [
    "Within 28 days of either blinded injection, 5 vaccine and 2 placebo recipients had an MI. Within 28 days of dose one alone the counts were 1 and 2. No MI started within the first seven days after either injection.",
    "Across blinded follow-up there were 11 versus 15 participants with MI, including 10 versus 15 with serious MI and 2 versus 4 with fatal MI. The short and long windows answer different questions. These small counts do not establish a causal effect.",
    "All blinded serious counts by preferred term match the Part A report. One investigator-related serious event was in the placebo group beyond the 28-day window. None in that window was considered related.",
    "One serious record coded acute coronary syndrome explicitly reports a non-ST elevation MI. Including it gives 12 vs 15 people. The additional nausea report belongs to a person already counted. Clinical adjudication remains unavailable.",
    "Twelve more people had MI after unblinding, 5 originally assigned vaccine and 7 originally assigned placebo. All seven placebo-assigned cases followed crossover and three began within 28 days of a crossover injection.",
    "The 2024 registry reports more serious cases for some preferred terms than the 2021 report. Public aggregate results cannot establish why those numbers changed.",
]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(audit(parser.parse_args().root), indent=2, ensure_ascii=False))
