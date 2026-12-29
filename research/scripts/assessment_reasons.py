"""Audit Moderna P301 S3 missing assessments before blinded deaths.

From research run python -m scripts.assessment_reasons PRIVATE_DIRECTORY.
Use the private input layout of moderna_day0, with SUPPDV in moderna-assessments.
The extra XPT files may be in trial-integrity-20261229 or moderna-assessments.
Only the aggregate JSON goes to stdout.
"""

import argparse
import hashlib
import io
import json
import struct
import subprocess
import tempfile
from pathlib import Path

import jmp_convert
import numpy as np
import pandas as pd
import pyreadstat

from scripts.moderna_day0 import (
    DAY,
    INPUTS,
    RELEASE,
    iso,
    load,
    pair,
    require,
    subjects,
)

BASE = Path(__file__).resolve().parents[1] / "data/trial-integrity"
KEY = ["USUBJID", "DVSEQ"]
LABELS = {
    "P07.01": "Blood sample missed",
    "P07.02": "Insufficient serum volume",
    "P07.03": "At least two consecutive diary days missed",
    "P07.04": "Entire post-dose diary missed",
    "P07.05": "Samples missed during 28-day follow-up of suspected COVID-19",
    "P07.06": "Nasopharyngeal swab missed",
    "P07.07": "Saliva collection missed",
    "P07.08": "Saliva missed after confirmed infection",
    "P07.09": "Sample date or time missing",
    "P07.10": "30-minute diary incomplete",
    "P08.13": "Missed tests during follow-up of suspected COVID-19",
}
SUPP = (
    "2204342620732",
    "19c53724c705a8aefc018df544ea549899d06123bbc4d4b32b563c4bfa9fd5d8",
)
FILE_INDEX = {
    row["id"].removeprefix("moderna-p301-s3-"): (
        row["reference"],
        row["sha256"],
        row["report"]["rows"],
    )
    for row in json.loads((BASE / "files.json").read_text())
    if row["id"] in {"moderna-p301-s3-" + name for name in ("mb", "is", "adar", "vs")}
}


FILE_INDEX["face"] = (
    "2204342503132",
    "78b3253eebd219ebfb64bf37e69dc035c3f6e3853bcc9c88d09c44dfdcaaa459",
    4833176,
)


def locate(root, name):
    for base in (root, root / "trial-integrity-20261229", root / "moderna-assessments"):
        for suffix in ("", ".zst"):
            path = base / (name + suffix)
            if path.is_file():
                require(not path.stat().st_mode & 0o077, "Restrict file permissions")
                return path
    raise FileNotFoundError(name)


def subset(root, name, people):
    """Stream fixed-width XPORT v5 observations, retaining only the nine people."""
    path = locate(root, f"moderna-p301-s3-{name}.xpt")
    _, digest, count = FILE_INDEX[name]
    h = hashlib.sha256()
    cmd = ["zstd", "-qdc", str(path)] if path.suffix == ".zst" else ["cat", str(path)]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        header = proc.stdout.read(64000)
        h.update(header)
        start = header.index(b"HEADER RECORD*******NAMESTR") + 80
        end = header.index(b"HEADER RECORD*******OBS")
        fields = [
            struct.unpack_from(">HHHH8s", header, i)
            for i in range(start, end - 139, 140)
        ]
        idx = [v[4].strip() for v in fields].index(b"USUBJID")
        width = sum(v[2] for v in fields)
        pos = sum(v[2] for v in fields[:idx])
        size = fields[idx][2]
        keys = [key.encode().ljust(size) for key in set(people)]
        out = io.BytesIO()
        out.write(header[: end + 80])
        part = header[end + 80 :]
        rows = 0
        while True:
            n = len(part) // width
            if n:
                rows += n
                ids = np.ndarray(
                    (n,), dtype=f"S{size}", buffer=part, offset=pos, strides=(width,)
                )
                out.write(
                    np.frombuffer(part, dtype=f"V{width}", count=n)[
                        np.isin(ids, keys)
                    ].tobytes()
                )
                part = part[n * width :]
            buf = proc.stdout.read(8 * 1024 * 1024)
            if not buf:
                break
            h.update(buf)
            part += buf
    require(
        proc.returncode == 0
        and rows == count
        and len(part) < 80
        and not part.strip()
        and h.hexdigest() == digest,
        f"Unexpected {name} file",
    )
    out.write(b" " * ((-out.tell()) % 80))
    out.seek(0)
    return pyreadstat.read_xport(
        out, encoding="LATIN1", disable_datetime_conversion=True
    )[0]


