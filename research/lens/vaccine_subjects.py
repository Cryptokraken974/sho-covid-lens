"""Replay aggregate checks on restricted FDA public disclosures, without publishing rows.

Run from repository root with the five original files in the private directory below:
    uv run --python 3.12 --with pyreadstat --with pandas python lens/vaccine_subjects.py

The source dates in micro.json are PHMPT production dates. The ZIP member names
and hashes identify the exact files. JMP is verified but not decoded. De-identified
trial datasets can contain sensitive combinations. Never serve this directory.
"""

import hashlib
import json
from pathlib import Path

import pandas as pd
import pyreadstat

PRIVATE = Path.home() / ".covid-lens-inputs"
DOSSIER = Path(__file__).resolve().parents[1] / "data/dossiers/micro.json"


def verify():
    sources = json.loads(DOSSIER.read_text())["sources"]
    required = {
        "pfizer-s1.xpt",
        "pfizer-s6.xpt",
        "moderna-dm.xpt",
        "moderna-adeff.xpt",
        "moderna-adsl.jmp",
    }
    if {s["file"] for s in sources} != required or len(sources) != len(required):
        raise ValueError("Unexpected source list")
    if PRIVATE.is_symlink() or PRIVATE.stat().st_mode & 0o077:
        raise PermissionError("Use a private directory with mode 0700")
    for s in sources:
        path = PRIVATE / s["file"]
        if path.is_symlink() or path.stat().st_mode & 0o077:
            raise PermissionError("Use private files with mode 0600")
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        if path.stat().st_size != s["bytes"] or digest != s["sha256"]:
            raise ValueError(f"Unexpected data in {path.name}")
    return len(sources)


def read(name):
    frame, _ = pyreadstat.read_xport(
        str(PRIVATE / f"{name}.xpt"),
        disable_datetime_conversion=True,
        output_format="pandas",
        encoding="LATIN1",
    )
    return frame


def counts(frame, condition):
    # Explicit labels keep the order fixed even in datasets with zero events.
    groups = frame.loc[condition].groupby("TRT01P").size()
    return [
        int(groups.get("BNT162b2 Phase 2/3 (30 mcg)", 0) + groups.get("mRNA-1273", 0)),
        int(groups.get("Placebo", 0)),
    ]


