"""Independent check of blinded follow-up in the two released ADSL datasets."""

import argparse
import hashlib
import json
from pathlib import Path

import jmp_convert
import numpy as np
import pandas as pd
import pyreadstat

DATA = Path(__file__).resolve().parents[1] / "data"


def read(folder, key):
    index = json.loads((DATA / "dossiers/micro.json").read_text())
    row = next(i for i in index["sources"] if i["id"] == key)
    path = folder / row["file"]
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != row["sha256"]:
            raise ValueError("Check ADSL input")
    if key == "pfizer-s1":
        d, _ = pyreadstat.read_xport(
            path,
            usecols=[
                "USUBJID",
                "PHASE",
                "RAND1FL",
                "RANDFL",
                "VAX101",
                "VAX101DT",
                "VAX201DT",
                "TRT01P",
                "UNBLNDDT",
                "BDCSRDT",
                "EOSDCDT",
                "STCSRDT",
                "DTHDT",
                "VAX102DT",
                "EOSDCRS",
            ],
            disable_datetime_conversion=True,
            encoding="LATIN1",
        )
        p = d[d.PHASE.ne("Phase 1") & d.RAND1FL.eq("Y") & d.VAX101DT.notna()]
        start, end, ub, cross, exit = (
            p.VAX101DT,
            p.BDCSRDT,
            p.UNBLNDDT,
            p.VAX201DT,
            p.EOSDCDT,
        )
        cap = (pd.Timestamp("2021-03-13") - pd.Timestamp("1960-01-01")).days
        v = p.TRT01P.str.startswith("BNT162b2")
    else:
        d = jmp_convert.read_jmp(path).to_pandas()
        p = d[d.DOSE1FL.eq("Y") & d.RANDFL.eq("Y")].copy()
        for k in [
            "TR01SDT",
            "UBLDDT",
            "CUTOFFDT",
            "AP01EDT",
            "DTHDT",
            "TR02SDT",
            "EOSDT",
            "EUAVACDT",
        ]:
            p[k] = (pd.to_datetime(p[k]) - pd.Timestamp("1960-01-01")).dt.days
        start, end, ub, cross, exit = (
            p.TR01SDT,
            p.AP01EDT.fillna(p.CUTOFFDT).clip(upper=p.CUTOFFDT),
            p.UBLDDT,
            p.TR02SDT,
            p.EOSDT,
        )
        cap = p.CUTOFFDT.max()
        v = p.TRT01P.eq("mRNA-1273")
    return p, start, end, ub, cross, exit, cap, v


def curve(start, end, death):
    """Risk sets at the start of each day. Retain the day of death or censoring."""
    last = (end - start).to_numpy(int)
    observed = death.le(end).to_numpy(bool)
    if (last < 0).any() or (observed & death.ne(end).to_numpy(bool)).any():
        raise ValueError("Check observation boundaries")
    n = len(last)
    bins = np.bincount(last, minlength=169)
    deaths = np.bincount(last[observed], minlength=len(bins))
    risk = bins[::-1].cumsum()[::-1]
    surv = (
        1 - np.divide(deaths, risk, out=np.zeros(len(risk)), where=risk > 0)
    ).cumprod()
    points = []
    for day in [0, 6, 13, 27, 55, 83, 111, 139, 167]:
        points.append(
            {
                "day": day,
                "at_risk": int(risk[day]),
                "person_days": int(risk[: day + 1].sum()),
                "deaths": int(deaths[: day + 1].sum()),
                "km_per_100k": round(float(1 - surv[day]) * 100000, 4)
                if risk[day]
                else None,
            }
        )
    if int(risk.sum()) != int((last + 1).sum()):
        raise ValueError("Check inclusive days")
    return {
        "n": n,
        "person_days": int(risk.sum()),
        "deaths": int(observed.sum()),
        "rate_per_100k_years": round(
            float(observed.sum()) * 365.25 * 100000 / int(risk.sum()), 3
        ),
        "points": points,
    }


def analyze(folder, key):
    p, start, end, ub, cross, exit, cap, v = read(folder, key)
    death = p.DTHDT
    if not (
        p.USUBJID.is_unique
        and start.notna().all()
        and end.le(cap).all()
        and not (end.ge(ub) | end.ge(cross) | death.lt(start) | end.gt(exit)).any()
    ):
        raise ValueError("Reconcile date or subject fields")
    moderna = key == "moderna-adsl"
    period_two = (
        (pd.to_datetime(p.AP02SDT) - pd.Timestamp("1960-01-01")).dt.days
        if moderna
        else cross
    )
    rows = []
    for a in [v, ~v]:
        c = curve(start[a], end[a], death[a])

        def count(mask, arm=a):
            return int((arm & mask).sum())

        # Partition by the date match, with death first. Timing does not imply intent.
        open_mask = a.copy()
        reasons = {}
        for name, mask in [
            ("Death", death.eq(end)),
            ("Before unblinding", end.eq(ub - 1)),
            ("Study exit", exit.eq(end)),
            ("Data cutoff", end.eq(cap)),
            ("Before period two", period_two.eq(end + 1)),
        ]:
            reasons[name] = count(open_mask & mask)
            open_mask = open_mask & ~mask
        if open_mask.any() or sum(reasons.values()) != c["n"]:
            raise ValueError("Recheck end dates")
        c["ends"] = reasons
        c["unblinded"] = count(ub.le(cap))
        c["unblind_first_28"] = count(ub.between(start, start + 27))
        c["period_two_dose"] = count(cross.le(cap))
        c["later_dose_before_unblind_or_no_date"] = count(
            cross.le(cap) & (cross.lt(ub) | ub.isna())
        )
        c["deaths_after_blind_before_unmasking"] = count(
            death.le(cap) & death.gt(end) & (death.lt(ub) | ub.isna())
        )
        c["deaths_since_unmasking"] = count(death.le(cap) & death.ge(ub))
        c["deaths_since_later_dose"] = count(death.le(cap) & death.ge(cross))
        c["deaths_through_cut"] = count(death.le(cap))
        if (
            c["deaths"]
            + c["deaths_after_blind_before_unmasking"]
            + c["deaths_since_unmasking"]
            != c["deaths_through_cut"]
        ):
            raise ValueError("Check death partition")
        if moderna:
            ext = p.EUAVACDT
            valid = a & (ext.gt(start) | ext.isna())
            earlier = end.where(~ext.le(end), ext - 1)
            c["outside_dose_by_end"] = count(ext.le(end))
            c["outside_on_or_before_entry"] = count(ext.le(start))
            c["stop_before_external"] = curve(
                start[valid], earlier[valid], death[valid]
            )
        rows.append(c)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    result = {
        name: analyze(folder, source)
        for name, source in [("Pfizer", "pfizer-s1"), ("Moderna", "moderna-adsl")]
    }
    print(json.dumps(result, indent=2, allow_nan=False))
