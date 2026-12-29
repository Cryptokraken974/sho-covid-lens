"""Rebuild blinded Pfizer C4591001 aggregates from private S1 XPT files.

python -m scripts.pfizer_assessments RESTRICTED > data/trial-integrity/pfizer_assessments.json
Inputs use pfizer-KEY.xpt or pfizer-KEY.xpt.zst, never public participant records.
"""

import argparse
import hashlib
import io
import json
from pathlib import Path

import pandas as pd
import pyreadstat

from scripts.pfizer_day0 import (
    BOX,
    KEY,
    ROOT,
    dates,
    manifest,
    pair,
    read,
    require,
    source,
    unique_index,
    values,
)

TERMS = {
    "diary": [
        "Vaccination diary not completed at all during required 7-day post vaccination period."
    ],
    "acute": [
        "Assessment of acute reaction for protocol specified timeframe after study intervention administration not performed at the vaccination visits."
    ],
    "swab": [
        "Nasal swab not collected by site staff prior to vaccination.",
        "Nasal swab not collected for the visit where it is required",
    ],
    "serology": [
        "Serology sample not collected",
        "Serology sample not collected at the convalescent visit.",
    ],
    "illness_visit": [
        "Potential COVID-19 illness visit not done when required per protocol."
    ],
}
DOSE = [KEY, "ref"]
MISSED = "SUBJECT DID NOT COMPLETE ELECTRONIC DIARY"


def read_diaries(dirs, key, fields, meta):
    path = next(
        (
            d / f"pfizer-{key}.{ext}"
            for d in dirs
            for ext in ["xpt", "xpt.zst"]
            if (d / f"pfizer-{key}.{ext}").is_file()
        ),
        None,
    )
    require(
        path is not None and not path.stat().st_mode & 0o077,
        f"Missing or shared input {key}",
    )
    with source(path) as src:
        body = src.read()
    require(
        len(body) == meta["bytes"]
        and hashlib.sha256(body).hexdigest() == meta["sha256"],
        "Unexpected diary release",
    )
    frame, _ = pyreadstat.read_xport(
        io.BytesIO(body),
        usecols=[KEY, *fields.split()],
        encoding="LATIN1",
        disable_datetime_conversion=True,
    )
    return frame


def summarize(p, events, *, clock=False):
    """Deduplicate by person. 'when' is a dated observation, never a reporting timestamp."""
    first = events.groupby(KEY).when.min().reindex(p.index)
    flag = first.notna()
    require(
        (~flag | first.between(p.VAX101DT, p.BDCSRDT)).all(),
        "Flag outside blinded observation",
    )
    gap = p.DTHDT - first
    result = {
        "people": pair(p, flag),
        "deaths": pair(p, flag & p.died),
        "others": pair(p, ~flag),
        "other_deaths": pair(p, ~flag & p.died),
        "same_day": pair(p, p.died & gap.eq(0)),
        "earlier": pair(p, p.died & gap.gt(0)),
        "earlier_28d": pair(p, p.died & gap.ge(28)),
    }
    if clock:
        total = p.BDCSRDT - p.VAX101DT + 1
        result["time"] = {}
        for lag in (1, 7, 28):
            after = (p.BDCSRDT - first - lag + 1).clip(lower=0).fillna(0)
            result["time"][str(lag)] = {
                "after_days": values(p, after),
                "after_deaths": pair(p, p.died & gap.ge(lag)),
                "remaining_days": values(p, total - after),
                "remaining_deaths": pair(p, p.died & ~gap.ge(lag)),
            }
    return result


def threshold(days, minimum, consecutive=False):
    """A threshold is reached on its final missed day, within the same dose."""
    missed = days[days.missing].sort_values([*DOSE, "FATPTNUM"])
    previous = missed.groupby(DOSE).FATPTNUM.shift(minimum - 1)
    reached = (
        missed.FATPTNUM.sub(previous).eq(minimum - 1)
        if consecutive
        else previous.notna()
    )
    return missed.loc[reached, [*DOSE, "when"]].drop_duplicates(DOSE)