def check_deviations(root, p, v, f):
    dv = load(root, "dv", ["DVSEQ", "DVTERM", "DVSTDTC", "DVSCAT"])
    linked = dv.merge(v, on=KEY + ["DVTERM", "DVSTDTC", "DVSCAT"], validate="1:1")
    require(len(linked) == len(v), "DV linkage")
    path = locate(root, "moderna-p301-s3-suppdv.jmp")
    raw = (
        subprocess.check_output(["zstd", "-qdc", str(path)])
        if path.suffix == ".zst"
        else path.read_bytes()
    )
    require(hashlib.sha256(raw).hexdigest() == SUPP[1], "SUPPDV digest")
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work) / "private.jmp"
        tmp.touch(mode=0o600)
        tmp.write_bytes(raw)
        s = jmp_convert.read_jmp(tmp).to_pandas()
    require(s.IDVAR.eq("DVSEQ").all(), "SUPPDV linkage")
    s["DVSEQ"] = pd.to_numeric(s.IDVARVAL)
    joined = v.merge(
        s.pivot(index=KEY, columns="QNAM", values="QVAL").reset_index(),
        on=KEY,
        validate="1:1",
        suffixes=("", "_raw"),
    )
    require(
        len(joined) == len(v) and joined.DVSIG.eq(joined.DVSIG_raw).all(),
        "SUPPDV classification",
    )
    z = joined[joined.died]
    require(
        set(s.merge(f, on=KEY).QNAM) == {"DECSRTNL", "SEVDES", "DVSIG"},
        "Review additional rationale text",
    )
    require(
        z.DECSRTNL.str.contains(r"(?i)agree").all() and z.DECSRTNL.nunique() == 6,
        "Recheck six decision notes",
    )
    reviewed = pd.to_datetime(
        z.DECSRTNL.str.extract(r"^(\d\d[A-Za-z]{3}\d{2,4})", expand=False),
        format="mixed",
    )
    dates = pd.to_datetime(
        joined.DECSRTNL.str.extract(r"^(\d\d[A-Za-z]{3}\d{2,4})", expand=False),
        format="mixed",
        errors="coerce",
    )
    died = p.DTHDT.between(p.TR01SDT, p.stop)

    def by_end(mask):
        flagged = p.index.isin(joined.loc[mask, "USUBJID"])
        return {
            "people": pair(p.TRT01P, flagged),
            "deaths": pair(p.TRT01P, flagged & died),
        }

    on_time = dates.le(joined.USUBJID.map(p.stop))
    before_death = joined.USUBJID.map(p.DTHDT).isna() | dates.lt(
        joined.USUBJID.map(p.DTHDT)
    )
    consistent = dates.ge(joined.day) & dates.ge(joined.USUBJID.map(p.TR01SDT))
    timing = {
        "method": "Use the date prefixed to each SUPPDV decision rationale. Count each person once if any qualifying review meets the cutoff. The stricter window retains survivors and requires review before death for those who died. These dates reflect review, not first knowledge. Participants had unequal time to accumulate a review.",
        "dated_flags": int(dates.notna().sum()),
        "undated_flags": int(dates.isna().sum()),
        "undated_people": pair(
            p.TRT01P, p.index.isin(joined.loc[dates.isna(), "USUBJID"])
        ),
        "review_before_deviation": int(dates.lt(joined.day).sum()),
        "by_blind_end": by_end(on_time),
        "also_before_death": by_end(on_time & before_death),
        "also_after_or_on_deviation_and_dose": by_end(
            on_time & before_death & consistent
        ),
    }
    before = f.day.lt(f.USUBJID.map(p.DTHDT))
    after = reviewed.gt(z.USUBJID.map(p.DTHDT))
    people = p[p.index.isin(f.USUBJID)]
    excluded = people[people.PPROTFL.ne("Y")]
    return {
        "timing": timing,
        "dv_matches": len(linked),
        "suppdv_matches": len(joined),
        "minor_include_all": int(
            joined.SEVDES.eq("99 - Include in all analyses (minor PD)").sum()
        ),
        "duplicates_person_code_day": int(
            f.duplicated(["USUBJID", "code", "day"]).sum()
        ),
        "dated_before_death": int(before.sum()),
        "severity_agreements": len(z),
        "decision_dates_after_death": int(after.sum()),
        "decision_dates_after_cutoff": int(
            reviewed.gt(z.USUBJID.map(p.CUTOFFDT)).sum()
        ),
        "per_protocol": len(people) - len(excluded),
        "excluded_missing_dose_two": int(
            excluded.PPEREAS.str.contains("Did not receive Vaccination #2").sum()
        ),
        "why": "All 12 decision notes record agreement between PPD and Moderna. None explains why an assessment was missed. The dates in these notes refer to review, not necessarily when staff first knew of a gap.",
        "classification": "The significance field says SIGNIFICANT. The separate severity instruction says to retain the record in all analyses as a minor deviation. Other eligibility criteria still apply.",
    }


