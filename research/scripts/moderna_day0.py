"""Independent P301 S3 audit of the day of dose one, eligibility and follow-up.

Run from research with python -m scripts.moderna_day0 PRIVATE_DIRECTORY.
The directory may contain raw or .zst files with the names in INPUTS, optionally
under trial-integrity-20261229 and moderna-day0. Only aggregate counts go to stdout.
"""

import argparse
import hashlib
import io
import json
import subprocess
import tempfile
from pathlib import Path

import jmp_convert
import pandas as pd
import pyreadstat
from scripts.moderna_censoring import ARMS, FILES, RELEASE

INPUTS = {
    "adsl": ("moderna-adsl.jmp", *FILES["ADSL"]),
    "dm": (
        "moderna-dm.xpt",
        "2204343215932",
        "13c95339598bda9c92c674167a76bcbd2c8b94427537f486f4f3456a8650a5bf",
    ),
    "ae": (
        "moderna-p301-s3-ae.xpt",
        "2204343371932",
        "e240bd635f082e250dc40f2b3b118936d67fd3e2fb21cdc3ca51d9c512a70d88",
    ),
    "adeff": ("moderna-adeff.xpt", *FILES["ADEFF"]),
    "adttea": ("moderna-p301-s3-adttea.xpt", *FILES["ADTTEA"]),
    "ex": (
        "moderna-p301-s3-ex.xpt",
        "2204342601532",
        "6a10a9e4a2a64cfb44c15326b340942a4b3afcd0b08cdb45d4e3aec27c41f4b5",
    ),
    "dv": (
        "moderna-p301-s3-dv.xpt",
        "2204342565532",
        "dd3c168811a64a1c16dacb67d130b7a6594e8e93739a8d01ba39104a69f79843",
    ),
    "addv": (
        "moderna-p301-s3-addv.xpt",
        "2204342599132",
        "864d7f15827538ad58442f804a7922f8fac23399f4cb1611ef83db735720f3ae",
    ),
    "adslsf": (
        "moderna-p301-s3-adslsf.jmp",
        "2204342582332",
        "5ba76991eca05f1dd4d91ffae539d64584c188745bf6568395519375fa460eb0",
    ),
}
DAY = pd.Timedelta(days=1)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(root, key, fields=None, *, inputs=INPUTS):
    filename, _, digest = inputs[key]
    options = (
        root,
        root / "trial-integrity-20261229",
        root / "moderna-day0",
        root / "moderna-assessments",
    )
    path = next(
        (
            base / (filename + ext)
            for base in options
            for ext in ["", ".zst"]
            if (base / (filename + ext)).is_file()
        ),
        None,
    )
    require(path is not None, f"Missing {key}")
    require(not path.stat().st_mode & 0o077, f"Limit access to {key}")
    raw = (
        subprocess.check_output(["zstd", "-qdc", str(path)])
        if path.suffix == ".zst"
        else path.read_bytes()
    )
    require(hashlib.sha256(raw).hexdigest() == digest, f"Unexpected {key} digest")
    if filename.endswith(".jmp"):
        with tempfile.TemporaryDirectory() as work:
            private = Path(work) / filename
            private.touch(mode=0o600)
            private.write_bytes(raw)
            frame = jmp_convert.read_jmp(private).to_pandas()
            return frame if fields is None else frame[["USUBJID", *fields]]
    return pyreadstat.read_xport(
        io.BytesIO(raw),
        usecols=["USUBJID", *fields],
        encoding="LATIN1",
        disable_datetime_conversion=True,
    )[0]


def pair(arm, mask=None):
    chosen = arm if mask is None else arm.loc[mask]
    return [int(chosen.eq(a).sum()) for a in ARMS]


def iso(dates):
    return pd.to_datetime(dates.str[:10], format="%Y-%m-%d", errors="coerce")