def review_summary_sources(p, missed_ce, face, vs):
    """Check source domains for seven missed diary days. Later rows only explain documentation."""
    doses = missed_ce[[*DOSE, "sum"]].rename(columns={"sum": "not_done"})
    vs = vs.copy()
    vs["ref"] = dates(vs.VSRFTDTC)
    temps = vs[vs.VSCAT.eq("REACTOGENICITY") & vs.VSTESTCD.eq("TEMP")].merge(
        doses, on=DOSE, validate="many_to_one"
    )
    require(
        len(temps) == 7 * len(doses)
        and not temps.duplicated([*DOSE, "VSTPTNUM"]).any()
        and temps.VSTPTNUM.between(1, 7).all()
        and temps.VSSTAT.eq("NOT DONE").all()
        and temps.VSREASND.eq(MISSED).all()
        and temps.VSDRVFL.eq("Y").all()
        and dates(temps.VSDTC).eq(temps.ref + temps.VSTPTNUM - 1).all(),
        "Temperature diary status changed",
    )

    def unscheduled(rows, date):
        # Match by actual calendar day, even for an assessment missing a dose reference.
        joined = rows[[KEY, date]].merge(doses, on=KEY, how="inner")
        day = dates(joined[date])
        require(day.notna().all(), "Unresolved alternative assessment date")
        return len(
            joined[day.between(joined.ref, joined.ref + 6)][DOSE].drop_duplicates()
        )

    medications = face[
        face.FACAT.eq("REACTOGENICITY")
        & face.FATESTCD.eq("MEDTFVPN")
        & face.FAEVAL.eq("INVESTIGATOR")
        & face.FAORRES.eq("N")
    ].copy()
    medications["ref"] = dates(medications.FARFTDTC)
    followup = medications.merge(doses, on=DOSE, validate="many_to_one")
    followup["when"] = dates(followup.FADTC)
    require(
        followup.when.gt(followup.ref + 6).all(), "Expected later medication assessment"
    )
    first = followup.sort_values("when").drop_duplicates(DOSE)
    during = first.when.le(first[KEY].map(p.BDCSRDT))
    return {
        "seven_temperatures_missing": len(temps) // 7,
        "unplanned_symptom_in_week": unscheduled(
            face[face.FACAT.eq("REACTOGENICITY - UNPLANNED ASSESSMENT")], "FADTC"
        ),
        "unplanned_temperature_in_week": unscheduled(
            vs[vs.VSCAT.eq("REACTOGENICITY - UNPLANNED TEMPERATURE")], "VSDTC"
        ),
        "ce_negative_with_later_medication_no": int(first.not_done.eq(0).sum()),
        "ce_negative_with_medication_no_by_blind_end": int(
            (first.not_done.eq(0) & during).sum()
        ),
        "ce_not_done_with_later_medication_no": int(first.not_done.eq(11).sum()),
        "ce_not_done_with_medication_no_by_blind_end": int(
            (first.not_done.eq(11) & during).sum()
        ),
        "documentation": (
            "Pfizer's S1 define.xml assigns NOT DONE for an unassessed symptom. The reviewer guide allows eligible unplanned assessments but excludes those without diary data. It lists the two last-day symptom questions on form p. 102 as not submitted. No rule converting a missing week to 11 negative summaries was verified."
        ),
        "interpretation": (
            "For each dose with seven missed days, check planned temperature status in VS and dated unscheduled FACE and VS entries on dose days 0–6. Separately link later investigator responses of no to the fever/pain medication question (FACE MEDTFVPN) by participant and dose reference. These responses cluster with negative summaries but cannot establish absence of symptoms. Later documentation can extend past blinding and does not change the mortality analysis."
        ),
    }


