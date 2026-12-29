"""Rebuild Pfizer S1 diary, summary and separate AE counts. Only aggregates leave this script."""

import argparse
import json
from pathlib import Path

import pandas as pd

from scripts.pfizer_assessments import DOSE, MISSED, TERMS, read_diaries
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
    values,
)

# Conservative symptom crosswalk. A coded AE does not prove a specific diary response.
MAP = {
    "PAIN AT INJECTION SITE": "Injection site pain",
    "REDNESS": "Injection site erythema",
    "SWELLING": "Injection site swelling",
    "HEADACHE": "Headache",
    "FATIGUE": "Fatigue",
    "CHILLS": "Chills",
    "JOINT PAIN": "Arthralgia",
    "MUSCLE PAIN": "Myalgia",
    "DIARRHEA": "Diarrhoea",
    "VOMITING": "Vomiting",
    "FEVER": "Pyrexia",
}
LOCAL = ["PAIN AT INJECTION SITE", "REDNESS", "SWELLING"]
SYSTEMIC = [k for k in MAP if k not in LOCAL]
ENDPOINTS = {
    "Any reaction": list(MAP),
    "Local": LOCAL,
    "Systemic": SYSTEMIC,
    **{v: [k] for k, v in MAP.items()},
}
BANDS = ["12–15", "16–39", "40–55", "56–64", "65+"]
SOURCES = [
    {
        "title": "FDA vaccine dataset guidance · flat model, pp. 2–3",
        "url": "https://www.fda.gov/media/112581/download#page=5",
    },
    {
        "title": "Pfizer C4591001 · SDTM reviewer guide §3.4.2",
        "url": "https://phmpt.org/wp-content/uploads/2022/05/125742_S1_M5_c4591001-S-csdrg.pdf#page=21",
    },
    {
        "title": "Pfizer case report form · Symptom Resolved Dates",
        "url": "https://phmpt.org/wp-content/uploads/2022/05/125742_S1_M5_c4591001-S-acrf.pdf#page=102",
    },
    {
        "title": "Six-month analysis plan · §6.1.1",
        "url": "https://phmpt.org/wp-content/uploads/2022/07/125742_S1_M5_5351_c4591001-interim-mth6-sap.pdf#page=48",
    },
    {
        "title": "Inha University Hospital · seven-day diary survey, Tables 1–2",
        "url": "https://eymj.org/DOIx.php?id=10.3349/ymj.2021.62.12.1162",
    },
]
INHA = {
    "vaccinated": [2498, 2493],
    "responses": [1876, 1840],
    "reports": {
        "Injection site pain": [1592, 1664],
        "Injection site swelling": [309, 653],
        "Injection site erythema": [264, 587],
        "Fatigue": [991, 1417],
        "Myalgia": [920, 1400],
        "Headache": [538, 1090],
        "Chills": [313, 994],
        "Pyrexia": [18, 454],
    },
    "fever_grade_counts": [[12, 5, 1, 0], [332, 96, 25, 1]],
    "note": "Incheon, Korea, March–April 2021. Hospital staff aged 20–65, 76.6% women. Response required at least one reported day. Five fewer recipients at dose two. No placebo. Counts checked against Tables 1 and 2. Table 2 fever starts at 38 C. Grade counts support 454/1,840 after dose two. The discussion gives 16.0% without reconciling the two figures.",
}


def metadata():
    files = {x["id"]: x for x in json.loads((ROOT / "files.json").read_text())}
    face = next(
        t
        for t in json.loads((ROOT / "inventory.json").read_text())
        if t["reference"] == "2199083898702"
    )
    refs = {k: v for k, v in manifest().items() if k in ["s1", "ae", "dv", "suppdv"]}
    refs.update({k: files["pfizer-" + k] for k in ("ce", "vs")})
    refs["face"] = {**face, "sha256": files[face["id"]]["sha256"]}
    return refs


