"""C4591001 phase 2/3 first-dose reconstruction. Prints aggregate JSON only.

Use an owner-only directory with pfizer-KEY.xpt for each input named below.
Lossless .xpt.zst copies are also accepted with the zstd CLI installed.
Supply additional directories as needed. Do not mix submission versions.
"""

import argparse
import hashlib
import io
import json
import struct
import subprocess
from contextlib import contextmanager
from pathlib import Path

import pandas as pd
import pyreadstat

ROOT = Path(__file__).resolve().parents[1] / "data/trial-integrity"
BOX = "https://fdahhs.ent.box.com/s/0j4qhwdxy6i1zlpxkruv75ve7jxchgxt/file/"
EXTRA = {
    "addv": "ead2fce25282c5e0ec866efaad1e0c0196aa55b85c8cdd26d5004c155644a3df",
    "dv": "7d8b1494c281afb37fa06ca16b467eb25b2a28c8304cd07e339912e062feef50",
    "suppdv": "a2038a02610807b04858c98d4e12ff8af5e3eb7751c95cf9926a254e0b1917a5",
    "ie": "70d7b09e07005823af7790c7780ea03195df9254f5975385bdf6eb56682e6035",
    "sv": "8687337d6506860462b3f69150963b8eb315b973544ec8c7616ea8e006bc0d75",
    "suppdm": "a9553e2f55759b98c08a4d64c2d9edca844c49fe2d5df880059b286a93221aae",
}
WINDOWS = {"d0": 0, "d6": 6, "d13": 13, "d27": 27, "blind": None, "all": None}
KEY = "USUBJID"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def manifest():
    out = {}
    for item in json.loads((ROOT / "files.json").read_text()):
        key = item["id"].removeprefix("pfizer-")
        if key in ("ae", "adc19ef", "s1"):
            out[key] = {
                k: item[k] for k in ("sha256", "bytes", "member", "reference", "domain")
            }
    for item in json.loads((ROOT / "inventory.json").read_text()):
        key = item["domain"].lower()
        if (
            key in EXTRA
            and item["trial"] == "C4591001"
            and item["release"] == "Pfizer 16+ BLA"
            and "_S1_" in item["member"]
        ):
            require(key not in out, "Ambiguous source")
            out[key] = {k: item[k] for k in ("bytes", "member", "reference", "domain")}
            out[key]["sha256"] = EXTRA[key]
    require(set(out) == set(EXTRA) | {"ae", "adc19ef", "s1"}, "Missing file metadata")
    return out


@contextmanager
def source(file):
    if file.suffix == ".zst":
        with subprocess.Popen(
            ["zstd", "-qdc", str(file)], stdout=subprocess.PIPE
        ) as proc:
            try:
                yield proc.stdout
            finally:
                proc.stdout.close()
            require(proc.wait() == 0, "Incomplete decompression")
    else:
        with file.open("rb") as stream:
            yield stream


