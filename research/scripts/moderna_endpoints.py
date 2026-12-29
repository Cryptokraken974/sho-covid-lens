"""Reproduce aggregate ADEFF event counts. Run with three private XPT paths in order S80, S5, S3.

Uses only the disclosure editions named by SHA-256. These are endpoint numerators,
not rates, unique studies, treatment effects or causal contrasts. Day 14 after dose
two is the protocol window for this efficacy comparison only. No safety interval
or vaccination status is reclassified. Program prints only aggregate counts.
"""

import argparse
import hashlib
import json
from pathlib import Path

import pyreadstat

PINS = {
    "S80": "feb27d791b968d19892040cb857c15a7e0bc2d6ac5c82b1024f157514d3bb2b2",
    "S5": "e4a7bcc37b749a846ae68fdb0d5f6ce69636931f6616fda57228505903e751c2",
    "S3": "116f2a83db5f73c2eb6f2c81f982fb0b27bf4bce09d8604924e17457b2125d61",
}
ADJUDICATED = {
    "S5": "51325787d8915708eb4fb7bc59a9efe5f70f51efafed0af21671c5d0d44d9e47",
    "S80": "00aa3d64788d7358df70eb9837e61cae2d020c8b04a925e93cb4a80c1d04dda2",
    "S3": "3d38419f96b3fbd2ed001f3e5dfac42b967fb5cc4488ac8ba8a82349154fd6d3",
}
SOURCES = {
    "FDA interim and primary EUA": "https://www.fda.gov/media/144673/download",
    "FDA final blinded analysis, Tables 15 and 20": "https://www.fda.gov/media/156342/download",
    "FDA regulatory summary, Table 7": "https://www.fda.gov/media/155931/download#page=19",
    "P301 Part A plan, pp. 40-41": "https://cdn.clinicaltrials.gov/large-docs/27/NCT04470427/SAP_001.pdf",
}
ARMS = ["mRNA-1273", "Placebo"]


def counts(rows):
    if rows.USUBJID.isna().any() or not rows.TRT01P.isin(ARMS).all():
        raise ValueError("Check endpoint identifiers or arm definitions")
    if not rows.USUBJID.is_unique:
        raise ValueError("Check repeated same-endpoint records")
    return [int((rows.TRT01P == arm).sum()) for arm in ARMS]


def adjudicated(path, edition):
    if path.stat().st_mode & 0o077:
        raise ValueError("Keep clinical source files private")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != ADJUDICATED[edition]:
            raise ValueError("Unexpected adjudicated time-to-event file")
    data, _ = pyreadstat.read_xport(
        str(path),
        encoding="LATIN1",
        usecols=["USUBJID", "PPROTFL", "CNSR", "PARAMCD", "TRT01P"],
        disable_datetime_conversion=True,
    )
    return data[data.PPROTFL.eq("Y") & data.CNSR.eq(0)]


def summarize(path, edition, adttea=None):
    if path.stat().st_mode & 0o077:
        raise ValueError("Keep clinical source files private")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != PINS[edition]:
            raise ValueError("Unexpected disclosure edition")
    fields = ["USUBJID", "PPROTFL", "ANL01FL", "PARAMCD", "TRT01P", "ADT", "DOSE2DT"]
    if edition == "S3":
        fields.append("APERIOD")
    data, _ = pyreadstat.read_xport(
        str(path), encoding="LATIN1", usecols=fields, disable_datetime_conversion=True
    )
    part = data[data.ANL01FL.eq("Y")]
    if edition == "S3":
        part = part[part.APERIOD.eq(1)]
    earlier = part[part.PARAMCD.eq("ASYMPINA")].groupby("USUBJID").ADT.min()
    report = {}
    if adttea is not None:
        events = adjudicated(adttea, edition)
    for code in ("COVIDA", "COVIDSVA"):
        rows = part[part.PPROTFL.eq("Y") & part.PARAMCD.eq(code)]
        if rows[["ADT", "DOSE2DT"]].isna().any().any():
            raise ValueError("Endpoint timing unavailable")
        window = rows[(rows.ADT - rows.DOSE2DT).ge(14)]
        later = window.ADT.gt(window.USUBJID.map(earlier))
        report[code] = {
            "before_window": counts(rows),
            "from_day_14_after_dose_2": counts(window),
            "after_prior_asymptomatic_proxy": counts(window[~later]),
        }
        if adttea is not None:
            codes = (
                ("TTCVDC1", "TCVDSVC1") if edition == "S3" else ("TTCVD1", "TTCVDSE1")
            )
            test = codes[code == "COVIDSVA"]
            expected = events[events.PARAMCD.eq(test)]
            discrepancy = []
            retained = window[~later]
            for arm in ARMS:
                left = set(retained.loc[retained.TRT01P.eq(arm), "USUBJID"])
                right = set(expected.loc[expected.TRT01P.eq(arm), "USUBJID"])
                discrepancy.append(len(left ^ right))
            report[code].update(
                adttea_code=test,
                adttea=counts(expected),
                discordant_memberships=discrepancy,
            )
    return report


def build(paths, adttea=None):
    return {
        "arms": ARMS,
        "sources": SOURCES,
        "endpoint_codes": {
            "COVIDA": "Adjudicated COVID-19",
            "COVIDSVA": "Adjudicated severe COVID-19",
        },
        "rule": "ANL01FL=Y and PPROTFL=Y. S3 also requires APERIOD=1. Use ADT minus DOSE2DT of at least 14 days. The last column also excludes events strictly after an earlier ASYMPINA in that release and period.",
        "limit": "Earlier ASYMPINA is a proxy for censoring. Agreement does not reconstruct all scheduled testing dates, censoring, denominators, event adjudication, adjusted hazard ratios or safety outcomes.",
        "release_counts": {
            edition: summarize(path, edition, adj)
            for edition, path, adj in zip(
                PINS, paths, adttea or [None] * 3, strict=True
            )
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("adeff", nargs=3, type=Path, help="S80 S5 S3 in order")
    parser.add_argument(
        "--adttea", nargs=3, type=Path, help="Optional ADTTEA files in the same order"
    )
    args = parser.parse_args()
    print(json.dumps(build(args.adeff, args.adttea), indent=2))