def pfizer():
    first = read("pfizer-s1").set_index("USUBJID").sort_index()
    later = read("pfizer-s6").set_index("USUBJID").sort_index()
    if not first.index.is_unique or not later.index.is_unique:
        raise ValueError("Nonunique participant IDs")
    if not first.index.equals(later.index):
        raise ValueError("Different subject sets")
    common = first.columns.intersection(later.columns)
    report = {
        "unique_records_per_release": len(first),
        "columns_per_release_including_key": [first.shape[1] + 1, later.shape[1] + 1],
        "shared_columns_including_key": len(common) + 1,
        "changed_shared_columns": sum(not first[k].equals(later[k]) for k in common),
    }
    del later
    p = first[first.PHASE.ne("Phase 1") & first.RANDFL.eq("Y")]
    multi = p.MULENRFL.eq("Y")
    report.update(
        {
            "phase23_randomized": len(p),
            "unique_randomization_numbers": p.RANDNO.nunique(),
            "multiple_enrollment": counts(p, multi),
            "multiple_enrollment_flags": {
                k: counts(p, multi & p[k].eq("Y"))
                for k in ("RAND1FL", "SAFFL", "SAF2FL", "EVALEFFL", "DTHFL", "CDECASE")
            },
            "all_age_case_flags": counts(p, p.CDECASE.eq("Y")),
            "adolescent_case_flags": counts(
                p, p.CDECASE.eq("Y") & p.AGEGR1.eq("12-15 Years")
            ),
        }
    )

    # Table 12 of FDA's March 13 cutoff review, ages 16+ excluding multiple enrollment.
    a = p[p.RAND1FL.eq("Y") & p.AGEGR1.ne("12-15 Years")]
    out = a.EVALEFFL.eq("N")
    rules = pd.DataFrame(
        {
            "eligibility": a.EXCRIT1.ne(""),
            "site": a.RSEXSAF.ne(""),
            "doses": a.INCL7FL.eq("N"),
            "early_disclosure": a.UNBLNDDT.lt(a.VAX102DT + 7),
            "deviations": a.EXCRIT6.str.contains("within 7 days post Dose 2"),
        }
    )
    sole = rules.sum(axis=1).eq(1)
    interval = a.VAX102DT - a.VAX101DT
    outside = interval.notna() & ~interval.between(19, 42)
    order = pd.DataFrame(
        {
            "consent_after_dose": a.RFICDT.gt(a.VAX101DT),
            "consent_after_randomization": a.RFICDT.gt(a.RANDDT),
            "randomization_after_dose": a.RANDDT.gt(a.VAX101DT),
        }
    )
    report["age16plus"] = {
        "randomized": counts(a, a.RAND1FL.eq("Y")),
        "case_flags": counts(a, a.CDECASE.eq("Y")),
        "excluded": counts(a, out),
        "any_reason": {k: counts(a, rules[k]) for k in rules},
        "sole_reason": {k: counts(a, rules[k] & sole) for k in rules},
        "multiple_reasons": counts(a, rules.sum(axis=1).gt(1)),
        "classification_discrepancies": (out != rules.any(axis=1)).sum(),
        "disclosure_date_flag_discrepancies": (
            rules.early_disclosure
            != a.EXCRIT10.eq("unblinded prior to 7 days post Dose 2")
        ).sum(),
        "outside_interval": outside.sum(),
        "outside_interval_retained": (outside & ~out).sum(),
        "chronology": order.sum().to_dict(),
        "chronology_affected": order.any(axis=1).sum(),
        "chronology_retained": (order.any(axis=1) & ~out).sum(),
    }

    cols = ["AGE", "SEX", "RACE", "ETHNIC", "SITEID", "RANDDT", "VAX101DT", "VAX102DT"]
    exact = cols + ["VAX101TM", "VAX102TM"]
    complete = a.dropna(subset=exact)
    complete = complete[complete[exact].ne("").all(axis=1)]
    report["nonidentifier_profile"] = {
        "complete": len(complete),
        "shared_without_times": complete.duplicated(cols, keep=False).sum(),
        "shared_with_times": complete.duplicated(exact, keep=False).sum(),
    }
    death = a.DTHFL.eq("Y")
    by_censor = death & a.DTHDT.le(a.BDCSRDT)
    cross = a.TR02SDT.notna() & a.TRT02A.eq("BNT162b2 Phase 2/3 (30 mcg)")
    last_dose = a[["VAX101DT", "VAX102DT", "TR02SDT"]].max(axis=1)
    report["death"] = {
        "by_assignment": counts(a, death),
        "after_crossover": counts(a, death & cross),
        "on_or_before_blinded_censor": counts(a, by_censor),
        "by_censor_sensitivity": {
            k: counts(a, by_censor & a[k].eq("Y"))
            for k in ("SAFFL", "SAF1FL", "SAF2FL")
        },
        "separate_subgroup_by_censor": counts(a, by_censor & a.HIVFL.eq("Y")),
        "without_unblinding_date": counts(a, death & a.UNBLNDDT.isna()),
        "by_safety_population": {
            k: counts(a, death & a[k].eq("Y")) for k in ("SAFFL", "SAF1FL", "SAF2FL")
        },
        "inconsistent_date_or_disposition": (
            (death != a.DTHDT.notna()) | (death != a.EOSDCRS.eq("DEATH"))
        ).sum(),
        "dosed_after_death": last_dose.gt(a.DTHDT).sum(),
        "days_after_last_dose_vaccinated": (a.DTHDT - last_dose)[
            death & (a.TRT01P.ne("Placebo") | cross)
        ]
        .agg(["min", "max"])
        .to_dict(),
        "vaccinated_under_62_days": (
            death & (a.TRT01P.ne("Placebo") | cross) & (a.DTHDT - last_dose).lt(62)
        ).sum(),
    }
    return report