def subjects(root):
    d = load(root, "adsl").set_index("USUBJID")
    dm = load(root, "dm", ["RFXSTDTC", "DTHDTC", "DTHFL"]).set_index("USUBJID")
    require(
        d.index.is_unique and dm.index.is_unique and d.index.isin(dm.index).all(),
        "Non-unique or missing linkage",
    )
    require(d.TRT01P.isin(ARMS).all() and len(d) == 30423, "Assignment")
    for field in (
        "TR01SDT",
        "TR02SDT",
        "RANDDT",
        "DTHDT",
        "CUTOFFDT",
        "EOSDT",
        "DOSE2DT",
        "AP01EDT",
        "AP01SEDT",
        "AP02SDT",
        "UBLDDT",
        "EUAVACDT",
        "PDVDT",
        "EXTDT",
        "EFFCODT",
    ):
        d[field] = pd.to_datetime(d[field]).astype("datetime64[ns]")
    for left, right in [("TR01SDT", "RFXSTDTC"), ("DTHDT", "DTHDTC")]:
        require(
            d[left].equals(iso(dm.loc[d.index, right]).astype("datetime64[ns]")),
            f"{left} discordance",
        )
    require(
        d.DOSE1FL.eq("Y").equals(d.TR01SDT.notna()) and d.RANDDT.notna().all(),
        "Dose / randomization anchor",
    )
    require(d.DTHDT.notna().equals(dm.loc[d.index].DTHFL.eq("Y")), "Death status")
    d["stop"] = d[["AP01EDT", "CUTOFFDT"]].min(axis=1)
    require(
        not (
            d.stop.ge(d.UBLDDT)
            | d.stop.ge(d.TR02SDT)
            | d.stop.gt(d.EOSDT)
            | d.stop.gt(d.DTHDT)
            | d.stop.lt(d.RANDDT)
            | d.stop.lt(d.TR01SDT)
        ).any(),
        "Part A end dates",
    )
    ex = load(root, "ex", ["EXTRT", "VISIT", "EXSTDTC"])
    dose = ex[ex.VISIT.eq("Visit 1 Day 1")].set_index("USUBJID")
    require(
        dose.index.is_unique
        and set(dose.index) == set(d.index[d.TR01SDT.notna()])
        and iso(dose.EXSTDTC).eq(d.loc[dose.index, "TR01SDT"]).all(),
        "First dose linkage",
    )
    d["dose_clock"] = dose.EXSTDTC
    d["first"] = dose.EXTRT.replace({"PLACEBO": "Placebo", "": None})
    crossover = ex[ex.VISIT.str.contains("OL-") & ex.EXTRT.eq("mRNA-1273")]
    d["open_vaccine"] = iso(crossover.EXSTDTC).groupby(crossover.USUBJID).min()
    return d


def eligibility(p):
    # Apply FDA Table 10 priority once per person, after baseline exclusions.
    why = p.PPEREAS.fillna("")
    remaining = p.PPROTFL.ne("Y")
    masks = {}
    for label, flag in [
        (
            "Positive at baseline",
            p.MITTERS.eq("PCR and/or serology positive at baseline"),
        ),
        (
            "Missing baseline tests",
            p.MITTERS.eq("PCR and/or serology missing at baseline"),
        ),
        ("Incorrect vaccination", why.str.contains("incorrect vaccination")),
        ("Missed second dose", why.str.contains("Did not receive Vaccination #2")),
        ("Second dose outside window", why.str.contains("out of window")),
        ("Other major deviation", why.str.contains("major protocol deviations")),
    ]:
        masks[label] = remaining & flag
        remaining = remaining & ~flag
    require(
        not remaining.any() and sum(int(m.sum()) for m in masks.values()) == 1895,
        "Unresolved exclusion",
    )
    timing = (p.DOSE2DT - p.TR01SDT).dt.days
    require(timing[p.PPROTFL.eq("Y")].between(21, 42).all(), "Out-of-window PP dose")
    return masks