def participants(dirs):
    p = unique_index(
        read(
            dirs,
            "s1",
            "TRT01P VAX101DT VAX102DT VAX101TM VAX102TM BDCSRDT REACTOFL PHASE RAND1FL AGE SEX SITEID",
        )
    )
    p = p[p.PHASE.ne("Phase 1") & p.RAND1FL.eq("Y") & p.VAX101DT.notna()].copy()
    p["vac"] = p.TRT01P.str.startswith("BNT162b2")
    require(
        (p.vac | p.TRT01P.eq("Placebo")).all() and p.BDCSRDT.ge(p.VAX101DT).all(),
        "Assignments",
    )
    require(
        (p.VAX102DT - p.VAX101DT)[p.REACTOFL.eq("Y")].dropna().min() >= 7,
        "Overlapping dose weeks",
    )
    return p


def summaries(dirs, meta, p):
    ce = read_diaries(
        dirs, "ce", "CETERM CECAT CERFTDTC CESTAT CEREASND CEOCCUR", meta["ce"]
    )
    ce = ce[ce.CECAT.eq("REACTOGENICITY") & ce[KEY].isin(p.index)].copy()
    ce["ref"] = dates(ce.CERFTDTC)
    ce = ce[ce.ref.between(ce[KEY].map(p.VAX101DT), ce[KEY].map(p.BDCSRDT))].copy()
    ce["unknown"] = ce.CESTAT.eq("NOT DONE")
    require(
        ce.unknown.eq(ce.CEREASND.eq(MISSED)).all()
        and ce.unknown.eq(~ce.CEOCCUR.isin(["Y", "N"])).all(),
        "Summary response changed",
    )
    ce["positive"] = ce.CEOCCUR.eq("Y")
    yes = ce.pivot(index=DOSE, columns="CETERM", values="positive")
    require(set(yes) == set(MAP) and yes.notna().all().all(), "Weekly symptom set")
    q = (
        ce.groupby(DOSE)
        .unknown.sum()
        .to_frame()
        .join(p, on=KEY, validate="many_to_one")
    )
    q["ref_day"] = q.index.get_level_values("ref")
    require(
        q.unknown.isin([0, 11]).all()
        and (q.ref_day.eq(q.VAX101DT) | q.ref_day.eq(q.VAX102DT)).all(),
        "Incomplete or misaligned summary",
    )
    require(
        set(q.index.get_level_values(KEY)) == set(p.index[p.REACTOFL.eq("Y")]),
        "Monitored participants",
    )
    q["dose"] = 1 + q.ref_day.eq(q.VAX102DT).astype(int)
    q["age_band"] = pd.cut(q.AGE, [11, 15, 39, 55, 64, 130], labels=BANDS)
    require(
        q.age_band.notna().all() and q.SEX.isin(["M", "F"]).all(),
        "Demographic coverage",
    )
    return q, yes