def moderna():
    y = read("moderna-dm")
    d = read("moderna-adeff")
    if not y.USUBJID.is_unique:
        raise ValueError("DM contains nonunique participant IDs")
    z = d.merge(y, on="USUBJID", suffixes=("_a", "_d"), how="left", validate="m:1")
    keys = ["SEX", "SITEID", "AGE", "ETHNIC", "RACE", "COUNTRY", "SUBJID"]
    mismatches = pd.DataFrame({k: z[k + "_a"].ne(z[k + "_d"]) for k in keys})
    mismatches["planned"] = z.ARM.str.startswith("Placebo") != z.TRT01P.eq("Placebo")
    mismatches["actual"] = z.ACTARM.str.startswith("Placebo") != z.TRT01A.eq("Placebo")
    death = y.DTHFL.eq("Y")
    for k in ("RFXSTDTC", "RFXENDTC", "DTHDTC", "RFICDTC"):
        y[k] = pd.to_datetime(y[k].str[:10], errors="coerce")
    valid = d[d.ANL01FL.eq("Y")]
    pp = d[d.PPROTFL.eq("Y")].drop_duplicates("USUBJID")
    report = {
        "dm_records": len(y),
        "assigned": y.ARM.ne("").sum(),
        "dosed": y.RFXSTDTC.notna().sum(),
        "last_dose_recorded": y.RFXENDTC.notna().sum(),
        "missing_consent_date": y.RFICDTC.isna().sum(),
        "missing_consent_date_dosed": (y.RFICDTC.isna() & y.RFXSTDTC.notna()).sum(),
        "dose_before_consent": y.RFXSTDTC.lt(y.RFICDTC).sum(),
        "last_before_first": y.RFXENDTC.lt(y.RFXSTDTC).sum(),
        "last_after_death": y.RFXENDTC.gt(y.DTHDTC).sum(),
        "death_date_mismatch": (death != y.DTHDTC.notna()).sum(),
        "death_by_exposure": y[death].groupby("ACTARM").size().to_dict(),
        "efficacy_rows": len(d),
        "efficacy_ids": d.USUBJID.nunique(),
        "efficacy_parameters": d.PARAMCD.nunique(),
        "unmatched_ids": (~d.USUBJID.isin(y.USUBJID)).sum(),
        "discordant_linked_rows": mismatches.any(axis=1).sum(),
        "exact_duplicates": d.duplicated().sum(),
        "repeat_person_parameter_day": d.duplicated(
            ["USUBJID", "PARAMCD", "ADT"]
        ).sum(),
        "repeat_analysis_person_parameter_period": valid.duplicated(
            ["USUBJID", "PARAMCD", "APERIOD"]
        ).sum(),
        "per_protocol_ids_in_adeff": len(pp),
        "dose_intervals": (pp.DOSE2DT - pp.TR01SDT)
        .agg(["min", "max", "count"])
        .to_dict(),
    }
    part = valid[valid.APERIOD.eq(1)]
    covid_death = part[part.PARAMCD.eq("DEATHCVD")]
    report["part_a_covid_death"] = counts(part, part.PARAMCD.eq("DEATHCVD"))
    report["covid_deaths_missing_in_dm"] = (
        ~covid_death.USUBJID.isin(y[death].USUBJID)
    ).sum()
    # Proxy for censoring at an earlier scheduled positive test. Does not fit a Cox model.
    earlier = part[part.PARAMCD.eq("ASYMPINA")].groupby("USUBJID").ADT.min()
    window = part.PPROTFL.eq("Y") & (part.ADT - part.DOSE2DT).ge(14)
    for k in ("COVIDA", "COVIDSVA"):
        rows = part[window & part.PARAMCD.eq(k)]
        report[k] = {
            "uncensored": counts(rows, rows.ADT.notna()),
            "proxy_censored": counts(rows, ~rows.ADT.gt(rows.USUBJID.map(earlier))),
        }
    return report


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "files_verified": verify(),
                "arm_order": ["vaccine", "placebo"],
                "pfizer": pfizer(),
                "moderna": moderna(),
            },
            indent=2,
            default=int,
        )
    )
