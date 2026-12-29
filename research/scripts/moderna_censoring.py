"""Reproduce the P301 S3 Part A per-protocol event sets from private clinical files.

Use Python 3.11+ with pandas, pyreadstat and jmp_convert. Supply ADEFF.xpt,
ADTTEA.xpt, IS.xpt, MB.xpt and ADSL.jmp, in that order. Print aggregate JSON only.
"""

import argparse
import hashlib
import json
from pathlib import Path

import jmp_convert
import pandas as pd
import pyreadstat

RELEASE = "https://fdahhs.ent.box.com/s/3psctdrfhsuz9cmyzufi57z78faps9d9/file/"
FILES = {
    "ADEFF": (
        "2204342603932",
        "116f2a83db5f73c2eb6f2c81f982fb0b27bf4bce09d8604924e17457b2125d61",
    ),
    "ADTTEA": (
        "2204342515132",
        "3d38419f96b3fbd2ed001f3e5dfac42b967fb5cc4488ac8ba8a82349154fd6d3",
    ),
    "IS": (
        "2204342630332",
        "2278ce343eb9093b5503a62fd5b01819d3821dadee6cadab6230ca08fa963a5f",
    ),
    "MB": (
        "2204342572732",
        "46e468b9bed54e9f0564c731793cc504f28a21ed67c7d29853f753028dd689ce",
    ),
    "ADSL": (
        "2204343316732",
        "55a6f0ec8fcc6000861156ddd3517b6450593503f3ec8b498c8b09253e2e31ef",
    ),
}
SOURCES = {
    "Moderna Additional ADaM Variables definition, 4 May 2021, pp. 19–20, ADTTEA.CNSR": RELEASE
    + "2204342433532",
    "P301 Part A plan, pp. 40–41, Table 2": "https://cdn.clinicaltrials.gov/large-docs/27/NCT04470427/SAP_001.pdf",
    "FDA review, Tables 15 and 20": "https://www.fda.gov/media/156342/download",
}
ARMS = ["mRNA-1273", "Placebo"]
SCHEDULE = ["Visit 2 Day 29", "Visit 3 Day 57", "Visit 4 Day 209"]
EPOCH = pd.Timestamp("1960-01-01")


def checked_file(path, domain):
    if path.stat().st_mode & 0o077:
        raise ValueError(f"{domain} must be a private file")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != FILES[domain][1]:
            raise ValueError(f"Unexpected {domain} release")
    return path


def read_xpt(path, domain, columns):
    data, _ = pyreadstat.read_xport(
        str(checked_file(path, domain)),
        encoding="LATIN1",
        usecols=["USUBJID", *columns],
        disable_datetime_conversion=True,
    )
    if data.USUBJID.isna().any() or data.USUBJID.eq("").any():
        raise ValueError(f"{domain} has unlinked records")
    return data


def scheduled_tests(path, domain, exceptions):
    """First qualifying positive specimen day. Preserve the documented PCR exception."""
    code, result, date = [domain + k for k in ("TESTCD", "STRESC", "DTC")]
    data = read_xpt(path, domain, [code, result, date, "VISIT"])
    eligible = data[code].eq("SARSCOV2")
    if domain == "IS":
        eligible &= data.VISIT.isin(SCHEDULE) & data[result].eq("Positive")
    else:
        eligible &= data.VISIT.eq(SCHEDULE[0]) & data[result].str.upper().isin(
            ["POSITIVE", "DETECTED"]
        )
        eligible &= ~data.USUBJID.isin(exceptions)
    samples = data.loc[eligible, ["USUBJID", date]].copy()
    # XPT ADT is a SAS day, whereas specimen timestamps are local ISO dates with optional times.
    days = pd.to_datetime(samples[date].str[:10], format="%Y-%m-%d", errors="raise")
    if days.isna().any():
        raise ValueError("Missing qualifying specimen date")
    samples["day"] = (days - EPOCH).dt.days
    return samples.groupby("USUBJID").day.min()


def counts(data):
    if not data.index.is_unique or not data.TRT01P.isin(ARMS).all():
        raise ValueError("Check endpoint uniqueness and treatment arms")
    return [int(data.TRT01P.eq(arm).sum()) for arm in ARMS]


def mismatch(left, right, include_date=False):
    """Participant or participant-date symmetric differences within each arm."""

    def members(data, arm):
        arm_rows = data[data.TRT01P.eq(arm)]
        if include_date:
            return set(zip(arm_rows.index, arm_rows.ADT, strict=True))
        return set(arm_rows.index)

    return [len(members(left, arm) ^ members(right, arm)) for arm in ARMS]


