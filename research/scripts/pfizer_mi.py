"""Audit coded myocardial infarction in C4591001 S1, including dose day zero.

python -m scripts.pfizer_mi RESTRICTED > data/trial-integrity/pfizer_mi.json
Only aggregate results can leave the restricted workspace.
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from scripts.mi_windows import summarize
from scripts.pfizer_assessments import read_diaries
from scripts.pfizer_day0 import (
    BOX,
    KEY,
    ROOT,
    dates,
    manifest,
    pair,
    read,
    require,
    unique_index,
)

ACUTE = "Acute myocardial infarction"
GENERIC = "Myocardial infarction"
MI = {ACUTE: 10000891, GENERIC: 10028596}
BROAD = [ACUTE, GENERIC, "Acute coronary syndrome", "Coronary artery occlusion"]
LINK = [KEY, "AESEQ"]
MARKERS = (
    r"\b(?:AMI|MI)\b|(?i:\b(?:N[ -]?)?STEM[I1]\b|"
    r"(?:HEART|CARDIAC|MYOCARD\w*)[\s\-]+(?:ATTACK|INFARC\w*)|"
    r"\bINFARC\w*\W+(?:OF )?(?:THE )?(?:HEART|MYOCARD\w*))"
)

# FDA clinical review Table 44, pp. 104–105. Ordered by age 16–55, >55 and 16+.
FDA = {
    "n": [[12995, 13026], [8931, 8895], [21926, 21921]],
    "cardiac_disorders": [[30, 31], [57, 47], [87, 78]],
    ACUTE: [[2, 1], [4, 3], [6, 4]],
    GENERIC: [[0, 4], [4, 4], [4, 8]],
    "Acute coronary syndrome": [[1, 2], [0, 2], [1, 4]],
    "Coronary artery occlusion": [[0, 0], [0, 1], [0, 1]],
}
SERIOUS = {ACUTE: [6, 3], GENERIC: [4, 7]}


def people(z):
    return pair(z.drop_duplicates(KEY))


def population(s):
    p = s[s.PHASEN.ne(1) & s.RAND1FL.eq("Y") & s.VAX101DT.notna()].copy()
    p["vac"] = p.TRT01P.str.startswith("BNT162b2")
    p["stop"] = p.BDCSRDT - p.VAX101DT
    p["dose2"] = p.VAX102DT - p.VAX101DT
    p["died"] = p.DTHDT.between(p.VAX101DT, p.BDCSRDT)
    return p


def check_words(a):
    narrow = a.AEDECOD.isin(MI)
    require(
        a.AEPTCD.isin(MI.values()).eq(narrow).all()
        and a.loc[narrow, "AEDECOD"].map(MI).eq(a.loc[narrow, "AEPTCD"]).all(),
        "Changed preferred term coding",
    )
    words = {}
    for col in ["AETERM", "AELLT", "AEDECOD"]:
        hit = a[col].str.contains(MARKERS, na=False)
        words[col] = {
            "hits": int(hit.sum()),
            "additional_rows": int((hit & ~narrow).sum()),
            "coded_without_marker": int((~hit & narrow).sum()),
        }
    return words


def events(p, a):
    e = (
        a[a.AEDECOD.isin(BROAD)]
        .join(p, on=KEY, how="inner", validate="many_to_one")
        .copy()
    )
    require(
        e.AECAT.eq("ADVERSE EVENT").all() and not e.duplicated(LINK).any(),
        "Check event mapping",
    )
    e["when"] = dates(e.AESTDTC)
    require(e.when.notna().all(), "Partial or missing onset requires separate bounds")
    e["day"] = (e.when - e.VAX101DT).astype(int)
    e["term"] = e.AEDECOD
    e["id"] = e[KEY]
    e["serious"] = e.AESER.eq("Y")
    e["fatal"] = e.AEOUT.eq("FATAL")
    e["elapsed"] = e.day.where(~e.day.ge(e.dose2), e.day - e.dose2)
    e["blind"] = e.day.between(0, e.stop)
    e["on_or_before_death"] = e.died & e.when.le(e.DTHDT)
    return e.reset_index(drop=True)


def same_day(e):
    info = {}
    for k in ("1", "2"):
        z = e[e.when.eq(e[f"VAX10{k}DT"])]
        stamp = pd.to_datetime(z.AESTDTC, format="%Y-%m-%dT%H:%M", errors="coerce")
        seconds = stamp.dt.hour * 3600 + stamp.dt.minute * 60
        injection = z[f"VAX10{k}TM"]
        # At equal minutes, minute precision cannot establish order.
        info[k] = {
            "rows": pair(z),
            "earlier": pair(z, seconds.add(60).le(injection)),
            "unclear": pair(
                z,
                seconds.isna()
                | injection.isna()
                | injection.between(seconds, seconds + 59),
            ),
        }
    return info


def fda_check(s, ad, broad):
    """Apply the printed analysis footer separately from the assigned-arm reconstruction."""

    def subset(z):
        df = z[
            z.AGEGR1N.isin([2, 5]) & z.SAF1FL.eq("Y") & z.TRT01AN.isin([8, 9])
        ].copy()
        df["vac"] = df.TRT01AN.eq(8)
        return df

    base = subset(s.reset_index())
    ev = subset(
        ad[
            ad.AEBODSYS.eq("CARDIAC DISORDERS")
            & ad.VPHASE.isin(
                ["Vaccination 1", "Vaccination 2", "Follow Up 1", "Follow Up 2"]
            )
        ]
    )
    require(
        base.loc[base.vac, "TRT01A"].str.startswith("BNT162b2").all(),
        "Unexpected product",
    )

    def groups(z):
        return [people(z[z.AGEGR1N.eq(k)]) for k in [2, 5]] + [people(z)]

    table = {"n": groups(base), "cardiac_disorders": groups(ev)}
    for term in BROAD:
        table[term] = groups(ev[ev.AEDECOD.eq(term)])
    sae = {term: people(ev[ev.AEDECOD.eq(term) & ev.AESER.eq("Y")]) for term in MI}
    compared = ev[ev.AEDECOD.isin(BROAD)][LINK].merge(
        broad[LINK], on=LINK, how="outer", indicator=True, validate="one_to_one"
    )
    return {
        "age_order": ["16–55", ">55", "16+"],
        "table44": table,
        "table44_match": table == FDA,
        "sponsor_serious": sae,
        "sponsor_serious_match": sae == SERIOUS,
        "unmatched_search_rows": int(compared._merge.ne("both").sum()),
    }


def confirm(z, other):
    """Check all four-term rows against the same release's parallel files."""
    fields = ["AEDECOD", "AEOUT", "AESTDTC", "AEENDTC", "AESER"]
    joined = z[[*LINK, *fields]].merge(
        other[[*LINK, *fields]],
        on=LINK,
        how="left",
        validate="one_to_one",
        suffixes=("", "_other"),
    )
    agree = (
        pd.concat([joined[k].eq(joined[k + "_other"]) for k in fields], axis=1)
        .fillna(False)
        .all(axis=1)
    )
    return int(agree.sum())


