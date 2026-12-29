"""Audit exposure time for the MI follow-up. Output aggregates only.

From research use python -m scripts.mi_followup PRIVATE_DIRECTORY.
"""

import argparse
import json
from math import comb
from pathlib import Path

import pandas as pd

from lens.trial_comparison import estimate
from scripts import moderna_mi as m
from scripts import pfizer_mi as f
from scripts.moderna_day0 import require


def pfizer(root):
    dirs = [root, root / "pfizer-day0", root / "trial-integrity-20261229"]
    s = f.unique_index(
        f.read(
            dirs,
            "s1",
            "AGE SEX TRT01AN TRT01A TRT01P VAX101DT VAX102DT VAX101TM VAX102TM BDCSRDT DTHDT AGEGR1N PHASEN SAF1FL RAND1FL UNBLNDDT VAX201DT VAX202DT VAX201 VAX202 EOSDCDT STCSRDT",
        )
    )
    p = f.population(s)
    a = f.read(
        dirs,
        "ae",
        "AESEQ AEDECOD AEOUT AESTDTC AEENDTC AESER AECAT AETERM AESDTH AELLT AEPTCD",
    )
    e = f.events(p, a)
    e = e[e.term.isin(f.MI)]
    f.additional_windows(p, e)
    return p, e


def moderna(root):
    p = m.participants(root)
    e = m.events(root, p)[0]
    ex = m.load(root, "ex", ["VISIT", "EXTRT", "EXSTDTC"])
    active = ex[
        ex.VISIT.str.contains("OL-")
        & ex.EXTRT.eq("mRNA-1273")
        & ex.USUBJID.isin(p.index)
    ].copy()
    active["given"] = m.iso(active.EXSTDTC)
    second = ex[ex.VISIT.eq("Visit 2 Day 29")].set_index("USUBJID").EXTRT
    p["second_product"] = second
    return p, e, active


WINDOWS = {
    "0": (0, 0),
    "1-6": (1, 6),
    "7-13": (7, 13),
    "14-20": (14, 20),
    "21-27": (21, 27),
    "28-55": (28, 55),
    "56+": (56, None),
}
TOTALS = {"7-27": (7, 27), "0-27": (0, 27), "all": (0, None)}


def intervals(start, end, mi):
    """Count calendar days through the first MI in this dose interval."""
    require(
        start.index.is_unique
        and start.index.equals(end.index)
        and start.notna().all()
        and end.ge(start).all(),
        "Check dose interval",
    )
    onset = mi.reindex(start.index)
    onset = onset.where(onset.between(start, end)) - start
    stop = end - start
    require(
        stop.mod(1).eq(0).all() and onset.dropna().mod(1).eq(0).all(), "Non-integer day"
    )
    last = stop.where(~onset.lt(stop), onset)
    out = {}
    for k, (lo, hi) in {**WINDOWS, **TOTALS}.items():
        days = last.clip(upper=hi) if hi is not None else last
        exposed = last.ge(lo)
        cases = onset.ge(lo) if hi is None else onset.between(lo, hi)
        out[k] = {
            "enter": int(exposed.sum()),
            "people": int(cases.sum()),
            "person_days": int((days - lo + 1).clip(lower=0).sum()),
        }
        if hi is not None:
            out[k]["followed_through_end"] = int(stop.ge(hi).sum())
    for key in ["people", "person_days"]:
        require(
            sum(out[k][key] for k in WINDOWS) == out["all"][key],
            "Interval total changed",
        )
    return out


def difference(rows):
    cases = [x["7-27"]["people"] for x in rows]
    n = [x["all"]["enter"] for x in rows]
    diff = estimate(cases, n)
    total = sum(cases)
    weights = [comb(n[0], x) * comb(n[1], total - x) for x in range(total + 1)]
    tail = sum(w for w in weights if w <= weights[cases[0]]) / sum(weights)
    return {
        "per_100k": [
            round(1e5 * diff[k], 3)
            for k in ("difference", "difference_low", "difference_high")
        ],
        "fisher_two_sided": round(tail, 5),
    }


def dose2(p, e):
    d = p[p.DOSE2DT.notna()].copy()
    require(
        d.second_product.isin(["mRNA-1273", "PLACEBO"]).all(), "Unknown second product"
    )
    d["assigned"] = d.TRT01P.eq("mRNA-1273")
    d["received"] = d.second_product.eq("mRNA-1273")
    onsets = e[e.blind].set_index("id").start

    def rows(mask):
        z = d.loc[mask]
        return intervals(
            pd.Series(0, index=z.index),
            (z.stop - z.DOSE2DT).dt.days,
            (onsets.reindex(z.index) - z.DOSE2DT).dt.days,
        )

    out = {}
    for label in ["assigned", "received"]:
        pair = [rows(d[label].eq(b)) for b in (True, False)]
        out[label] = dict(vaccine=pair[0], placebo=pair[1], **difference(pair))
    timing = (onsets.reindex(d.index) - d.DOSE2DT).dt.days
    out["selected_days"] = sorted(
        timing[timing.between(0, 27) & d.assigned].astype(int).tolist()
    )
    out["mismatches"] = [
        int((d.assigned.eq(b) & d.received.ne(b)).sum()) for b in (True, False)
    ]
    out["mismatch_cases"] = rows(d.assigned.ne(d.received))["7-27"]["people"]
    return out