def diaries(p, direct, ce, fa, vs):
    dv = direct[direct.code.eq("diary")]
    monitored = p[p.REACTOFL.eq("Y")]
    ce = ce[ce.CECAT.eq("REACTOGENICITY")].copy()
    ce["ref"] = dates(ce.CERFTDTC)
    ce = ce.join(p[["VAX101DT", "VAX102DT", "BDCSRDT"]], on=KEY, how="inner")
    require(
        (ce.ref.eq(ce.VAX101DT) | ce.ref.eq(ce.VAX102DT)).all(),
        "Reference date mismatch",
    )
    ce = ce[ce.ref.between(ce.VAX101DT, ce.BDCSRDT)].copy()
    ce["missing"] = ce.CESTAT.eq("NOT DONE")
    require(
        ce.missing.eq(ce.CEREASND.eq(MISSED)).all()
        and ce.missing.eq(~ce.CEOCCUR.isin(["Y", "N"])).all(),
        "CE status changed",
    )
    summary = ce.groupby(DOSE).missing.agg(["sum", "size"])
    require(
        summary["size"].eq(11).all() and summary["sum"].isin([0, 11]).all(),
        "Ambiguous CE status",
    )
    face = fa
    fa = fa[
        fa.FACAT.eq("REACTOGENICITY")
        & fa.FATESTCD.eq("OCCUR")
        & ~fa.FAOBJ.str.startswith("HOSPITALIZED")
    ].copy()
    fa["ref"] = dates(fa.FARFTDTC)
    fa["when"] = dates(fa.FADTC)
    fa["missing"] = fa.FASTAT.eq("NOT DONE") & fa.FAREASND.eq(MISSED)
    require(fa.FATPTNUM.between(1, 7).all() and fa.when.notna().all(), "Unresolved day")
    day_key = [*DOSE, "FATPTNUM"]
    require(
        fa.FAOBJ.nunique() == 10 and not fa.duplicated([*day_key, "FAOBJ"]).any(),
        "Unexpected symptom list",
    )
    days = (
        fa.groupby(day_key)
        .agg(
            n=("missing", "size"),
            nmiss=("missing", "sum"),
            when=("when", "max"),
            start=("when", "min"),
        )
        .reset_index()
    )
    days = days.join(p[["VAX101DT", "BDCSRDT"]], on=KEY, how="inner")
    days = days[days.ref.between(days.VAX101DT, days.BDCSRDT)].copy()
    require(
        days.n.eq(10).all()
        and days.nmiss.isin([0, 10]).all()
        and days.when.eq(days.start).all(),
        "Mixed symptom status",
    )
    days["missing"] = days.nmiss.eq(10)
    require(
        (~days.missing | days.when.eq(days.ref + days.FATPTNUM - 1)).all(),
        "Missing days misaligned",
    )
    require(
        days.groupby(DOSE).size().index.equals(summary.index)
        and set(days[KEY]) == set(monitored.index),
        "Unresolved diary denominator",
    )
    excluded = int((days.when > days.BDCSRDT).sum())
    days = days[days.when <= days.BDCSRDT]
    results = {"dv": summarize(monitored, dv)}
    for minimum in [1, 2, 3, 7]:
        results[str(minimum)] = summarize(
            monitored, threshold(days, minimum), clock=minimum in [2, 7]
        )
    consecutive = threshold(days, 2, True)
    results["consecutive_2"] = summarize(monitored, consecutive, clock=True)
    combined = pd.concat(
        [direct[direct.code.ne("diary")][[KEY, "when"]], consecutive[[KEY, "when"]]],
        ignore_index=True,
    )
    results["combined"] = summarize(monitored, combined, clock=True)
    dose_results = {}
    for i, field in enumerate(["VAX101DT", "VAX102DT"], 1):
        keys_for_dose = days.loc[days.ref.eq(days[KEY].map(p[field])), KEY]
        cohort = monitored[monitored.index.isin(keys_for_dose)].copy()
        cohort["VAX101DT"] = cohort[field]
        matched = consecutive[consecutive.ref.eq(consecutive[KEY].map(p[field]))]
        dose_results[str(i)] = summarize(cohort, matched)
    full = threshold(days, 7)
    raw_ce = ce.merge(full[DOSE], on=DOSE, validate="many_to_one")
    require(
        raw_ce.CEOCCUR.isin(["", "N"]).all(),
        "Positive summary with missed daily entries",
    )
    keys = dv[[KEY, "when"]].rename(columns={"when": "ref"}).drop_duplicates()
    match = keys.merge(full[DOSE], on=DOSE, how="outer", indicator=True)
    both = match[match._merge.eq("both")].merge(
        summary.reset_index(), on=DOSE, validate="one_to_one"
    )
    death = both[KEY].isin(monitored.index[monitored.died])
    missed_ce = full.merge(summary.reset_index(), on=DOSE, validate="one_to_one").join(
        p[["vac"]], on=KEY
    )
    require(len(missed_ce) == len(full), "Unmatched dose with seven missed days")
    return {
        "people": pair(monitored),
        "deaths": pair(monitored, monitored.died),
        "status_days": len(days),
        "post_blind_days_omitted": excluded,
        "doses": len(summary),
        "complete_seven_day_status": int(days.groupby(DOSE).size().eq(7).sum()),
        "thresholds": results,
        "consecutive_2_by_dose": dose_results,
        "person_days": values(monitored, monitored.BDCSRDT - monitored.VAX101DT + 1),
        "summary_sources": review_summary_sources(p, missed_ce, face, vs),
        "crosscheck": {
            "dv_rows": len(dv),
            "dv_distinct_dates": len(keys),
            "seven_missed_days": len(full),
            "seven_by_arm": pair(missed_ce),
            "seven_ce_negative_by_arm": pair(missed_ce, missed_ce["sum"].eq(0)),
            "seven_with_all_ce_negative": int(raw_ce.CEOCCUR.eq("N").sum() // 11),
            "seven_with_all_ce_not_done": int(raw_ce.missing.sum() // 11),
            "dv_outside_diary_subset": int((~keys[KEY].isin(monitored.index)).sum()),
            "both": len(both),
            "dv_only": int(match._merge.eq("left_only").sum()),
            "daily_only": int(match._merge.eq("right_only").sum()),
            "both_with_ce_not_done": int(both["sum"].eq(11).sum()),
            "both_with_all_ce_negative": int(both["sum"].eq(0).sum()),
            "decedents_with_both": int(both[death][KEY].nunique()),
            "decedents_with_both_and_all_ce_negative": int(
                both[death & both["sum"].eq(0)][KEY].nunique()
            ),
        },
    }


def audit(root):
    dirs = [root, root / "pfizer-day0", root / "trial-integrity-20261229"]
    meta = {k: v for k, v in manifest().items() if k in ["s1", "dv"]}
    files = {t["id"]: t for t in json.loads((ROOT / "files.json").read_text())}
    meta["ce"] = files["pfizer-ce"]
    face = next(
        t
        for t in json.loads((ROOT / "inventory.json").read_text())
        if t["reference"] == "2199083898702"
    )
    meta["face"] = {**face, "sha256": files[face["id"]]["sha256"]}
    p = unique_index(
        read(
            dirs, "s1", "TRT01P VAX101DT VAX102DT DTHDT BDCSRDT REACTOFL PHASE RAND1FL"
        )
    )
    p = p[p.PHASE.ne("Phase 1") & p.RAND1FL.eq("Y") & p.VAX101DT.notna()].copy()
    p["vac"] = p.TRT01P.str.startswith("BNT162b2")
    p["died"] = p.DTHDT.between(p.VAX101DT, p.BDCSRDT)
    require(
        p.BDCSRDT.ge(p.VAX101DT).all()
        and p.loc[p.died, "BDCSRDT"].eq(p.loc[p.died, "DTHDT"]).all(),
        "Invalid observation window",
    )
    dv = read(dirs, "dv", "DVTERM DVCAT DVSTDTC").join(
        p[["VAX101DT", "BDCSRDT"]], on=KEY, how="inner"
    )
    dv["when"] = dates(dv.DVSTDTC)
    require(dv.when.notna().all(), "Unresolved deviation dates")
    dv = dv[dv.when.between(dv.VAX101DT, dv.BDCSRDT)].copy()
    codes = {t: k for k, terms in TERMS.items() for t in terms}
    require(set(codes) <= set(dv.DVTERM), "Expected terms absent")
    dv["code"] = dv.DVTERM.map(codes)
    dv = dv[dv.code.notna()]
    require(dv.DVCAT.eq("Non-Important").all(), "Changed DV importance")
    direct = dv[dv.code.ne("illness_visit")]
    ce = read_diaries(dirs, "ce", "CECAT CERFTDTC CESTAT CEREASND CEOCCUR", meta["ce"])
    fa = read_diaries(
        dirs,
        "face",
        "FASTAT FAREASND FATESTCD FAOBJ FACAT FATPTNUM FARFTDTC FADTC FAEVAL FAORRES",
        meta["face"],
    )
    meta["vs"] = files["pfizer-vs"]
    vs = read_diaries(
        dirs,
        "vs",
        "VSCAT VSTESTCD VSSTAT VSREASND VSDRVFL VSRFTDTC VSTPTNUM VSDTC",
        meta["vs"],
    )
    return {
        "order": ["BNT162b2", "Placebo"],
        "people": pair(p),
        "deaths": pair(p, p.died),
        "person_days": values(p, p.BDCSRDT - p.VAX101DT + 1),
        "direct": summarize(p, direct, clock=True),
        "including_illness_visit": summarize(p, dv, clock=True),
        "by_type": {k: summarize(p, dv[dv.code.eq(k)]) for k in TERMS},
        "diary": diaries(p, direct, ce, fa, vs),
        "methods": METHODS,
        "sha256": {k: v["sha256"] for k, v in meta.items()},
        "sources": [
            {"title": "Pfizer C4591001 S1 " + v["domain"], "url": BOX + v["reference"]}
            for k, v in meta.items()
            if k != "vs"
        ]
        + [
            {
                "title": "FDA clinical review · solicited reactions, pp. 59–60",
                "url": "https://www.fda.gov/media/152256/download#page=59",
            },
            {
                "title": "C4591001 later protocol · diary procedures, pp. 113–114",
                "url": "https://cdn.clinicaltrials.gov/large-docs/28/NCT04368728/Prot_000.pdf#page=113",
            },
            {
                "title": "Pfizer C4591001 S1 VS · diary temperatures",
                "url": BOX + meta["vs"]["reference"],
            },
            {
                "title": "Pfizer C4591001 S1 define.xml · COM.CE.VSD.CESTAT and CEREASND",
                "url": BOX + "2199083603502",
            },
            {
                "title": "Pfizer S1 clinical study data reviewer guide · pp. 19, 21, 26, 29",
                "url": "https://phmpt.org/wp-content/uploads/2022/05/125742_S1_M5_c4591001-S-csdrg.pdf#page=21",
            },
            {
                "title": "Pfizer S1 annotated case report form · last diary day, p. 102",
                "url": "https://phmpt.org/wp-content/uploads/2022/05/125742_S1_M5_c4591001-S-acrf.pdf#page=102",
            },
        ],
    }


METHODS = [
    "C4591001 S1, phase 2/3 first enrollment (RAND1FL=Y) with a first injection date. Planned arm TRT01P. Count all deaths from VAX101DT through BDCSRDT inclusive. No delay after dose 1 or exclusion for efficacy eligibility.",
    "Direct includes six exact DVTERM values for a wholly missed vaccination diary, missed acute reaction assessment, two uncollected nasal swab terms and two uncollected serology terms. The broader sensitivity adds the required potential COVID-19 illness visit missed. See TERMS in the script. All seven terms are classified Non-Important in DV. No specific saliva or partial diary omission code was identified. Pfizer has no matching Moderna severity filter here.",
    "Count once per person per definition, using earliest in-window DVSTDTC. Types overlap. Same-day order is unknown. Dates can reference dose day rather than detection. The other group has no matching record and can include people never scheduled for an assessment.",
    "Time split at 1, 7 or 28 days after the earliest qualifying date. All prior days, including the qualifying date, and all never-flagged time remain in the comparison. Death ends observation. These are descriptive checks of timing and opportunity, subject to illness, selection and differential follow-up.",
    "Diary analysis uses REACTOFL=Y only. In FACE, use planned REACTOGENICITY OCCUR records for the ten core symptoms excluding hospitalization prompts. Count a missed day only when every one has FASTAT=NOT DONE with reason that the participant did not complete the electronic diary. This does not explain why. Omit dates after BDCSRDT. Thresholds count distinct FATPTNUM values within a dose, dated on the last required missing day. The consecutive variant requires adjacent days.",
    "For an analogue to P07.03 use two consecutive missing diary days in one dose, and to P07.04 use seven. Per-dose denominators require a dated daily status for that dose. Combined replaces the diary deviation in direct with the two-consecutive-day rule, restricting to monitored people. Acute assessment is only a proxy for P07.10, swabs for P07.06 and serology for P07.01. No direct analogue for saliva, timing metadata, low volume or the 28-day sampling series.",
    "Crosscheck counts distinct participant and reference date pairs, linking DVSTDTC to FARFTDTC and CERFTDTC. Compare seven explicit missed days with diary deviations, then inspect all 11 CE summaries for those with both. An all-negative CE summary can coexist with missing daily electronic entries. Verify derivation rules and alternative collection sources before interpreting this as clinical absence or an error. Dates can differ. The protocol link is a later edition for context only.",
    "Post-assignment groups differ across trials. Sparse deaths and exploratory definitions cannot establish a treatment effect, missing death assessments, deliberate omission or fraud.",
]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    print(json.dumps(audit(cli.parse_args().root), indent=2, ensure_ascii=False))