def deviations(root, d, p):
    cols = ["DVSEQ", "DVCAT", "DVSCAT", "DVSTDTC", "DVSTDY"]
    s = load(root, "dv", cols)
    v = load(root, "addv", cols + ["DVSIG", "APERIOD"])
    keys = ["USUBJID", "DVSEQ"]
    match = s.merge(v, how="outer", validate="1:1", indicator=True)
    require(
        not s.duplicated(keys).any()
        and not v.duplicated(keys).any()
        and not match._merge.eq("right_only").any(),
        "Deviation records disagree",
    )
    omitted = match.loc[match._merge.eq("left_only")]
    failed = load(root, "adslsf", [])
    require(
        not omitted.USUBJID.isin(d.index).any()
        and omitted.USUBJID.isin(failed.USUBJID).all(),
        "Unexplained omissions",
    )
    part = v[v.APERIOD.eq(1) & v.USUBJID.isin(p.index)].copy()
    sig = part[part.DVSIG.eq("SIGNIFICANT")]
    pp = p.PPROTFL.eq("Y")

    def describe(q):
        hit = p.index.isin(q.USUBJID)
        return {
            "rows": pair(q.USUBJID.map(p.TRT01P)),
            "people": pair(p.TRT01P, hit),
            "retained": pair(p.TRT01P, hit & pp),
        }

    categories = {k: describe(g) for k, g in sig.groupby("DVSCAT")}
    accidental = sig[sig.DVSCAT.eq("Accidental Unblinding")]
    incidents = iso(accidental.DVSTDTC).groupby(accidental.USUBJID).min()
    missing = sig[sig.DVSCAT.eq("Missing Endpoint Assessments")]
    first = iso(missing.DVSTDTC).groupby(missing.USUBJID).min().reindex(p.index)
    require(
        first.notna().sum() == missing.USUBJID.nunique(), "Undated missing assessment"
    )
    early = incidents.reindex(p.index).lt(p.UBLDDT)
    return (
        {
            "raw": len(s),
            "analysis": len(v),
            "screen_failure_rows": len(omitted),
            "screen_failure_people": omitted.USUBJID.nunique(),
            "part_a": describe(part),
            "significant": describe(sig),
            "categories": categories,
            "early_accidental": pair(p.TRT01P, early),
            "missing_assessment_timing": {
                "first_prior_to_entry": pair(p.TRT01P, first.lt(p.TR01SDT)),
                "first_after_exit": pair(p.TRT01P, first.gt(p.stop)),
                "blind_deaths_with_first_at_least_one_day_before": pair(
                    p.TRT01P, p.DTHDT.le(p.stop) & first.lt(p.DTHDT)
                ),
                "blind_deaths_with_first_at_least_28_days_before": pair(
                    p.TRT01P, p.DTHDT.le(p.stop) & first.le(p.DTHDT - 28 * DAY)
                ),
                "limit": "Descriptive, post hoc subgroup. A missing assessment is not proof of an unreported clinical event. Deviation dates can predate injection or fall after blinded follow-up. Conditioning on these records breaks randomization.",
            },
            "missing_accidental_date": pair(
                p.TRT01P,
                p.index.isin(accidental.USUBJID) & incidents.reindex(p.index).isna(),
            ),
            "rules": "Part A uses ADDV.APERIOD=1 for all valid dosed assignments. It includes screening deviations. Categories can overlap. DVSIG denotes a recorded significance classification. The narrower PPEREAS major-deviation criterion governs eligibility. An accidental-unblinding deviation does not identify who learned assignment.",
        },
        incidents,
        sig,
    )


def events(root, d):
    e = load(root, "ae", ["AESTDTC", "AECAT", "AESER", "AETERM"])
    e["day"] = iso(e.AESTDTC)
    e["earlier"] = (
        e.day.eq(e.USUBJID.map(d.TR01SDT))
        & e.AESTDTC.str.len().ge(16)
        & e.AESTDTC.lt(e.USUBJID.map(d.dose_clock))
    )
    require(
        set(e.AECAT) == {"ADVERSE EVENT", "REACTOGENICITY"}
        and not (e.AETERM.eq("") & e.day.notna()).any(),
        "AE categories",
    )
    a = load(
        root, "adeff", ["PARAMCD", "PARCAT1", "ANL01FL", "APERIOD", "ADT", "AVALC"]
    )
    a["day"] = pd.to_datetime(a.ADT, origin="1960-01-01", unit="D")
    for code, key in [("COVIDA", "cases"), ("COVIDSVA", "severe")]:
        g = a[
            a.PARAMCD.eq(code)
            & a.PARCAT1.eq("DERIVED PER ADJUDICATION")
            & a.ANL01FL.eq("Y")
        ].set_index("USUBJID")
        require(
            g.index.is_unique
            and g.index.isin(d.index).all()
            and g.day.notna().all()
            and g.AVALC.eq("Y").all(),
            "Adjudication",
        )
        require(
            g.day.le(d.loc[g.index, "stop"]).equals(g.APERIOD.eq(1)),
            "Adjudication period",
        )
        d[key] = g.day
    return e


def within(dates, start, end):
    return dates.ge(start) & dates.le(end)