def crossover(start, stop, first, second, mi):
    """Split original placebo follow-up at active injections. Also give
    totals since dose one, without resetting or summing nested windows.
    """
    require(
        start.index.equals(stop.index)
        and start.index.is_unique
        and start.notna().all()
        and stop.notna().all(),
        "Unblinding dates",
    )
    first = first.reindex(start.index)
    second = second.reindex(start.index)
    require(
        (first.isna() | first.le(stop)).all()
        and (second.isna() | (second.gt(first) & second.le(stop))).all(),
        "Check active doses",
    )
    crossed = first.dropna()
    next_dose = second.dropna()
    post = mi.reindex(start.index).dropna()
    require(
        post.ge(first.reindex(post.index)).all()
        and post.le(stop.reindex(post.index)).all(),
        "MI outside crossover",
    )
    require(mi.index.isin(start.index).all(), "Missing unblinding")
    before = (first.fillna(stop + 1) - start).clip(lower=0)
    one = intervals(crossed, (second - 1).fillna(stop).loc[crossed.index], post)
    at_risk = next_dose[~post.reindex(next_dose.index).lt(next_dose)]
    two = intervals(at_risk, stop.loc[at_risk.index], post)
    full = intervals(crossed, stop.loc[crossed.index], post)
    for k in ["people", "person_days"]:
        require(
            one["all"][k] + two["all"][k] == full["all"][k],
            "Duplicate exposure or recurrent MI needs review",
        )
    require(full["all"]["people"] == len(post), "MI count")
    after2 = post.ge(second.reindex(post.index))
    return {
        "elapsed_days": {
            "dose1": sorted(
                (post - first.reindex(post.index))[~after2].astype(int).tolist()
            ),
            "dose2": sorted(
                (post - second.reindex(post.index))[after2].astype(int).tolist()
            ),
            "since_first": sorted(
                (post - first.reindex(post.index)).astype(int).tolist()
            ),
        },
        "second_doses": len(next_dose),
        "unblinded": len(start),
        "unblinded_past_stop": int(start.gt(stop).sum()),
        "active_before_unblinding": int(first.lt(start).sum()),
        "before_days": int(before.sum()),
        "before_people": int(before.gt(0).sum()),
        "before_cases": len(mi) - len(post),
        "dose1": one,
        "dose2": two,
        "since_first": full,
    }


def mod_cross(p, e, x):
    subset = p[p.TRT01P.eq("Placebo") & p.UBLDDT.le(p.EXTDT)].copy()
    end = subset[["EXTDT", "EOSDT", "DTHDT"]].min(axis=1)
    require(
        (
            pd.to_datetime(subset.AP02EDT).fillna(subset.EXTDT).eq(end)
            | (subset.UBLDDT.gt(end) & subset.open_vaccine.isna())
        ).all(),
        "Part B censoring",
    )
    doses = x[x.USUBJID.isin(subset.index)].sort_values("given")
    order = doses.groupby("USUBJID").cumcount() + 1
    require(
        order.le(2).all() and doses.given.notna().all(), "Extra open-label injections"
    )
    first = doses[order.eq(1)].set_index("USUBJID").given
    second = doses[order.eq(2)].set_index("USUBJID").given
    require(
        first.eq(subset.open_vaccine.loc[first.index]).all()
        and second.eq(pd.to_datetime(subset.OLDOS2DT.loc[second.index])).all(),
        "Dose dates",
    )
    onsets = e[~e.blind & e.arm.eq("Placebo")].set_index("id").start
    require(onsets.index.is_unique and len(onsets) == 7, "Moderna later cases")

    def days(z):
        return (z - pd.Timestamp("2020-01-01")).dt.days

    out = crossover(
        days(subset.UBLDDT), days(end), days(first), days(second), days(onsets)
    )
    prev = subset.loc[first.index]
    flags = {
        "active_in_blinded_phase": prev["first"].eq("mRNA-1273")
        | prev.second_product.eq("mRNA-1273"),
        "first_active_at_later_visit": prev.TR02SDT.ne(first),
        "second_date_without_two_active_records": prev.OLDOS2DT.notna()
        & ~prev.index.isin(second.index),
        "active_precedes_unblinding": prev.UBLDDT.gt(first),
    }
    out["checks"] = {k: int(v.sum()) for k, v in flags.items()}
    issue = pd.DataFrame(flags).any(axis=1)
    out["any_check"] = int(issue.sum())
    out["cases_with_check"] = int(onsets.index.isin(prev.index[issue]).sum())
    return out