def read(dirs, key, fields):
    """Stream XPT v5 in fixed-length blocks, preserving the original row order."""
    meta = manifest()[key]
    path = next(
        (
            d / f"pfizer-{key}.{suffix}"
            for d in dirs
            for suffix in ("xpt", "xpt.zst")
            if (d / f"pfizer-{key}.{suffix}").is_file()
        ),
        None,
    )
    require(
        path is not None and not (path.stat().st_mode & 0o077),
        f"Missing or shared input {key}",
    )
    digest = hashlib.sha256()
    cols = [KEY, *fields.split()]
    frames = []
    with source(path) as src:
        head = src.read(640)
        require(head[560:584] == b"HEADER RECORD*******NAME", "Expected XPT v5")
        variables = int(head[614:618])
        head += src.read(80 * ((140 * variables + 79) // 80 + 1))
        require(
            head[-80:].startswith(b"HEADER RECORD*******OBS"),
            "Expected observation header",
        )
        width = sum(
            struct.unpack_from(">H", head, 644 + 140 * i)[0] for i in range(variables)
        )
        require(width >= 80, "Ambiguous XPT padding")
        digest.update(head)
        remaining = (meta["bytes"] - len(head)) // width
        while remaining:
            n = min(30000, remaining)
            body = src.read(n * width)
            require(len(body) == n * width, "Truncated source")
            digest.update(body)
            table, _ = pyreadstat.read_xport(
                io.BytesIO(head + body + b" " * ((-len(body)) % 80)),
                usecols=cols,
                encoding="LATIN1",
                disable_datetime_conversion=True,
            )
            require(
                len(table) == n and set(table.columns) == set(cols),
                "Unexpected fields or row count",
            )
            if key == "adc19ef":
                table = table.loc[
                    table.PARAMCD.isin(["C19ONST", "ST1PDA", "SEVCONST"])
                ].copy()
            frames.append(table)
            remaining -= n
        digest.update(src.read(80))
        require(
            not src.read(1) and digest.hexdigest() == meta["sha256"], "Wrong release"
        )
    return pd.concat(frames, ignore_index=True)


def unique_index(frame, columns=KEY):
    t = frame.set_index(columns)
    require(t.index.is_unique, "Duplicate record key")
    return t


def pair(frame, mask=None, arm="vac"):
    if mask is not None:
        frame = frame.loc[mask]
    return [int(frame[arm].eq(k).sum()) for k in (True, False)]


def values(frame, series, arm="vac"):
    return [int(series.loc[frame[arm].eq(k)].sum()) for k in (True, False)]


def dates(series):
    return (
        pd.to_datetime(series.str[:10], format="%Y-%m-%d", errors="coerce")
        - pd.Timestamp("1960-01-01")
    ).dt.days


def partial_ranges(series):
    """Where supplied, the year and month constrain the possible event interval."""
    ok = series.str.len().isin([4, 7])
    left = dates(
        series.where(ok, "") + series.str.len().map({4: "-01-01", 7: "-01"}).fillna("")
    )
    stamp = pd.to_datetime(left, origin="1960-01-01", unit="D")
    end = stamp + pd.offsets.MonthEnd()
    end = end.where(series.str.len().ne(4), stamp + pd.offsets.YearEnd())
    require(left.notna().equals(ok), "Unexpected partial date")
    right = (end - pd.Timestamp("1960-01-01")).dt.days
    return left.fillna(float("-inf")), right.fillna(float("inf"))


def first(frame, when, criteria):
    return when.loc[criteria].groupby(frame.loc[criteria, KEY]).min()


INPUTS = {
    "s1": "SITEID AGEGR1 PHASE RAND1FL RANDFL MULENRFL SAFFL SAF1FL VAX101 VAX101DT VAX101TM VAX102 VAX102DT VAX201DT TRT01P UNBLNDDT BDCSRDT STCSRDT RANDDT DTHDT EVALEFFL AAI1EFFL AAI2EFFL HIVFL DVSTDT EOSDCDT EOSDCRS EXCRIT1 EXCRIT6 EXCRIT7 EXCRIT10 TR01SDT RSEXSAF CDECASE",
    "ae": "AESTDTC AESTDY AESER AECAT",
    "addv": "DVSEQ DVDECOD DVCAT DVSTDTC CAPE ASTDT",
    "dv": "DVSEQ DVDECOD DVCAT DVSTDTC DVTERM",
    "suppdv": "QNAM IDVARVAL QVAL",
    "ie": "IETESTCD IECAT",
    "sv": "SVSTDTC SVENDTC",
    "suppdm": "QNAM QVAL",
    "adc19ef": "PARAMCD AVAL AVALC ADT PDRMUFL ASTDT AENDT ILD1FL FILOCRFL NMPDOCFL PDP27FL ILD27FL",
}


def clocks(q, ae, cases, origin):
    """Earliest calendar event per person. Do not impute partial dates."""
    s = q.copy()
    s["start"] = s[origin]
    e = ae.join(
        s[["start", "VAX101DT", "VAX101TM"]],
        on=KEY,
        how="inner",
        validate="many_to_one",
    )
    a = dates(e.AESTDTC)
    require(a.notna().equals(e.AESTDTC.str.len().isin([10, 16])), "Unexpected AE date")
    eligible = a.ge(e.start)
    event = e.AECAT.eq("ADVERSE EVENT")
    serious = e.AESER.eq("Y")
    require((~serious | event).all(), "Check category of serious events")
    stamp = pd.to_datetime(e.AESTDTC, format="%Y-%m-%dT%H:%M", errors="coerce")
    earlier = a.eq(e.VAX101DT) & (stamp.dt.hour * 3600 + stamp.dt.minute * 60).lt(
        e.VAX101TM
    )
    for k, criterion in {
        "ae": event,
        "sae": serious,
        "ae_plus_reactions": event | e.AECAT.eq("REACTOGENICITY"),
        "medication_errors": e.AECAT.eq("MEDICATION ERROR"),
        "ae_without_earlier_times": event & ~earlier,
        "ae_earlier_time": event & earlier,
    }.items():
        s[k] = first(e, a, eligible & criterion)
    unknown = e.loc[a.isna()]
    lo, hi = partial_ranges(unknown.AESTDTC)
    for k, criterion in {"ae_upper": event, "sae_upper": serious}.items():
        # A partial date can contribute at most one affected person and must
        # overlap the requested interval. Keep the point estimate separate.
        earliest_possible = pd.concat([unknown.start, lo], axis=1).max(axis=1)
        extra = first(
            unknown,
            earliest_possible,
            criterion.loc[unknown.index] & hi.ge(unknown.start),
        )
        s[k] = pd.concat([s[k.removesuffix("_upper")], extra], axis=1).min(axis=1)
    z = cases.join(s[["start"]], on=KEY, how="inner", validate="many_to_one")
    require(
        z.loc[z.AVALC.eq("POS"), "ADT"].notna().all(), "Positive onset date missing"
    )
    case = z.PARAMCD.eq("C19ONST")
    for k, criterion in {
        "cases": case & z.AVALC.eq("POS"),
        "severe": z.PARAMCD.eq("SEVCONST") & z.AVALC.eq("POS"),
        "unresolved_illness": case & z.AVALC.isin(["UNK", "IND"]),
    }.items():
        s[k] = first(z, z.ADT, z.ADT.ge(z.start) & criterion)
    s["deaths"] = s.DTHDT
    return s


def row(s, window, group, arm="vac"):
    start = s.start
    end = s.STCSRDT if window == "all" else s.BDCSRDT
    if WINDOWS[window] is not None:
        end = end.clip(upper=start + WINDOWS[window])
    require(start.notna().all() and end.ge(start).all(), "Invalid observation period")
    out = {"window": window, "group": group, "n": pair(s, arm=arm)}
    for k in (
        "cases",
        "severe",
        "unresolved_illness",
        "ae",
        "ae_upper",
        "ae_plus_reactions",
        "medication_errors",
        "ae_without_earlier_times",
        "ae_earlier_time",
        "sae",
        "sae_upper",
        "deaths",
    ):
        # ADC19EF does not cover the open-label period. Undosed participants
        # have no ADC19EF surveillance time. Retain the available count.
        if k in ("cases", "severe", "unresolved_illness") and (
            window == "all" or group == "itt"
        ):
            out[k] = None
            out["available_" + k] = pair(s, s[k].between(start, end), arm)
        else:
            out[k] = pair(s, s[k].between(start, end), arm)
    if out["cases"] is not None:
        out["cases_if_unresolved_positive"] = pair(
            s,
            s.cases.between(start, end) | s.unresolved_illness.between(start, end),
            arm,
        )
    out["days"] = values(s, end - start + 1, arm)
    out["case_days"] = (
        values(s, end.where(~s.cases.between(start, end), s.cases) - start + 1, arm)
        if out["cases"] is not None
        else None
    )
    if WINDOWS[window] is not None:
        out["early_censors"] = pair(
            s, end.lt(start + WINDOWS[window]) & ~s.deaths.between(start, end), arm
        )
    return out


def exclusions(s):
    """Table 12 reasons are overlapping, independently assessed flags."""
    vaccine = s.vac
    wrong = (
        s.VAX101.eq("")
        | s.VAX102.eq("")
        | s.VAX101.str.startswith("BNT162b2").ne(vaccine)
        | s.VAX102.str.startswith("BNT162b2").ne(vaccine)
    )
    reasons = {
        "eligibility": s.EXCRIT1.ne(""),
        "oversight": s.RSEXSAF.str.contains("lack of PI oversight"),
        "assignment_or_spacing": wrong | ~(s.VAX102DT - s.VAX101DT).between(19, 42),
        "early_unblinding": s.UNBLNDDT.lt(s.VAX102DT + 7),
        "important_by_day7": s.EXCRIT6.str.contains("within 7 days"),
    }
    return pd.DataFrame(reasons, index=s.index)


def flow(r):
    reasons = exclusions(r)
    counts = reasons.sum(axis=1)
    mismatch = counts.gt(0).ne(r.EVALEFFL.eq("N"))
    return {
        "randomized": pair(r),
        "dosed": pair(r, r.VAX101DT.notna()),
        "all_available_dose1": pair(r, r.AAI1EFFL.eq("Y")),
        "all_available_dose2": pair(r, r.AAI2EFFL.eq("Y")),
        "evaluable": pair(r, r.EVALEFFL.eq("Y")),
        "excluded": pair(r, r.EVALEFFL.eq("N")),
        **{c: pair(r, reasons[c]) for c in reasons},
        "multiple_reasons": pair(r, counts.gt(1)),
        "joint_early_unblind_and_important": pair(
            r, reasons.early_unblinding & reasons.important_by_day7
        ),
        "unexplained_exclusion": pair(r, mismatch & r.EVALEFFL.eq("N")),
        "evaluable_despite_reason": pair(r, mismatch & r.EVALEFFL.eq("Y")),
    }


def deviations(raw, s):
    dv = raw["dv"]
    addv = raw["addv"]
    supp = raw["suppdv"].loc[lambda t: t.QNAM.eq("CAPE")].copy()
    supp["DVSEQ"] = pd.to_numeric(supp.IDVARVAL, errors="raise").astype(float)
    cols = [KEY, "DVSEQ"]

    def key(t):
        return unique_index(t, cols).sort_index()

    common = ["DVCAT", "DVDECOD", "DVSTDTC"]
    require(
        key(dv)[common].equals(key(addv)[common]),
        "Deviation keys, dates or categories differ",
    )
    require(key(supp).QVAL.equals(key(addv).CAPE), "CAPE differs")
    v = dv.join(
        s[["vac", "BDCSRDT", "start", "DVSTDT", "AGEGR1", "EXCRIT6"]],
        on=KEY,
        how="inner",
        validate="many_to_one",
    )
    when = dates(v.DVSTDTC)
    require(when.notna().all(), "Partial deviation date")
    ip = v.DVCAT.eq("Important")
    important = v[ip]

    def people(rows):
        return pair(s, s.index.isin(rows[KEY]))

    adult = v.AGEGR1.ne("12-15 Years")
    product = v.DVDECOD.eq("Investigational Product")
    related = adult & ip & product & v.EXCRIT6.str.contains("within 7 days")
    linked = related & when.eq(v.DVSTDT)
    including_untimed = v[related]
    unsuited = linked & v.DVTERM.str.contains("deemed not suitable for use", case=False)
    incorrect = linked & v.DVTERM.str.contains(
        "did not receive correct dose", case=False
    )
    blind = when.between(v.start, v.BDCSRDT)
    audit = {
        "all_release_rows_verified": len(dv),
        "dosed_rows": pair(v),
        "any": people(v),
        "important_rows": pair(important),
        "important_people": people(important),
        "important_blind": people(v[ip & blind]),
        "important_after_blind": people(v[ip & when.gt(v.BDCSRDT)]),
        "important_before_dose": people(v[ip & when.lt(v.start)]),
        "categories": {
            c or "Uncoded": people(g) for c, g in important.groupby("DVDECOD")
        },
        "product_any_date_16plus": people(including_untimed),
        "product_on_deviation_date_16plus": people(v[linked]),
        "unsuitable_product_16plus": people(v[unsuited]),
        "incorrect_dose_16plus": people(v[incorrect]),
        "ie_subjects": people(raw["ie"]),
    }
    cluster = s.UNBLNDDT.eq(s.start + 8)
    dosing_error = ip & v.DVTERM.str.contains(
        "did not receive correct dose", case=False
    )
    on_dose_day = dosing_error & when.eq(v.start)
    affected = s.index.isin(v.loc[on_dose_day, KEY])
    cluster_records = v.loc[on_dose_day & v[KEY].isin(s.index[cluster])]
    audit["day8"] = {
        "n": pair(s, cluster),
        "dose_day_incorrect_dose": pair(s, cluster & affected),
        "incorrect_dose_rows": pair(cluster_records),
        "uncoded_incorrect_dose_rows": pair(
            cluster_records, cluster_records.DVDECOD.eq("")
        ),
        "medication_error_record_on_day0": pair(
            s, cluster & s.medication_errors.eq(s.start)
        ),
        "sites": int(s.loc[cluster, "SITEID"].nunique()),
        "distinct_dose_dates": int(s.loc[cluster, "start"].nunique()),
        "no_second_dose": pair(s, cluster & s.VAX102DT.isna()),
        "second_dose_after_unblind": pair(s, cluster & s.VAX102DT.gt(s.UNBLNDDT)),
        "early_unblinding_reason": pair(s, cluster & s.UNBLNDDT.lt(s.VAX102DT + 7)),
        "outside_evaluable": pair(s, cluster & s.EVALEFFL.eq("N")),
        "retained_in_safety": pair(s, cluster & s.SAFFL.eq("Y")),
        "retained_in_all_available": pair(s, cluster & s.AAI1EFFL.eq("Y")),
    }
    return audit, {
        "day8": cluster,
        "any_incorrect_dose": s.index.isin(v.loc[dosing_error, KEY]),
        "important": s.index.isin(important[KEY]),
        "unsuitable_16plus": s.index.isin(v.loc[unsuited, KEY]),
        "incorrect_dose_16plus": s.index.isin(v.loc[incorrect, KEY]),
    }


def followup(raw, s):
    lost = s.EOSDCRS.eq("LOST TO FOLLOW-UP")
    withdrawn = s.EOSDCRS.str.startswith("WITHDRAWAL")
    visits = raw["sv"]
    last_visit = dates(visits.SVSTDTC).groupby(visits[KEY]).max().reindex(s.index)
    ended = s.EOSDCDT.le(s.BDCSRDT)
    unblind = s.UNBLNDDT.notna()
    require(
        s.loc[unblind, "UNBLNDDT"].eq(s.loc[unblind, "BDCSRDT"] + 1).all(),
        "Unblinding boundary changed",
    )
    require(~s.VAX201DT.le(s.BDCSRDT).any(), "Crossover inside blind")
    require(
        ~s.DTHDT.gt(s.STCSRDT).any() and ~s.DTHDT.lt(s.start).any(),
        "Death outside follow-up",
    )
    return {
        "unblinded": pair(s, unblind),
        "unblinded_day0_13": pair(s, s.UNBLNDDT.between(s.start, s.start + 13)),
        "unblinded_day0_27": pair(s, s.UNBLNDDT.between(s.start, s.start + 27)),
        "unblinded_before_dose2_or_no_second": pair(
            s, unblind & (s.VAX102DT.isna() | s.UNBLNDDT.lt(s.VAX102DT))
        ),
        "crossover": pair(s, s.VAX201DT.notna()),
        "lost": pair(s, lost),
        "lost_blind": pair(s, lost & ended),
        "withdrawn": pair(s, withdrawn),
        "withdrawn_blind": pair(s, withdrawn & ended),
        "discontinued_for_deviation": pair(s, s.EOSDCRS.eq("PROTOCOL DEVIATION")),
        "discontinued_for_ae": pair(s, s.EOSDCRS.eq("ADVERSE EVENT")),
        "last_recorded_visit_before_blind_end_30d": pair(
            s, last_visit.lt(s.BDCSRDT - 30)
        ),
        "no_dated_visit": pair(s, last_visit.isna()),
        "deaths_after_unblinding": pair(s, s.DTHDT.ge(s.UNBLNDDT)),
        "deaths_on_or_after_crossover": pair(s, s.DTHDT.ge(s.VAX201DT)),
        "first_case_on_unblind_date": pair(s, s.cases.eq(s.UNBLNDDT)),
        "median_blind_days": [
            float((s.BDCSRDT - s.start + 1).loc[s.vac.eq(k)].median())
            for k in (True, False)
        ],
        "blind_end_reasons": {
            k: pair(s, mask)
            for k, mask in {
                "unblinding": unblind,
                "study_discontinued": ~unblind & ended,
                "administrative": ~unblind & ~ended,
            }.items()
        },
    }


def replication(raw, s):
    z = raw["adc19ef"]
    st = unique_index(z[z.PARAMCD.eq("ST1PDA")]).reindex(s.index)
    require(
        st.ASTDT.eq(s.start).all() and st.AENDT.le(s.BDCSRDT + 1).all(),
        "Check protocol surveillance",
    )
    pos = z[z.PARAMCD.eq("C19ONST") & z.AVALC.eq("POS")].copy()
    first_dose = pos[pos.FILOCRFL.eq("Y") & pos.ILD1FL.eq("Y")]
    adult = s.AGEGR1.ne("12-15 Years")
    eligible = s.AAI1EFFL.eq("Y") & s.HIVFL.eq("N") & adult
    included = s.index.isin(first_dose[KEY])
    risk = eligible & st.AVAL.gt(0) & (st.PDRMUFL.eq("N") | included)
    event = pair(s, eligible & included)
    person_days = values(s, st.AVAL.where(risk, 0))
    ve = 1 - (event[0] / person_days[0]) / (event[1] / person_days[1])
    later = pos[
        pos.FILOCRFL.eq("Y")
        & pos.ILD27FL.eq("Y")
        & pos.PDP27FL.eq("Y")
        & pos.NMPDOCFL.eq("Y")
    ]
    target = s.EVALEFFL.eq("Y") & s.HIVFL.eq("N") & s.index.isin(later[KEY])
    cde = raw["suppdm"]
    flag = cde[cde.QNAM.eq("CDECASE")].pipe(unique_index).QVAL.reindex(s.index)
    require(flag.eq(s.CDECASE).all(), "Clinical endpoint flags differ")
    delta = pos.join(s[["start", "vac", "BDCSRDT", "UNBLNDDT"]], on=KEY, how="inner")
    m = s.cases.between(s.start, s.BDCSRDT)
    excluded = s.EVALEFFL.eq("N")
    predose2 = s.VAX102DT.isna() | s.cases.lt(s.VAX102DT)
    return {
        "before_second_or_none": pair(s, m & predose2),
        "excluded_before_second_or_none": pair(s, m & excluded & predose2),
        "excluded_first_28_days": pair(s, m & excluded & s.cases.lt(s.start + 28)),
        "table20_16plus": {
            "n": pair(s, eligible),
            "cases": event,
            "at_risk": pair(s, risk),
            "days": person_days,
            "thousand_years": [round(d / 365250, 5) for d in person_days],
            "reported_thousand_years": [8.155, 7.874],
            "incidence_rate_efficacy_percent": round(100 * ve, 3),
            "excluded_for_unknown_or_missing": pair(
                s, eligible & st.PDRMUFL.eq("Y") & ~included
            ),
            "positive_despite_unknown_or_missing": pair(
                s, eligible & st.PDRMUFL.eq("Y") & included
            ),
        },
        "primary_case_flags_all_ages": pair(s, target),
        "primary_case_flags_16plus": pair(s, target & adult),
        "cdecase": pair(s, flag.eq("Y")),
        "cdecase_first_case_on_unblind_date": pair(
            s, flag.eq("Y") & s.cases.eq(s.UNBLNDDT)
        ),
        "same_day_not_flagged_after_dose": pair(
            delta, delta.ADT.eq(delta.start) & delta.ILD1FL.ne("Y")
        ),
        "positive_onsets_after_blind": pair(delta, delta.ADT.gt(delta.BDCSRDT)),
        "missing_st1pda": pair(s, st.AVAL.isna()),
        "nonpositive_st1pda": pair(s, st.AVAL.le(0)),
    }


def audit(raw):
    a = raw["s1"].pipe(unique_index)
    a = a[a.PHASE.ne("Phase 1") & a.RANDFL.eq("Y")].copy()
    require(
        a.TRT01P.str.startswith("BNT162b2").eq(a.TRT01P.ne("Placebo")).all(),
        "Check assignment",
    )
    a["vac"] = a.TRT01P.str.startswith("BNT162b2")
    require(a.RAND1FL.eq("N").eq(a.MULENRFL.eq("Y")).all(), "Check multiple enrollment")
    r = a[a.RAND1FL.eq("Y")]
    exposed = a[a.VAX101DT.notna()].copy()
    require(exposed.TR01SDT.eq(exposed.VAX101DT).all(), "Conflicting start dates")
    exposed["actual"] = exposed.VAX101.str.startswith("BNT162b2")
    full = clocks(exposed, raw["ae"], raw["adc19ef"], "VAX101DT")
    s = full[full.RAND1FL.eq("Y")]
    itt = clocks(r, raw["ae"], raw["adc19ef"], "RANDDT")
    actual = s[s.VAX101.ne("")]
    groups = {
        "all": s,
        "in": s[s.EVALEFFL.eq("Y")],
        "out": s[s.EVALEFFL.eq("N")],
        "itt": itt,
    }
    rows = [row(subset, w, g) for w in WINDOWS for g, subset in groups.items()]
    checks = [row(actual, w, "as_received", "actual") for w in WINDOWS] + [
        row(full, w, "multi") for w in WINDOWS
    ]
    deviations_report, extra = deviations(raw, s)
    masks = {
        **dict(exclusions(s).items()),
        **extra,
        "outside_safety": s.SAFFL.ne("Y"),
        "outside_saf1": s.SAF1FL.ne("Y"),
        "outside_all_available": s.AAI1EFFL.ne("Y"),
        "HIV": s.HIVFL.eq("Y"),
        "missing_product": s.VAX101.eq(""),
        "one_dose": s.VAX102DT.isna(),
        "unknown_or_no_positive_surveillance": s.index.isin(
            raw["adc19ef"].loc[
                lambda t: t.PARAMCD.eq("ST1PDA") & (t.PDRMUFL.eq("Y") | t.AVAL.le(0)),
                KEY,
            ]
        ),
    }
    subsets = [
        row(s[mask], w, g) for g, mask in masks.items() for w in ["blind", "all"]
    ]
    ae = raw["ae"].join(
        s[["vac", "start", "VAX101TM"]], on=KEY, how="inner", validate="many_to_one"
    )
    when = dates(ae.AESTDTC)
    require(
        when.isna().eq(ae.AESTDY.isna()).all()
        and (when - ae.start + when.ge(ae.start).astype(int))
        .dropna()
        .eq(ae.AESTDY.dropna())
        .all(),
        "Inconsistent AE day",
    )
    adult = r[r.AGEGR1.ne("12-15 Years")]
    t = pd.to_datetime(ae.AESTDTC, format="%Y-%m-%dT%H:%M", errors="coerce")
    early = when.eq(ae.start) & (t.dt.hour * 3600 + t.dt.minute * 60).lt(ae.VAX101TM)
    require(ae.loc[early, "AESER"].eq("N").all(), "Check predose serious records")
    return {
        "trial": "C4591001 · Phase 2/3 · S1 · 13 March 2021",
        "order": ["BNT162b2", "Placebo"],
        "rows": rows,
        "sensitivities": checks,
        "subsets": subsets,
        "flow": {
            "all_randomized_records": pair(a),
            "multiple_enrollments": pair(a, a.MULENRFL.eq("Y")),
            "no_dose_date": pair(r, r.VAX101DT.isna()),
            "no_dose_date_blinded_days": values(
                r, (r.BDCSRDT - r.RANDDT + 1).where(r.VAX101DT.isna(), 0)
            ),
            "no_dose_date_with_case_surveillance": pair(
                r,
                r.VAX101DT.isna()
                & r.index.isin(
                    raw["adc19ef"].loc[lambda t: t.PARAMCD.eq("ST1PDA"), KEY]
                ),
            ),
            "blank_product_with_date": pair(s, s.VAX101.eq("")),
            "different_product": pair(actual, actual.vac.ne(actual.actual)),
            "delayed_dose1": pair(s, s.start.gt(s.RANDDT)),
            "all_ages": flow(r),
            "table12_16plus": flow(adult),
            "dosed": flow(s),
        },
        "deviations": deviations_report,
        "followup": followup(raw, s),
        "replication": replication(raw, s),
        "ae_dates": {
            "day0_earlier_clock_time_rows": pair(ae, early),
            "day0_earlier_serious_rows": pair(ae, early & ae.AESER.eq("Y")),
            "incomplete_rows": pair(ae, when.isna()),
            "incomplete_serious_rows": pair(ae, when.isna() & ae.AESER.eq("Y")),
            "predose_rows": pair(ae, when.lt(ae.start)),
            "day0_ae_without_time": pair(
                ae,
                when.eq(ae.start)
                & ae.AECAT.eq("ADVERSE EVENT")
                & ae.AESTDTC.str.len().eq(10),
            ),
        },
        "methods": METHODS,
        "sources": [
            {
                "title": "FDA clinical review · pp. 40–41 and 51–52",
                "url": "https://www.fda.gov/media/152256/download#page=40",
            },
            {
                "title": "Analysis reviewer guide · C4591001 S1",
                "url": "https://phmpt.org/wp-content/uploads/2022/03/125742_S1_M5_c4591001-A-adrg.pdf",
            },
            *[
                {
                    "title": f"Pfizer C4591001 · FDA S1 · {v['domain']}",
                    "url": BOX + v["reference"],
                }
                for v in manifest().values()
            ],
        ],
        "inputs": manifest(),
    }


METHODS = {
    "population": "S1 ADSL phase 2/3 participants aged 12 and over. Use RAND1FL=Y to remove records marked as multiple enrollments. All dosed means VAX101DT present and equal to TR01SDT. Keep three unnamed products, six first-dose assignment mismatches, the separate HIV cohort and participants with investigator oversight concerns. Assign by TRT01P. No adjustment for age or prior infection.",
    "groups": "in uses EVALEFFL=Y. out includes every other dated first injection, with no exclusion for protocol or safety flags. These are post-randomization groups. Earlier illness, withdrawal or death can themselves prevent a second injection and affect evaluability. Neither subgroup is a randomized estimate of treatment effect.",
    "itt": "Start instead at RANDDT for all RAND1FL records. No dose date exists for 109 people and none has ST1PDA surveillance. Keep their available records without inventing post-injection time. Efficacy is unavailable for the complete randomized population. Values labelled available are only the records found.",
    "sensitivity": "as_received uses VAX101, dropping unnamed products. multi returns the 12 multiple enrollment records to the assigned groups. This counts enrollment records and cannot be interpreted as distinct people.",
    "time": "Each daily window starts on the index calendar date inclusive and ends on the last named day or BDCSRDT if earlier. blind ends at BDCSRDT, the day before recorded unblinding where present. all ends at STCSRDT, including open follow-up and placebo crossover through 13 March 2021. days is the sum of inclusive days under these cutoffs. early_censors excludes deaths. Neither date guarantees active contact. No extrapolation beyond the filing.",
    "illness": "Count distinct people with ADC19EF C19ONST AVALC=POS and ADT in the window, without requiring the first-occurrence, prior infection, evaluability or no-deviation flags. SEVCONST identifies severe illness. case_days counts inclusive days to first such case or censor, whichever came first. Calendar day 0 includes one illness marked as not after injection. ADC19EF cannot establish illness incidence during open follow-up. Unresolved illness counts dated unknown or indeterminate results. The scenario adding them to confirmed cases is a stress test, not a diagnosis.",
    "events": "Count people with exact AE.AESTDTC onsets by calendar date, AECAT=ADVERSE EVENT. AESER=Y defines serious. Medication errors and solicited reactions are different categories. ae_plus_reactions adds the reaction category present in AE only. Death uses DTHDT regardless of cause. The file measures recorded events, with different collection periods for serious and nonserious events. An observed event need not be related to vaccination.",
    "timing": "ae_without_earlier_times drops time-stamped onsets before VAX101TM on the first injection date. Equal times or missing times remain. ae_upper and sae_upper add distinct people with any incomplete date compatible with the window using the recorded year or month. A blank date is unconstrained. These are bounds from dates alone, not bounds on underreporting.",
    "deviations": "Compare DV with ADDV on participant, sequence, category, coded term and start date. Verify CAPE against SUPPDV. Count people in overlapping categories. Important deviations include immunogenicity-related findings not used to exclude efficacy cases. IE counts records of eligibility criteria separately. SV measures recorded visit starts only. It cannot verify loss of contact between visits.",
    "eligibility": "Reconstruct reasons from EXCRIT1, RSEXSAF, dose products compared with assignment, missing products, a dose gap outside 19–42 days, UNBLNDDT before dose 2 plus seven days, and EXCRIT6 containing within 7 days. All are overlapping. The FDA Table 12 comparison uses AGEGR1 and includes the HIV cohort. This recovers 240 versus 58. The narrative reports 240 versus 60, which is the all-age count. This numerical explanation does not establish how the text was drafted.",
    "product": "Within the age 16+ efficacy deviation group, link an important investigational product deviation to ADSL.DVSTDT by exact date. The unsuitable product and incorrect dose subgroups use the recorded DVTERM. The FDA review discusses temperature excursions and dilution. Individual error mechanisms cannot be verified from these terms alone.",
    "day8": "Exploratory review of the unblinding-day cluster. Every member had a medication error in AE and an important wrong-dose deviation in DV on the injection date. Include one blank DVDECOD using DVTERM. The 54 matching rows describe 52 participants at one site on one dose date. The records do not independently establish who learned the assignment, why or whether blinding had broken earlier.",
    "replication": "Table 20 sensitivity uses age 16+, AAI1EFFL=Y, HIVFL=N, first positive C19ONST with FILOCRFL and ILD1FL. Reconstruct surveillance with positive ST1PDA AVAL and PDRMUFL=N or a qualifying case. This retrospective rule reproduces case and at-risk counts. The placebo time in thousands of person-years rounds to 7.873 rather than the reported 7.874. Its exact derivation remains unresolved. The separate post-dose-2 case reconstruction uses FILOCRFL, ILD27FL, PDP27FL, NMPDOCFL and EVALEFFL with HIVFL=N, checked against CDECASE totals. Counts can include illness on the day of unblinding.",
}

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("inputs", nargs="+", type=Path)
    dirs = cli.parse_args().inputs
    print(
        json.dumps(
            audit({key: read(dirs, key, cols) for key, cols in INPUTS.items()}),
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
    )