def sponsor_search(p, broad, ad):
    ag = summarize(p, broad)
    z = broad.merge(ad[[*LINK, "AREL"]], on=LINK, validate="one_to_one", how="left")
    require(z.AREL.isin(["RELATED", "NOT RELATED"]).all(), "Unresolved relatedness")
    return {
        **ag["windows"]["blind"],
        "terms": ag["terms"],
        "over_30_days": pair(z, z.elapsed.gt(30)),
        "related": pair(z, z.AREL.eq("RELATED")),
        "outcomes": {
            key: pair(z, z.AEOUT.eq(label))
            for key, label in {
                "resolved": "RECOVERED/RESOLVED",
                "resolving": "RECOVERING/RESOLVING",
                "sequelae": "RECOVERED/RESOLVED WITH SEQUELAE",
                "fatal": "FATAL",
            }.items()
        },
        "resolving_without_end_date": pair(
            z, z.AEOUT.eq("RECOVERING/RESOLVING") & z.AEENDTC.eq("")
        ),
    }


def metrics(z):
    return {
        "events": pair(z),
        "people": people(z),
        "serious": people(z[z.serious]),
        "fatal": people(z[z.fatal]),
    }


def additional_windows(p, mi):
    # Unblinded days begin at the first day outside BDCSRDT in this release.
    unblind = p.UNBLNDDT.le(p.STCSRDT)
    require(
        p.STCSRDT.ge(p.BDCSRDT).all()
        and p.STCSRDT.gt(p.BDCSRDT).eq(unblind).all()
        and (p.UNBLNDDT[unblind] - 1).eq(p.BDCSRDT[unblind]).all(),
        "Ambiguous end of blinded follow-up",
    )
    require(
        not (p.STCSRDT.gt(p.DTHDT) | p.STCSRDT.gt(p.EOSDCDT)).any(),
        "Follow-up after death or study discontinuation",
    )
    require(
        mi.when.between(mi.VAX101DT, mi.STCSRDT).all(), "Onset outside the S1 interval"
    )
    require(
        mi.fatal.eq(mi.AESDTH.eq("Y")).all()
        and mi.loc[mi.fatal, "DTHDT"]
        .between(mi.loc[mi.fatal, "when"], mi.loc[mi.fatal, "STCSRDT"])
        .all(),
        "Unconfirmed MI death",
    )
    crossed = p.VAX201.str.startswith("BNT162b2") & p.VAX201DT.le(p.STCSRDT)
    require(
        (~crossed | (unblind & ~p.vac & p.VAX201DT.ge(p.UNBLNDDT))).all(),
        "Check crossover status",
    )
    post = mi[mi.when.ge(mi.UNBLNDDT)]
    after = post[post[KEY].isin(p.index[crossed]) & post.when.ge(post.VAX201DT)]
    shortly = (after.when - after.VAX201DT).between(0, 27) | (
        (after.when - after.VAX202DT).between(0, 27)
        & after.VAX202.str.startswith("BNT162b2")
    )
    either = mi[mi.blind & mi.elapsed.between(0, 27)]
    return {
        "either_dose_0_27": metrics(either),
        "post_unblinding": {
            **metrics(post),
            "n_unblinded": pair(p, unblind),
            "n_crossover": pair(p, crossed),
            "after_crossover": people(after),
            "within_0_27_of_crossover_dose": people(after[shortly]),
        },
        "through_release": metrics(mi),
        "followup_checks": {
            "after_death": pair(p, p.BDCSRDT.gt(p.DTHDT)),
            "after_discontinuation": pair(p, p.BDCSRDT.gt(p.EOSDCDT)),
            "after_study_end": pair(p, p.BDCSRDT.gt(p.STCSRDT)),
            "on_or_after_unblinding": pair(p, p.BDCSRDT.ge(p.UNBLNDDT)),
            "end_on_recorded_death": pair(p, p.BDCSRDT.eq(p.DTHDT)),
        },
    }