def daily(dirs, meta, p, q, yes):
    fa = read_diaries(
        dirs,
        "face",
        "FASTAT FAREASND FATESTCD FAOBJ FACAT FATPTNUM FARFTDTC FADTC FAEVAL FAORRES",
        meta["face"],
    )
    fa = fa[fa.FACAT.eq("REACTOGENICITY") & fa[KEY].isin(p.index)].copy()
    fa["ref"] = dates(fa.FARFTDTC)
    fa["when"] = dates(fa.FADTC)
    med = fa[
        fa.FATESTCD.eq("MEDTFVPN") & fa.FAEVAL.eq("INVESTIGATOR") & fa.FAORRES.eq("N")
    ]
    q["medication_no"] = med.groupby(DOSE).when.min()
    d = fa[fa.FATESTCD.eq("OCCUR") & ~fa.FAOBJ.str.startswith("HOSPITALIZED")].copy()
    require(d.when.notna().all() and d.FATPTNUM.between(1, 7).all(), "Day index")
    d = d[d.when.le(d[KEY].map(p.BDCSRDT))].copy()
    d["absent"] = d.FASTAT.eq("NOT DONE") & d.FAREASND.eq(MISSED)
    d["known"] = d.FAORRES.isin(["Y", "N"])
    d["positive"] = d.FAORRES.eq("Y")
    require(
        set(d.FAOBJ) == set(MAP) - {"FEVER"}
        and not d.duplicated([*DOSE, "FATPTNUM", "FAOBJ"]).any(),
        "Daily symptom keys",
    )
    days = d.groupby([*DOSE, "FATPTNUM"]).agg(
        n=("known", "size"), empty=("absent", "sum")
    )
    require(days.n.eq(10).all() and days["empty"].isin([0, 10]).all(), "Daily status")
    counts = d.groupby(DOSE).agg(answered=("known", "sum"), skipped=("absent", "sum"))
    require(counts.index.equals(q.index), "Diary join")
    q["answered"] = counts.answered
    q["empty"] = counts.skipped.eq(70)
    q["missed_day"] = counts.skipped.ge(10)
    q["seven_scheduled"] = (
        counts.index.to_series().map(days.groupby(level=[0, 1]).size()).eq(7)
    )
    q["one_day_reported"] = counts.answered.ge(10)
    direct = d.groupby([*DOSE, "FAOBJ"]).positive.any().unstack()
    del d, fa
    v = read_diaries(
        dirs,
        "vs",
        "VSCAT VSTESTCD VSTPTNUM VSDTC VSRFTDTC VSSTRESN VSSTAT VSREASND VSSTRESU",
        meta["vs"],
    )
    v = v[
        v.VSCAT.eq("REACTOGENICITY") & v.VSTESTCD.eq("TEMP") & v[KEY].isin(p.index)
    ].copy()
    v["ref"] = dates(v.VSRFTDTC)
    v["when"] = dates(v.VSDTC)
    require(
        v.when.notna().all()
        and v.VSTPTNUM.between(1, 7).all()
        and v.loc[v.VSSTRESN.notna(), "VSSTRESU"].eq("C").all(),
        "Temperature date or units",
    )
    v = v[v.when.le(v[KEY].map(p.BDCSRDT))].copy()
    require(not v.duplicated([*DOSE, "VSTPTNUM"]).any(), "Duplicate temperature")
    v["absent"] = v.VSSTAT.eq("NOT DONE") & v.VSREASND.eq(MISSED)
    temps = v.groupby(DOSE).VSSTRESN
    direct["FEVER"] = temps.max().ge(38)
    q["temperatures"] = temps.count()
    q["known"] = q.answered.gt(0) | q.temperatures.gt(0)
    q["complete"] = q.answered.eq(70) & q.temperatures.eq(7)
    q["negative"] = q["empty"] & q.unknown.eq(0)
    q["partial_gap"] = q.seven_scheduled & q.missed_day & q.one_day_reported
    q["all_no"] = ~yes.any(axis=1) & q.unknown.eq(0)
    require(
        q.temperatures.notna().all()
        and q.known.eq(q.unknown.eq(0) & ~q.negative).all(),
        "Unexpected missing states",
    )
    require(
        v.groupby(DOSE).absent.sum().loc[q["empty"]].eq(7).all()
        and not yes.loc[~q.known].any().any(),
        "Check empty weeks",
    )
    require((~direct | yes).all().all(), "Daily positives lost in weekly summary")
    require(
        q.medication_no[q["empty"]]
        .dropna()
        .gt(q.ref_day[q["empty"] & q.medication_no.notna()] + 6)
        .all(),
        "Medication timing",
    )
    return direct