def measure(d, e, group, window, arm, start, stop, days=None):
    """Count unique people with a dated record, left and right dates inclusive."""
    require(
        start.notna().all() and stop.ge(start).all() and arm.isin(ARMS).all(),
        "Invalid window",
    )
    end = stop if days is None else stop.clip(upper=start + days * DAY)
    a = e[e.USUBJID.isin(d.index)]
    t = within(a.day, a.USUBJID.map(start), a.USUBJID.map(end))
    hit = d.index.isin
    adverse = a.AECAT.eq("ADVERSE EVENT")
    serious = a.AESER.eq("Y")
    masks = {
        "ae": adverse,
        "sae": serious,
        "ae_plus_reactions": a.AECAT.notna(),
        "sae_excluding_reactions": serious & adverse,
        "ae_earlier_time": adverse & a.earlier,
        "ae_without_earlier_times": adverse & ~a.earlier,
    }
    cases = within(d.cases, start, end)
    row = {
        "group": group,
        "window": window,
        "n": pair(arm),
        "cases": pair(arm, cases),
        "severe": pair(arm, within(d.severe, start, end)),
        "deaths": pair(arm, within(d.DTHDT, start, end)),
    }
    for key, mask in masks.items():
        row[key] = pair(arm, hit(a.USUBJID[t & mask]))
        if key in ("ae", "sae"):
            row[key + "_upper"] = pair(arm, hit(a.USUBJID[(t | a.day.isna()) & mask]))
            row[key + "_events"] = pair(a.USUBJID.map(arm), t & mask)
    if window != "tail":
        observed = end.where(~d.EOSDT.lt(end), d.EOSDT)
        require(
            not (cases & d.cases.gt(observed)).any(),
            "Symptomatic onset after recorded exit",
        )
        for key, z in [
            ("case_days", observed.where(~cases, d.cases)),
            ("days", observed),
        ]:
            row[key] = [int(((z - start).dt.days + 1)[arm.eq(k)].sum()) for k in ARMS]
    if days is not None:
        row["early_censors"] = pair(
            arm, stop.lt(start + days * DAY) & ~within(d.DTHDT, start, end)
        )
    return row


def followup(p):
    def counts(mask):
        return pair(p.TRT01P, mask)

    duration = (p.stop - p.TR01SDT).dt.days + 1
    at_cut = p.CUTOFFDT
    outside = p.EUAVACDT.le(p.stop)
    return {
        "median_days": [float(duration[p.TRT01P.eq(k)].median()) for k in ARMS],
        "unblinded": counts(p.UBLDDT.le(at_cut)),
        "unblinded_by_d27": counts(p.UBLDDT.le(p.TR01SDT + 27 * DAY)),
        "unblinded_before_dose2": counts(
            p.UBLDDT.le(at_cut) & (p.DOSE2DT.isna() | p.UBLDDT.lt(p.DOSE2DT))
        ),
        "censored_before_unblind_minus_one": counts(
            p.UBLDDT.le(at_cut) & p.stop.lt(p.UBLDDT - DAY)
        ),
        "decision_after_boundary": counts(p.stop.lt(p.PDVDT)),
        "decision_not_after_boundary": counts(p.stop.ge(p.PDVDT)),
        "part_b_before_unblinding": counts(p.TR02SDT.lt(p.UBLDDT)),
        "external_before_end": counts(outside),
        "external_before_dose": counts(p.EUAVACDT.le(p.TR01SDT)),
        "open_label_vaccine": counts(p.open_vaccine.le(at_cut)),
        "part_b_exposed": counts(p.TR02SDT.le(at_cut)),
        "missing_part_a_end": counts(p.AP01EDT.isna()),
        "study_exit_by_blind_end": counts(p.EOSDT.le(p.stop)),
        "withdrawal_by_blind_end": counts(
            p.EOSDT.le(p.stop) & p.DCSREAS.eq("Withdrawal of Consent by Participant")
        ),
        "lost_by_blind_end": counts(
            p.EOSDT.le(p.stop) & p.DCSREAS.eq("Lost to Follow-Up")
        ),
        "death_after_exit": counts(p.DTHDT.gt(p.EOSDT)),
        "deaths_after_cutoff": counts(p.DTHDT.gt(at_cut)),
        "deaths_after_blind_by_cutoff": counts(p.DTHDT.gt(p.stop) & p.DTHDT.le(at_cut)),
        "followed_to_day": [
            {"day": day, "n": counts(duration.gt(day))}
            for day in [0, 6, 13, 27, 42, 90, 120, 150, 180]
        ],
    }