def samples(f, mb, serum):
    specs = {
        "P07.01": "SERUM",
        "P07.05": "SWABBED MATERIAL",
        "P07.06": "SWABBED MATERIAL",
        "P07.07": "SALIVA",
    }
    lab = f[f.code.isin(specs)]
    available = 0
    parallel = 0
    for t in lab.itertuples():
        d, pre = (serum, "IS") if t.code == "P07.01" else (mb, "MB")
        w = d[
            d.USUBJID.eq(t.USUBJID)
            & iso(d[pre + "DTC"]).eq(t.day)
            & d[pre + "SPEC"].eq(specs[t.code])
        ]
        result = (
            w[pre + "TESTCD"].eq("SARSCOV2")
            & w[pre + "STRESC"].fillna("").ne("")
            & w[pre + "STAT"].eq("")
        ).any()
        available += int(result)
        parallel += int(result and w[pre + "STAT"].eq("NOT DONE").any())
    omitted = mb[
        mb.USUBJID.isin(lab.USUBJID)
        & mb.MBSTAT.eq("NOT DONE")
        & mb.MBSPEC.eq("SALIVA")
        & iso(mb.MBDTC).isna()
    ]
    return {
        "flags": len(lab),
        "people": int(lab.USUBJID.nunique()),
        "same_day_result": available,
        "same_day_result_and_not_done": parallel,
        "undated_saliva_not_done": len(omitted),
        "undated_saliva_negative_reason": int(
            omitted.MBREASND.eq("COVID-19 NEGATIVE").sum()
        ),
        "method": "Match on person and deviation date, using serum for a blood flag, swabbed material for suspected illness or a swab flag, and saliva for a saliva flag. Count nonblank SARS-CoV-2 results in IS or MB.",
        "limit": "A result can come from a different specimen or visit. One swab date also has a separate not-done record. Undated saliva records give some reasons for noncollection, but cannot be tied to a specific deviation.",
    }


def diary(p, f, ad, vs, face):
    diary = f[f.code.isin(["P07.03", "P07.10"])]
    ad = ad[
        (ad.FAEVAL.eq("STUDY SUBJECT") | ad.PARAMCD.eq("FEVER"))
        & ad.AVALC.fillna("").ne("")
    ]
    raw_gaps = []
    raw_clinic = []
    gaps = []
    counts = []
    doses = []
    vitals = 0
    temperature = 0
    check = {"TEMP", "SYSBP", "DIABP", "PULSE", "RESP"}
    for t in diary.itertuples():
        if t.code == "P07.03":
            dose = int(t.DVTERM.lower().split("post dose ")[1][0])
        else:
            dose = 2 if t.day == p.loc[t.USUBJID, "DOSE2DT"] else 1
        day = p.loc[t.USUBJID, "DOSE2DT" if dose == 2 else "TR01SDT"]
        require(day + 6 * DAY < p.loc[t.USUBJID, "DTHDT"], "Death before end of diary")
        a = ad[ad.USUBJID.eq(t.USUBJID) & ad.ATPTREF.eq(f"Vaccination {dose}")]
        clinic = a.ATPT.str.contains("30 MINUTES")
        raw = face[
            face.USUBJID.eq(t.USUBJID)
            & face.FATPTREF.eq(f"DOSE {dose}")
            & face.FASTAT.eq("NOT DONE")
        ]
        missing = raw.FATPT.map(
            lambda val: 0 if "30 MINUTES" in val else int(val.split(",")[0][4:])
        )
        temperatures = vs[
            vs.USUBJID.eq(t.USUBJID)
            & vs.VSTPTREF.eq(f"DOSE {dose}")
            & vs.VSCAT.eq("REACTOGENICITY")
            & vs.VSSTAT.eq("NOT DONE")
        ]
        temp = temperatures.VSTPT.map(
            lambda val: 0 if "30 MINUTES" in val else int(val.split(",")[0][4:])
        )
        if t.code == "P07.03":
            days = {int(s.split(",")[0][4:]) for s in a.loc[~clinic, "ATPT"]}
            gaps.append(set(range(1, 8)) - days)
            doses.append(dose)
            raw_gaps.append(
                {
                    i
                    for i in range(1, 8)
                    if int(missing.eq(i).sum()) == 10 and temp.eq(i).any()
                }
            )
        else:
            require(t.day == day, "30-minute dose ambiguous")
            counts.append(int(a.loc[clinic, "PARAMCD"].nunique()))
            raw_clinic.append(int(missing.eq(0).sum() + temp.eq(0).sum()))
            b = vs[
                vs.USUBJID.eq(t.USUBJID)
                & iso(vs.VSDTC).eq(day)
                & vs.VSSTRESC.fillna("").ne("")
            ]
            vitals += int(
                check.issubset(set(b.loc[b.VSTPT.eq("POST-DOSE"), "VSTESTCD"]))
            )
            temperature += int(
                (b.VSTPT.str.contains("30 MINUTES") & b.VSTESTCD.eq("TEMP")).any()
            )
    return {
        "flags": len(diary),
        "people": int(diary.USUBJID.nunique()),
        "daily_by_dose": [doses.count(i) for i in [1, 2]],
        "expected_home_days": 7 * len(gaps),
        "source_confirmed_home_days": sum(
            len(g & r) for g, r in zip(gaps, raw_gaps, strict=True)
        ),
        "source_clinic_items_not_done": sum(raw_clinic),
        "source_method": "Cross-check each absent home day against ten symptom entries in FACE and the temperature in VS, all explicitly marked NOT DONE. Check those same eleven items for each 30-minute flag. FACE does not provide an omission reason field.",
        "empty_home_days": sum(map(len, gaps)),
        "confirmed_consecutive_gaps": sum(any(d + 1 in g for d in g) for g in gaps),
        "clinic_flags": len(counts),
        "clinic_no_reaction_entries": counts.count(0),
        "clinic_partial_reaction_entries": sum(0 < c < 11 for c in counts),
        "post_dose_vital_sets": vitals,
        "clinic_temperature_present": temperature,
        "method": "The protocol describes a supervised 30-minute diary check followed by seven home entries starting on the dosing day. Use the dose in P07.03 and match P07.10 to the dose date. Count participant-reported symptoms and temperature in ADAR. Exclude investigator records and medication use.",
        "limit": "A diary gap does not establish that observation was skipped. Vital signs include blood pressure, pulse, respiration and temperature. A post-dose label alone cannot establish the exact duration of observation.",
    }