def deviations(dirs, q):
    dv = read(dirs, "dv", "DVTERM DVSEQ DVSTDTC")
    dv = dv[dv.DVTERM.isin(TERMS["diary"])].copy()
    dv["ref"] = dates(dv.DVSTDTC)
    q["deviation"] = q.index.isin(pd.MultiIndex.from_frame(dv[DOSE]))
    extra = read(dirs, "suppdv", "IDVARVAL QNAM QVAL")
    extra["DVSEQ"] = pd.to_numeric(extra.IDVARVAL, errors="coerce")
    flags = dv[dv.set_index(DOSE).index.isin(q.index[q["empty"]])]
    reasons = extra.merge(flags, on=[KEY, "DVSEQ"], validate="many_to_one")
    require(
        set(reasons.QNAM) == {"ACTSITE", "CAPE", "DESGTOR", "SOURCE"}
        and reasons.loc[reasons.QNAM.eq("CAPE"), "QVAL"].eq("NO").sum() == len(flags),
        "Check deviation qualifiers",
    )
    return len(flags)


def adverse(dirs, p, q):
    """Use a separate AE source, without equating its codes to diary responses."""
    ae = read(dirs, "ae", "AESTDTC AEDECOD AECAT AESER AEREL AETOXGR")
    ae = ae[ae.AECAT.eq("ADVERSE EVENT") & ae[KEY].isin(p.index)].copy()
    ae["day"] = dates(ae.AESTDTC)
    timestamp = pd.to_datetime(ae.AESTDTC, format="%Y-%m-%dT%H:%M", errors="coerce")
    ae["seconds"] = timestamp.dt.hour * 3600 + timestamp.dt.minute * 60
    ae["serious"] = ae.AESER.eq("Y")
    ae["severe"] = ae.AETOXGR.isin(["3", "4", "5"])
    ae["related"] = ae.AEREL.eq("RELATED")
    ae["match"] = ae.AEDECOD.isin(MAP.values())
    ae["local"] = ae.AEDECOD.isin([MAP[k] for k in LOCAL])
    ae["systemic"] = ae.AEDECOD.isin([MAP[k] for k in SYSTEMIC])
    ae["ordinary"] = True
    week = []
    all_doses = []
    for dose in [1, 2]:
        field = f"VAX10{dose}"
        group = p.loc[p[field + "DT"].le(p.BDCSRDT)].copy()
        group["ref"] = group[field + "DT"]
        group["time"] = group[field + "TM"]
        events = ae.join(
            group[["ref", "time", "BDCSRDT"]],
            on=KEY,
            how="inner",
            validate="many_to_one",
        )
        events = events[
            events.day.between(events.ref, events.ref + 6)
            & events.day.le(events.BDCSRDT)
        ].copy()
        same = events.day.eq(events.ref)
        events["earlier"] = same & events.seconds.lt(events.time)
        events["unresolved"] = same & (events.seconds.isna() | events.time.isna())
        events["same"] = same
        week.append(events)
        all_doses.append(
            {
                "dose": dose,
                "n": pair(group),
                "any": pair(group, group.index.isin(events[KEY])),
                "serious": pair(
                    group, group.index.isin(events.loc[events.serious, KEY])
                ),
                "known_prior_removed": pair(
                    group, group.index.isin(events.loc[~events.earlier, KEY])
                ),
                "short": pair(group, group.BDCSRDT.lt(group.ref + 6)),
            }
        )
    log = pd.concat(week, ignore_index=True)
    by_dose = log.groupby(DOSE)
    q["rows"] = by_dose.size().reindex(q.index, fill_value=0)
    for col in [
        "ordinary",
        "match",
        "local",
        "systemic",
        "serious",
        "severe",
        "related",
    ]:
        q["ae_" + col] = by_dose[col].any().reindex(q.index, fill_value=False)
    subset = log[log.set_index(DOSE).index.isin(q.index[q.negative])].copy()
    subset["vac"] = subset[KEY].map(p.vac)
    matches = (
        log[log.match]
        .groupby([*DOSE, "AEDECOD"])
        .size()
        .unstack()
        .reindex(index=q.index, columns=list(MAP.values()))
        .gt(0)
    )
    matches = matches.rename(columns={v: k for k, v in MAP.items()})
    return matches, {
        "all_dosed": all_doses,
        "overlapping_windows": int((p.VAX102DT - p.VAX101DT).lt(7).sum()),
        "undated_rows_monitored": int(
            ae[ae[KEY].isin(q.index.get_level_values(KEY))].day.isna().sum()
        ),
        "summary_negative_rows": pair(subset),
        "participants_with_ae": subset[KEY].nunique(),
        "serious_terms": sorted(subset.loc[subset.serious, "AEDECOD"].tolist()),
        "day_zero": int(subset.same.sum()),
        "known_earlier": int(subset.earlier.sum()),
        "order_unknown": int(subset.unresolved.sum()),
        "terms": {v: int(subset.AEDECOD.eq(v).sum()) for v in MAP.values()},
        "serious": pair(subset, subset.serious),
        "serious_related": int((subset.serious & subset.related).sum()),
        "grade_3_plus": pair(subset, subset.severe),
        "related": pair(subset, subset.related),
    }