def build(adeff, adttea, immunology, microbiology, adsl):
    subject = jmp_convert.read_jmp(checked_file(adsl, "ADSL")).to_pandas()
    subject = subject.set_index("USUBJID")
    if not subject.index.is_unique or subject.index.isna().any():
        raise ValueError("Check ADSL linkage")
    subject = subject[subject.PPROTFL.eq("Y")].copy()
    for col in ("DTHDT", "EOSDT", "EFFCODT", "DOSE2DT"):
        subject[col] = (pd.to_datetime(subject[col], errors="raise") - EPOCH).dt.days
    if subject[["EFFCODT", "DOSE2DT"]].isna().any().any():
        raise ValueError("Incomplete per-protocol timing")
    subject["stop"] = subject[["DTHDT", "EOSDT", "EFFCODT"]].min(axis=1)
    data = read_xpt(
        adeff,
        "ADEFF",
        [
            "TRT01P",
            "PPROTFL",
            "ANL01FL",
            "APERIOD",
            "PARAMCD",
            "PARCAT1",
            "ADT",
            "DOSE2DT",
            "PCRD29FL",
        ],
    )
    exceptions = data.loc[
        data.PARCAT1.eq("DERIVED PER SAP")
        & data.PARAMCD.eq("COVIDS")
        & data.PCRD29FL.eq("Y"),
        "USUBJID",
    ]
    serology = scheduled_tests(immunology, "IS", exceptions)
    pcr = scheduled_tests(microbiology, "MB", exceptions)
    earlier = pd.concat([serology, pcr], axis=1).min(axis=1)
    part = data[data.ANL01FL.eq("Y") & data.APERIOD.eq(1)]
    proxy = part[part.PARAMCD.eq("ASYMPINA")].groupby("USUBJID").ADT.min()
    adjudicated = part[
        part.PARCAT1.eq("DERIVED PER ADJUDICATION") & part.PPROTFL.eq("Y")
    ]
    events = read_xpt(adttea, "ADTTEA", ["PARAMCD", "CNSR", "PPROTFL", "TRT01P", "ADT"])
    events = events[events.PPROTFL.eq("Y")]
    endpoints = {}
    for case, code in (("COVIDA", "TTCVDC1"), ("COVIDSVA", "TCVDSVC1")):
        candidates = adjudicated[adjudicated.PARAMCD.eq(case)].set_index("USUBJID")
        reference = events[events.PARAMCD.eq(code)].set_index("USUBJID")
        if not reference.index.is_unique or not candidates.index.is_unique:
            raise ValueError("Duplicate endpoint rows")
        if (
            set(reference.index) != set(subject.index)
            or not reference.CNSR.isin([0, 1]).all()
        ):
            raise ValueError("Incomplete adjudicated time-to-event population")
        if not reference.TRT01P.eq(subject.TRT01P.reindex(reference.index)).all():
            raise ValueError("Treatment assignment differs between ADSL and ADTTEA")
        baseline = subject.loc[candidates.index]
        if (
            candidates.ADT.isna().any()
            or not candidates.DOSE2DT.eq(baseline.DOSE2DT).all()
            or not candidates.TRT01P.eq(baseline.TRT01P).all()
        ):
            raise ValueError("Check ADEFF timing or assignment")
        window = candidates[candidates.ADT.ge(baseline.DOSE2DT + 14)]
        eligible = window[window.ADT.le(baseline.stop.reindex(window.index))]
        provisional = window[~window.ADT.gt(proxy.reindex(window.index))]
        retained = eligible[~eligible.ADT.gt(earlier.reindex(eligible.index))]
        target = reference[reference.CNSR.eq(0)]
        endpoints[case] = {
            "adttea_code": code,
            "before_window": counts(candidates),
            "from_day_14_after_dose_2": counts(window),
            "through_earliest_cutoff": counts(eligible),
            "after_prior_asymptomatic_proxy": counts(provisional),
            "proxy_discordant_memberships": mismatch(provisional, target),
            "after_scheduled_test_rules": counts(retained),
            "adttea": counts(target),
            "discordant_memberships": mismatch(retained, target),
            "discordant_member_date_pairs": mismatch(
                retained, target, include_date=True
            ),
        }
    return {
        "trial": "mRNA-1273-P301 S3, blinded Part A",
        "arms": ARMS,
        "per_protocol_subjects": counts(subject),
        "endpoints": endpoints,
        "rule": (
            "For per-protocol adjudicated cases, count events from 14 days after dose 2 through the earliest "
            "of death, study end or efficacy cutoff. Censor for earlier positive Elecsys tests at days 29, 57 "
            "or 209, or earlier positive PCR at day 29 unless the SAP-derived COVIDS record has PCRD29FL=Y."
        ),
        "comparison": (
            "The proxy removes events after an earlier ASYMPINA. The scheduled-test rule uses dated IS and MB "
            "measurements. Discordance counts the symmetric difference with the ADTTEA event set per arm."
        ),
        "limits": (
            "This reproduces event selection and dates from the released files. It does not independently "
            "adjudicate illness, verify non-event censor dates, estimate hazard ratios or evaluate safety. "
            "The efficacy time window does not remove any early safety outcomes."
        ),
        "sources": SOURCES,
        "files": {
            name: {"url": RELEASE + key, "sha256": sha}
            for name, (key, sha) in FILES.items()
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in FILES:
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            build(*[getattr(args, name) for name in FILES]),
            indent=2,
            ensure_ascii=False,
        )
    )