def audit(root):
    root = Path(root)
    dirs = [root, root / "pfizer-day0", root / "trial-integrity-20261229"]
    meta = {k: v for k, v in manifest().items() if k in ["s1", "ae"]}
    for item in json.loads((ROOT / "files.json").read_text()):
        key = item["id"].removeprefix("pfizer-")
        if key in ["adae", "ae-supp", "adae-supp"]:
            meta[key] = item
    s = unique_index(
        read(
            dirs,
            "s1",
            "TRT01AN TRT01A TRT01P VAX101DT VAX102DT VAX101TM VAX102TM BDCSRDT DTHDT AGEGR1N PHASEN SAF1FL RAND1FL UNBLNDDT VAX201DT VAX202DT VAX201 VAX202 EOSDCDT STCSRDT",
        )
    )
    p = population(s)
    shared = "AESEQ AEDECOD AEOUT AESTDTC AEENDTC AESER"
    a = read(dirs, "ae", shared + " AECAT AETERM AESDTH AELLT AEPTCD")
    ad = read_diaries(
        dirs,
        "adae",
        shared + " AEBODSYS VPHASE AGEGR1N SAF1FL TRT01AN AREL",
        meta["adae"],
    )
    e = events(p, a)
    broad = e[e.blind]
    mi = e[e.term.isin(MI)]
    blind = mi[mi.blind]
    require(blind.fatal.eq(blind.AESDTH.eq("Y")).all(), "Discordant death flag")
    require(
        blind.loc[blind.fatal, "on_or_before_death"].all(), "Unconfirmed fatal record"
    )
    other = a[a.AEOUT.eq("FATAL") & ~a.AEDECOD.isin(MI)]
    result = summarize(p, mi)
    alternate = summarize(p, mi[mi.AELLT.ne("Old myocardial infarction")])
    for row in result["windows"].values():
        row["per_100k_person_years"] = [
            round(365.25 * 100000 * n / d, 2) if d else None
            for n, d in zip(row["people"], row["person_days"], strict=True)
        ]
    checks = {
        "all_ae_rows": len(a),
        "all_mi_rows": int(a.AEDECOD.isin(MI).sum()),
        "word_search": check_words(a),
        "cohort_mi_rows": pair(mi),
        "missing_or_partial_onset": pair(mi, mi.when.isna()),
        "before_first_dose": pair(mi, mi.day.lt(0)),
        "dose_day": same_day(mi),
        "after_blind": pair(mi, mi.day.gt(mi.stop)),
        "after_unblinding": pair(mi, mi.when.ge(mi.UNBLNDDT)),
        "after_blind_fatal": pair(mi, mi.day.gt(mi.stop) & mi.fatal),
        "matching_s1_search_rows": {"adae": confirm(broad, ad)},
        **fda_check(s, ad, broad),
    }
    for k in ["ae-supp", "adae-supp"]:
        checks["matching_s1_search_rows"][k] = confirm(
            broad, read_diaries(dirs, k, shared, meta[k])
        )
    return {
        **result,
        **additional_windows(p, mi),
        "trial": "C4591001",
        "cutoff": "2021-03-13",
        "order": ["BNT162b2", "Placebo"],
        "subtypes": {
            "STEMI": people(blind[blind.AELLT.str.startswith("ST")]),
            "NSTEMI": people(blind[blind.AELLT.str.startswith("Non ST")]),
            "other_acute": people(
                blind[
                    blind.term.eq(ACUTE) & ~blind.AELLT.str.startswith(("ST", "Non ST"))
                ]
            ),
            "generic": people(
                blind[
                    blind.term.eq(GENERIC)
                    & ~blind.AELLT.eq("Old myocardial infarction")
                ]
            ),
            "old": people(blind[blind.AELLT.eq("Old myocardial infarction")]),
        },
        "deaths": {
            "all": pair(p, p.died),
            "among_mi": people(blind[blind.on_or_before_death]),
            "fatal_mi": people(blind[blind.fatal]),
            "other_fatal_ae": people(
                blind[
                    blind.on_or_before_death
                    & ~blind.fatal
                    & blind[KEY].isin(other[KEY])
                ]
            ),
        },
        "sensitivity": {
            "wording": alternate,
            "exclude_old": people(blind[~blind.AELLT.eq("Old myocardial infarction")]),
            "serious_only": people(blind[blind.serious]),
            "acute_pt_only": people(blind[blind.term.eq(ACUTE)]),
        },
        "sponsor_search": sponsor_search(p, broad, ad),
        "verification": checks,
        "methods": METHODS,
        "findings": FINDINGS,
        "sha256": {k: v["sha256"] for k, v in meta.items()},
        "sources": [
            {
                "title": "Pfizer C4591001 S1 " + k.upper().replace("S1", "ADSL"),
                "url": BOX + v["reference"],
            }
            for k, v in meta.items()
        ]
        + SOURCES,
    }