def rates(z, yes, direct, matches):
    out = {}
    for name, terms in ENDPOINTS.items():
        reported = yes[terms].any(axis=1)
        raw = direct[terms].any(axis=1)
        cross = matches[terms].any(axis=1)
        out[name] = {
            "yes": pair(z, reported),
            "raw": pair(z, raw),
            "complete": pair(z, reported & z.complete),
            "ae_in_negative": pair(z, cross & z.negative),
            "ae_in_unknown": pair(z, cross & ~z.known),
            "incomplete_no": pair(z, ~z.complete & ~reported),
        }
    return out


def describe(z):
    ids = z.reset_index()
    return {
        "n": pair(z),
        "empty": pair(z, z["empty"]),
        "negative": pair(z, z.negative),
        "not_done": pair(z, z["empty"] & ~z.negative),
        "people": pair(ids[ids.negative].drop_duplicates(KEY)),
        "known": pair(z, z.known),
        "complete": pair(z, z.complete),
        "ae_in_negative": pair(z, z.negative & z.ae_ordinary),
        "matched_in_negative": pair(z, z.negative & z.ae_match),
        "ae_known": pair(z, z.known & z.ae_ordinary),
        "ae_all": pair(z, z.ae_ordinary),
        "ae_not_done": pair(z, z["empty"] & ~z.negative & z.ae_ordinary),
    }


def compile_rows(q, yes, direct, matches):
    rows = []
    for dose in (0, 1, 2):
        z = q if not dose else q[q.dose.eq(dose)]
        for band in ["All", *BANDS]:
            h = z if band == "All" else z[z.age_band.eq(band)]
            for sex in ["All", "F", "M"]:
                s = h if sex == "All" else h[h.SEX.eq(sex)]
                rows.append(
                    dict(
                        dose=dose,
                        age=band,
                        sex=sex,
                        **describe(s),
                        outcomes=rates(
                            s,
                            yes.loc[s.index],
                            direct.loc[s.index],
                            matches.loc[s.index],
                        ),
                    )
                )
    return rows