def build(root):
    d = subjects(root)
    p = d[d.RANDFL.eq("Y") & d.DOSE1FL.eq("Y")]
    died = p.DTHDT.between(p.TR01SDT, p.stop)
    dv = load(
        root, "addv", ["APERIOD", "DVSIG", "DVTERM", "DVSCAT", "DVSEQ", "DVSTDTC"]
    )
    v = dv[
        dv.USUBJID.isin(p.index)
        & dv.APERIOD.eq(1)
        & dv.DVSIG.eq("SIGNIFICANT")
        & dv.DVSCAT.eq("Missing Endpoint Assessments")
    ].copy()
    v["day"] = iso(v.DVSTDTC)
    v["code"] = v.DVTERM.str[:6]
    v["died"] = v.USUBJID.isin(p.index[died])
    f = v[v.died]
    flag = p.index.isin(v.USUBJID)
    require(f.USUBJID.nunique() == 9 and set(v.code) == set(LABELS), "Review cohort")
    extra = {k: subset(root, k, f.USUBJID) for k in FILE_INDEX}
    inputs = {k: INPUTS[k][1:] for k in ("adsl", "dm", "dv", "addv")}
    inputs["suppdv"] = SUPP
    inputs.update({k: v[:2] for k, v in FILE_INDEX.items()})
    return {
        "order": ["mRNA-1273", "Placebo"],
        "scope": "P301 S3. Randomized, dosed participants. Deaths from the first dose through the recorded blinded period end or 26 March 2021, whichever comes first. The subgroup uses significant Part A missing endpoint assessment flags. Counts by code overlap.",
        "people": pair(p.TRT01P, flag),
        "deaths": pair(p.TRT01P, died & flag),
        "flags": len(v),
        "flags_in_deaths": len(f),
        "people_by_flag_count": {
            str(k): int(n)
            for k, n in f.groupby("USUBJID").size().value_counts().sort_index().items()
        },
        "codes": {
            code: {
                "label": LABELS[code],
                "flags": len(q),
                "people": pair(p.TRT01P, p.index.isin(q.USUBJID)),
                "flags_in_deaths": int(q.died.sum()),
                "deaths": int(q[q.died].USUBJID.nunique()),
            }
            for code, q in v.groupby("code")
        },
        "review": check_deviations(root, p, v, f),
        "diary": diary(p, f, extra["adar"], extra["vs"], extra["face"]),
        "samples": samples(f, extra["mb"], extra["is"]),
        "interpretation": "These are gaps in solicited reaction diaries and specimen collection. The nine deaths themselves have recorded dates. The subgroup is defined after randomization. Its arm split alone cannot establish cause, intent or a treatment effect.",
        "sources": [
            {
                "title": "Moderna P301 protocol, amendment 10, p. 96. Later description of the Part A diary schedule",
                "url": "https://cdn.clinicaltrials.gov/large-docs/27/NCT04470427/Prot_000.pdf#page=96",
            },
            *[
                {
                    "title": f"FDA release · Moderna P301 S3 · {k.upper()}",
                    "url": RELEASE + data[0],
                }
                for k, data in inputs.items()
            ],
        ],
        "sha256": {k: data[1] for k, data in inputs.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(build(parser.parse_args().root), indent=2, ensure_ascii=False))