def replication(root, p):
    rt = load(
        root,
        "adttea",
        ["TRT01P", "PARAMCD", "STARTDT", "ADT", "CNSR", "AVAL", "EVNTDESC"],
    )
    out = {}
    for code in ["TTCVDC1", "TTCVDC4", "TTCVDC5"]:
        t = rt[rt.PARAMCD.eq(code)].set_index("USUBJID")
        require(
            t.index.is_unique and set(t.index) == set(p.index),
            "Time-to-event population",
        )
        t = t.reindex(p.index)
        when = pd.to_datetime(t.ADT, origin="1960-01-01", unit="D")
        start = pd.to_datetime(t.STARTDT, origin="1960-01-01", unit="D")
        require(
            t.TRT01P.eq(p.TRT01P).all()
            and t.CNSR.isin([0, 1]).all()
            and when.le(p.stop).all(),
            "Time-to-event linkage",
        )
        counted = t.CNSR.eq(0)
        require(when[counted].eq(p.cases[counted]).all(), "Case date mismatch")
        if code == "TTCVDC4":
            require(
                start.eq(p.RANDDT).all()
                and t.AVAL.eq((when - start).dt.days + 1).all(),
                "Day zero alignment",
            )
        out[code] = {
            "events": pair(p.TRT01P, counted),
            "per_protocol": pair(p.TRT01P, counted & p.PPROTFL.eq("Y")),
            "prior_infection_censor": pair(
                p.TRT01P, t.EVNTDESC.str.startswith("Infection Prior")
            ),
            "early_case_censor": pair(
                p.TRT01P, t.EVNTDESC.str.startswith("Early COVID")
            ),
            "non_event_date_before_part_a_end": pair(
                p.TRT01P, when.lt(p.stop) & ~counted
            ),
        }
        if code == "TTCVDC4":
            out[code]["recorded_days_from_assignment"] = [
                int(t.AVAL[p.TRT01P.eq(k)].sum()) for k in ARMS
            ]
            out[code]["days_from_first_injection"] = [
                int(((when - p.TR01SDT).dt.days + 1)[p.TRT01P.eq(k)].sum())
                for k in ARMS
            ]
    out["table10"] = {
        "printed": [14297, 14164],
        "printed_total": 28451,
        "from_mitt_minus_exclusions": pair(p.TRT01P, p.PPROTFL.eq("Y")),
        "finding": "The FDA review, p. 39, Table 10 prints 14,297, but 14,746 minus 459 is 14,287. The listed grand total, Table 15 and the participant file support 14,287. This is consistent with a transcription error.",
    }
    return out


WINDOWS = {"d0": 0, "d6": 6, "d13": 13, "d27": 27, "blind": None, "all": None}