def results(dirs, p, q, yes, direct, meta):
    flags = deviations(dirs, q)
    matches, log = adverse(dirs, p, q)
    rows = compile_rows(q, yes, direct, matches)
    detail = {}
    for name, index in [
        ("negative", q.negative),
        ("not_done", q["empty"] & ~q.negative),
    ]:
        s = q[index]
        detail[name] = {
            "n": pair(s),
            "sites": s.SITEID.nunique(),
            "medication_no": pair(s, s.medication_no.notna()),
            "deviation": pair(s, s.deviation),
            "related": pair(s, s.ae_related),
            "serious": pair(s, s.ae_serious),
            "grade_3_plus": pair(s, s.ae_severe),
            "ae_rows": values(s, s.rows),
        }
    summary = {
        "n": len(q),
        "people": q.index.get_level_values(KEY).nunique(),
        "sites": q.SITEID.nunique(),
        "deviation_rows": flags,
        "empty_weeks": int(q["empty"].sum()),
        "empty_people": q[q["empty"]].index.get_level_values(KEY).nunique(),
        "short_empty": int((~q["empty"] & ~q.known).sum()),
        "weekly_only": int((yes & ~direct).sum().sum()),
        "daily_only": int((direct & ~yes).sum().sum()),
        "negative_people": sum(rows[0]["people"]),
        "partial_with_gap": pair(q, q.partial_gap),
        "partial_all_negative": pair(q, q.partial_gap & q.all_no),
        "no_later_medication_no": pair(q, q.negative & q.medication_no.isna()),
    }
    return {
        "order": ["BNT162b2", "Placebo"],
        "summary": summary,
        "detail": detail,
        "log": log,
        "rows": rows,
        "korea": INHA,
        "methods": METHODS,
        "sources": SOURCES
        + [
            {
                "title": "Pfizer C4591001 S1 · " + v["domain"],
                "url": BOX + v["reference"],
            }
            for v in meta.values()
        ],
        "sha256": {k: v["sha256"] for k, v in meta.items()},
    }


METHODS = [
    "C4591001 phase 2/3 first enrollment with dose 1, by planned arm. Use ADSL AGE, SEX and each dose date through BDCSRDT. Dose 0 in the export pools dose weeks. The people counts deduplicate participants. A person can contribute twice to weekly counts.",
    "Ten scheduled FACE symptoms and temperature in VS over seven nominal days. Clinical Events (CE) summarizes 11 symptoms. Empty requires all 70 symptom and seven temperature checks explicitly uncompleted. Negative requires all 11 CE answers no. Known requires some daily symptom or temperature information. Complete requires 77 responses. Three shorter windows lack any observed entry.",
    "Count any positive CE for a reaction group once per dose. Raw uses daily OCCUR responses and scheduled temperature at least 38 C. A scheduled day can be entered late. Weekly summaries may use additional sources. Excluding empty negatives and remaining unknowns here differs from reproducing a prespecified safety analysis.",
    "For an informative missingness sensitivity, the minimum assumes no more reactions. The maximum adds all incomplete or absent weeks without an observed reaction. This is a stress test, not a probability. Complete-week selection can itself be biased.",
    "Ordinary AEs use the separate AE file, category ADVERSE EVENT, by dated onset on calendar days 0 to 6 through blinded end. Each dose window counts once for rates, regardless of multiple entries. Omit undated onsets, medication errors and the separate REACTOGENICITY category. Retain all day-zero times in the main counts. One non-diary participant has a six-day dose interval. The all-dosed results use distinct denominators for each dose. The known-prior sensitivity drops documented earlier times.",
    "Partial with gap requires seven scheduled symptom days, at least one explicitly missed day and at least ten answered symptom items. All negative requires all 11 summary items marked no.",
    "AE cross-checks use 11 exact MedDRA terms listed in MAP. Pyrexia need not meet a measured fever threshold. An AE term can resemble a solicited response without proving the participant would have given that answer. Reporting channels and ascertainment differ. Never interpret a recorded event as evidence that the vaccine caused it.",
    "Review why the weekly value and the analysis status differ using the companion derivation report. A later investigator medication response is a correlate. The deviation qualifiers provide no individual reason for the missed week.",
]


def audit(root):
    dirs = [root, root / "pfizer-day0", root / "trial-integrity-20261229"]
    meta = metadata()
    p = participants(dirs)
    q, yes = summaries(dirs, meta, p)
    direct = daily(dirs, meta, p, q, yes)
    return results(dirs, p, q, yes, direct, meta)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    print(json.dumps(audit(cli.parse_args().root), ensure_ascii=False, indent=2))