def pf_cross(p, e):
    z = p[~p.vac & p.UNBLNDDT.le(p.STCSRDT)].copy()
    active = z[z.VAX201.str.startswith("BNT162b2") & z.VAX201DT.le(z.STCSRDT)]
    later = active[active.VAX202.str.startswith("BNT162b2")]
    require(
        later.VAX202DT.notna().all() and len(later) == z.VAX202DT.notna().sum(),
        "Pfizer second crossover",
    )
    onsets = e[~e.blind & ~e.vac].set_index("id").when
    require(onsets.index.is_unique and len(onsets) == 2, "Pfizer later cases")
    out = crossover(z.UNBLNDDT, z.STCSRDT, active.VAX201DT, later.VAX202DT, onsets)
    safety = active.SAF1FL.eq("Y")
    older = active.AGEGR1N.isin([2, 5])
    out["safety_16_plus"] = int((safety & older).sum())
    out["safety_16_plus_cases"] = int(
        onsets.index.isin(active.index[safety & older]).sum()
    )
    out["outside_safety"] = int((~safety).sum())
    out["younger_in_safety"] = int((safety & ~older).sum())
    return out


def baseline(root, p, pf):
    """Independent subgroup denominators. History is coded at baseline, not inferred."""
    from scripts import moderna_mi_followup as mm
    from scripts import pfizer_mi_followup as pm

    def frame(z, age, risks):
        require(z.SEX.isin(["M", "F"]).all(), "Check sex")
        masks = {**age, "Male": z.SEX.eq("M"), "Female": z.SEX.eq("F"), **risks}
        result = {key: int(mask.sum()) for key, mask in masks.items()}
        require(sum(result[k] for k in age) == len(z), "Check age")
        return {"n": len(z), **result}

    mh = mm.table(root, "mh", "MHCAT MHDECOD MHENRTPT MHSTDTC", p.index)
    mh = mh[mh.MHCAT.eq("GENERAL")]
    year = mh.MHSTDTC.str.fullmatch(r"\d{4}", na=False)
    month = mh.MHSTDTC.str.fullmatch(r"\d{4}-\d{2}", na=False)
    latest = pd.to_datetime(mh.MHSTDTC, format="mixed", errors="coerce")
    latest.loc[year] += pd.offsets.YearEnd(0)
    latest.loc[month] += pd.offsets.MonthEnd(0)
    verified = mh[latest.lt(mh[mm.ID].map(p.TR01SDT)) | mh.MHENRTPT.eq("ONGOING")]

    def mod(z):
        age = pd.cut(pd.to_numeric(z.AGE), [17, 54, 64, 74, 130], labels=mm.AGE)
        risks = {
            k: z.index.isin(verified.loc[verified.MHDECOD.isin(v), mm.ID])
            for k, v in mm.HISTORY.items()
        }
        risks["BMI ≥30"] = pd.to_numeric(z.BMIBL, errors="coerce").ge(30)
        return frame(z, {k: age.eq(k) for k in mm.AGE}, risks)

    active = pf[pf.VAX201.str.startswith("BNT162b2") & pf.VAX201DT.le(pf.STCSRDT)]
    mhp = pm.read_diaries(
        [root / "pfizer-verification"],
        "mh",
        pm.FIELDS["mh"],
        {**pm.MH, "reference": "2199083965902"},
    )
    mhp = mhp[mhp.MHENRTPT.isin(["BEFORE", "ONGOING"])]
    pr = {
        k: active.index.isin(mhp.loc[mhp.MHDECOD.isin(v), pm.KEY])
        for k, v in pm.RISKS.items()
    }
    return {
        "vaccine": mod(p[p.DOSE2DT.notna() & p.TRT01P.eq("mRNA-1273")]),
        "placebo": mod(p[p.DOSE2DT.notna() & p.TRT01P.eq("Placebo")]),
        "moderna": mod(p[p.open_vaccine.le(p.EXTDT) & p.TRT01P.eq("Placebo")]),
        "pfizer": frame(
            active,
            {
                "Under 16": active.AGE.lt(16),
                "16–55": active.AGE.between(16, 55),
                ">55": active.AGE.gt(55),
            },
            pr,
        ),
    }


def audit(root):
    p, e, x = moderna(root)
    pf, ef = pfizer(root)
    require(
        e.id.is_unique and ef.id.is_unique, "Recurrent MI needs new time accounting"
    )
    return {
        "dose2": dose2(p, e),
        "baseline": baseline(root, p, pf),
        "moderna": mod_cross(p, e, x),
        "pfizer": pf_cross(pf, ef),
        "sources": [
            {
                "title": "FDA clinical review · Spikevax · January 2022",
                "url": "https://www.fda.gov/media/156342/download",
            },
            {
                "title": "FDA clinical review · Comirnaty · August 2021",
                "url": "https://www.fda.gov/media/152256/download",
            },
        ],
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("restricted", type=Path)
    print(json.dumps(audit(cli.parse_args().restricted), indent=2))