METHODS = [
    "C4591001 S1, first phase 2/3 enrollment with a recorded first injection. Assigned group from TRT01P. Use the complete raw AE onset date from dose 1 through each person's BDCSRDT inclusive. The March 13, 2021 cutoff precedes the March 25 data snapshot. No day-zero time adjustments were needed.",
    "Count preferred terms Acute myocardial infarction (10000891) and Myocardial infarction (10028596). Inspect lower-level terms for STEMI, NSTEMI and old infarction. Separately scan AE reports, lower-level labels and preferred terms for MI, AMI, STEMI, NSTEMI, heart attack and infarction wording. These identify reports, without clinical adjudication of a new infarction.",
    "Serious uses AESER=Y and fatal uses AEOUT=FATAL, checked against AESDTH and the blinded death date. Among MI counts people who died on or after the recorded onset while blinded. A later death may have another cause.",
    "Count people once in each cumulative window. Person-days include the first recorded MI or end of blinded observation, whichever comes first. Rates scale first reports by 36,525,000 divided by person-days. Through counts people still in blinded follow-up on the window's last day. Neither the calendar cutoff nor follow-up proves complete detection of all infarctions.",
    "Last-dose intervals reset on the date of dose 2. They describe reports by timing. The second-dose group was selected after assignment. Sparse events and incomplete follow-up limit interpretation.",
    "The 0–27 day window after either dose is the union of the two blinded intervals. Count each person once. Check blinded and study end dates against death and discontinuation. In S1, observation after BDCSRDT starts on the day of unblinding and ends on STCSRDT.",
    "Post-unblinding and full-release counts retain original assignment. Classify crossover with a recorded BNT162b2 VAX201 date on or before onset. The 28-day crossover check includes either active crossover dose. After crossover the original arms no longer represent separate vaccine and placebo exposures.",
    "For FDA table 44 use SAF1FL=Y, age groups 16–55 and above 55, administered group, cardiac disorders in ADAE, and vaccination or follow-up phases 1 and 2. Compare each age and combined row to the printed table. Check serious counts against Pfizer clinical safety summary table 18.",
    "Pfizer's broader search also includes acute coronary syndrome and coronary artery occlusion. These additional diagnoses are not confirmed infarctions. Link participant and event sequence across the four S1 files and compare term, onset, end date, outcome and seriousness. These copies are part of the same submission.",
]
FINDINGS = [
    "Serious infarction reports affected 10 participants in each arm. The two additional placebo reports were coded non-serious. One was labelled an old infarction. Excluding that record leaves 10 versus 11.",
    "Two placebo infarction reports had fatal outcomes. Another placebo participant with an infarction died with a different fatal event. Six infarction reports began after unblinding and are outside the blinded comparison.",
    "Within 28 days of either blinded dose, three vaccine and four placebo participants had a coded infarction. After unblinding there were four versus two more. Both originally assigned placebo events followed crossover to BNT162b2.",
    "Pfizer's broader search reproduced 11 versus 17 records in 11 versus 15 participants. Its summary says all vaccine-group events resolved. One vaccine record was still coded recovering or resolving with no end date in all four S1 files. A later resolution is possible. One placebo record was resolved with sequelae.",
    "FDA table 44 labels its vaccine columns BNT162b1, while its filter specifies BNT162b2. The BNT162b2 denominator and the reconstructed counts match the printed cells.",
]
SOURCES = [
    {
        "title": "FDA clinical review · table 44 and filters, pp. 104–105",
        "url": "https://www.fda.gov/media/152256/download#page=104",
    },
    {
        "title": "FDA clinical review · deaths, pp. 71–72",
        "url": "https://www.fda.gov/media/152256/download#page=71",
    },
    {
        "title": "Pfizer clinical safety summary · broader search and outcomes, p. 284",
        "url": "https://phmpt.org/wp-content/uploads/2021/12/STN-125742_0_0-Section-2.7.4-summary-clin-safety.pdf#page=284",
    },
    {
        "title": "Pfizer clinical safety summary · serious events, table 18, pp. 229–230",
        "url": "https://phmpt.org/wp-content/uploads/2021/12/STN-125742_0_0-Section-2.7.4-summary-clin-safety.pdf#page=229",
    },
]

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    print(json.dumps(audit(cli.parse_args().root), indent=2, ensure_ascii=False))