def build(root):
    d = subjects(root)
    e = events(root, d)
    assigned = d[d.RANDFL.eq("Y")].copy()
    unassigned = d[d.RANDFL.eq("N")]
    p = assigned[assigned.DOSE1FL.eq("Y")].copy()
    pp = p.PPROTFL.eq("Y")
    require(
        len(assigned) == 30415
        and len(p) == 30346
        and p.SAFFL.eq("Y").all()
        and p.FASFL.eq("Y").all(),
        "Cohort changed",
    )
    undosed = assigned[assigned.DOSE1FL.eq("N")]
    ae = e[e.USUBJID.isin(p.index)]
    ae_arm = ae.USUBJID.map(p.TRT01P)
    adverse = ae.AECAT.eq("ADVERSE EVENT")
    same = ae.day.eq(ae.USUBJID.map(p.TR01SDT))
    early = ae.earlier & adverse
    deviations_report, incidents, sig = deviations(root, d, p)
    reasons = eligibility(p)
    groups = {"all": p, "in": p[pp], "out": p[~pp], "itt": assigned}

    def row(g, name, w, arm="TRT01P", stop=None):
        start = g.RANDDT if name == "itt" else g.TR01SDT
        if stop is None:
            stop = g[["CUTOFFDT", "DTHDT"]].min(axis=1) if w == "all" else g.stop
        rec = measure(g, e, name, w, g[arm], start, stop, WINDOWS.get(w))
        if name == "itt":
            for k in ("cases", "severe", "case_days"):
                rec["available_" + k] = rec[k]
                rec[k] = None
        return rec

    rows = [row(g, name, w) for w in WINDOWS for name, g in groups.items()]
    sensitivities = [
        row(p[p["first"].isin(ARMS)], "as_received", w, "first") for w in WINDOWS
    ]
    sensitivities += [row(d[d.DOSE1FL.eq("Y")], "multi", w) for w in WINDOWS]
    disclosure = (
        p[["EOSDT", "CUTOFFDT", "DTHDT"]]
        .min(axis=1)
        .clip(upper=(p.UBLDDT - DAY).fillna(p.CUTOFFDT))
    )
    ext = p[p.EUAVACDT.isna() | p.EUAVACDT.gt(p.TR01SDT)]
    alt_stop = ext.stop.clip(upper=(ext.EUAVACDT - DAY).fillna(ext.stop))
    earlier = p.stop.clip(upper=(incidents.reindex(p.index) - DAY).fillna(p.stop))
    keep = earlier.ge(p.TR01SDT)
    sensitivities.extend(
        [
            row(p, "to_unblind", "blind", stop=disclosure),
            row(ext, "no_external", "blind", stop=alt_stop),
            row(p[keep], "to_accidental", "blind", stop=earlier[keep]),
            row(
                p,
                "trial_safety",
                "blind",
                "TRT01A",
                p[["AP01SEDT", "CUTOFFDT", "DTHDT"]].min(axis=1),
            ),
            row(p, "all_recorded", "tail", stop=p.EXTDT),
        ]
    )
    masks = {
        **reasons,
        "No second dose": p.DOSE2DT.isna(),
        "Significant deviation": p.index.isin(sig.USUBJID),
        "Missing endpoint assessment": p.index.isin(
            sig.USUBJID[sig.DVSCAT.eq("Missing Endpoint Assessments")]
        ),
        "Accidental unblinding": p.index.isin(incidents.index),
    }
    subsets = [row(p[m], name, "blind") for name, m in masks.items()]
    return {
        "trial": "Moderna mRNA-1273-P301 S3",
        "order": ARMS,
        "rows": rows,
        "sensitivities": sensitivities,
        "subsets": subsets,
        "flow": {
            "all_randomized_records": pair(d.TRT01P),
            "enrollment_issues": pair(unassigned.TRT01P),
            "invalid_dosed": pair(unassigned.TRT01P, unassigned.TR01SDT.notna()),
            "valid": pair(assigned.TRT01P),
            "no_dose_date": pair(undosed.TRT01P),
            "no_dose_date_blinded_days": [
                int(
                    ((undosed.stop - undosed.RANDDT).dt.days + 1)[
                        undosed.TRT01P.eq(k)
                    ].sum()
                )
                for k in ARMS
            ],
            "no_dose_date_with_case_surveillance": [0, 0],
            "dosed": pair(p.TRT01P),
            "modified_itt": pair(p.TRT01P, p.MITTFL.eq("Y")),
            "per_protocol": pair(p.TRT01P, pp),
            "delayed_dose1": pair(p.TRT01P, p.TR01SDT.gt(p.RANDDT)),
            "blank_product_with_date": pair(p.TRT01P, p["first"].isna()),
            "different_product": pair(
                p.TRT01P, p["first"].notna() & p["first"].ne(p.TRT01P)
            ),
            "safety_group_changed": pair(p.TRT01P, p.TRT01A.ne(p.TRT01P)),
            "reasons": {k: pair(p.TRT01P, m) for k, m in reasons.items()},
            "major_any_reason": pair(
                p.TRT01P, p.PPEREAS.fillna("").str.contains("major protocol deviations")
            ),
            "no_second_reason": {
                k: pair(p.TRT01P, p.DOSE2DT.isna() & p.DCT01RS.eq(k))
                for k in [
                    "Due to SARS-CoV-2",
                    "Adverse Event",
                    "Serious Adverse Event",
                    "Death",
                    "Lost to Follow-Up",
                ]
            },
        },
        "deviations": deviations_report,
        "followup": followup(p),
        "replication": replication(root, p),
        "ae_dates": {
            "day0_earlier_clock_time_rows": pair(ae_arm, early),
            "day0_earlier_serious_rows": pair(ae_arm, early & ae.AESER.eq("Y")),
            "day0_ae_without_time": pair(
                ae_arm, same & adverse & ae.AESTDTC.str.len().eq(10)
            ),
            "incomplete_rows": pair(ae_arm, ae.day.isna() & adverse),
            "incomplete_serious_rows": pair(ae_arm, ae.day.isna() & ae.AESER.eq("Y")),
            "incomplete_reaction_rows": pair(ae_arm, ae.day.isna() & ~adverse),
            "blank_term_rows": pair(ae_arm, ae.AETERM.eq("")),
            "predose_rows": pair(
                ae_arm, ae.day.lt(ae.USUBJID.map(p.TR01SDT)) & adverse
            ),
            "after_cutoff_rows": pair(ae_arm, ae.day.gt(ae.USUBJID.map(p.CUTOFFDT))),
            "outside_subject_file": int((~e.USUBJID.isin(d.index)).sum()),
        },
        "methods": METHODS,
        "sources": [
            {
                "title": "FDA review · Tables 10 and 15",
                "url": "https://www.fda.gov/media/156342/download#page=39",
            },
            {
                "title": "Part A plan · populations, timing and safety",
                "url": "https://cdn.clinicaltrials.gov/large-docs/27/NCT04470427/SAP_001.pdf#page=22",
            },
            {
                "title": "Reviewer guide · enrollment issues and overlap",
                "url": RELEASE + "2204342435932",
            },
            {
                "title": "Adjudicated time-to-event rules · pp. 19–20",
                "url": RELEASE + "2204342433532",
            },
            *[
                {"title": f"P301 S3 · {k.upper()}", "url": RELEASE + file_id}
                for k, (_, file_id, _) in INPUTS.items()
            ],
        ],
        "digests": {k: v[2] for k, v in INPUTS.items()},
    }


METHODS = [
    "Count people once per endpoint by assigned arm. The primary day-zero population includes every valid randomization with a first injection date, irrespective of baseline infection, completion or adherence. The per-protocol split uses PPROTFL. The disjoint reasons apply baseline exclusions then the order of FDA Table 10. Reasons can overlap in source records. Postrandomization events can affect whether a second dose is given.",
    "The randomization sensitivity starts at RANDDT. Undosed participants lack ADTTEA follow-up. Their available records are shown without imputing COVID status. Eight records flagged RANDFL=N involve enrollment issues including duplicate enrollment. The multi sensitivity counts dosed records, including five invalid entries, rather than distinct participants. Assignment and actual treatment differ. As received uses EX first injection product where recorded. Trial safety uses TRT01A, which can reflect either blinded injection, and AP01SEDT.",
    "Day zero is the first injection date, including its whole calendar day. AE uses AECAT=ADVERSE EVENT from raw AE. SAE includes any AESER=Y, including reaction records. The extended count includes AE-file REACTOGENICITY, not the complete diary. Missing onset dates are excluded. Upper counts include each possibly affected participant with any undated row even if it is blank. The clock sensitivity removes recorded earlier times that day. Unsolicited events and serious events had different collection windows.",
    "Blinded follow-up through AP01EDT capped at 26 March 2021 includes both boundaries. This common endpoint differs from the longer safety collection for some participants. To-unblind instead stops the day before UBLDDT or at earlier death, exit or cutoff. To-accidental also stops before an accidental-unblinding deviation. No-external stops before outside vaccine and omits one impossible pre-dose ordering.",
    "The all window runs through 26 March and includes open-label data and deaths reported after exit. Exposure changes and incomplete ascertainment limit interpretation. Tail adds all available post-cutoff dates through extraction, with no equal surveillance assumed. The dated case file itself ends on 26 March.",
    "Cases and severe cases are adjudicated ADEFF COVIDA and COVIDSVA onset dates. We count all such records in each window without imposing a dose-two delay or censoring earlier infection. ADTTEA TTCVDC4 counts cases from dose one with earlier infection censoring. Its STARTDT and AVAL run from assignment, adding 159 vs 94 pre-dose days. Our case days start on the injection date. TTCVDC1 also requires 14 days after dose two. TTCVDC5 starts at assignment but covers only dosed participants. Cases may differ from trial endpoints.",
    "Days include entry and last observed date capped at study exit, including for open-label person-time. Case days stop on the first symptomatic case, otherwise at the window boundary. Counts are descriptive. A day without an event in these files cannot establish absence of disease. No independent adjudication or verification against vital registries was possible.",
]

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(
        json.dumps(
            build(parser.parse_args().folder),
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )
    )
