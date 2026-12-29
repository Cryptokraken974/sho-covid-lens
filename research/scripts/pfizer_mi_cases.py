"""Verify the two hospitalization records from the all-negative diary audit.

python -m scripts.pfizer_mi_cases RESTRICTED > data/trial-integrity/pfizer_mi_cases.json
Only a broad age band, relative calendar days and selected facts are released.
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from scripts.pfizer_assessments import read_diaries
from scripts.pfizer_day0 import KEY, ROOT, dates, read, require, unique_index
from scripts.pfizer_serious_narratives import (
    SUPPORT_SHA256,
    check_rows,
    cohort,
    pages_for,
)

MH = {
    "bytes": 159604960,
    "sha256": "65c923f80ebd97bbe314fa0bdf89bdb7e8b359114423597a120b93edf55361a5",
}
MI = "Acute myocardial infarction"
FALL = "Fall"
WHY = {"coronary": "three vessel disease", "fall": "fall", "injury": "hypotension"}


def relative_minutes(onset, ref_time, offset):
    start = pd.to_datetime(onset, format="%Y-%m-%dT%H:%M", errors="raise")
    return offset * 1440 + start.dt.hour * 60 + start.dt.minute - ref_time / 60


def validate_reasons(z, injury):
    reasons = {
        "coronary": z.at[MI, "AERELTXT"],
        "fall": z.at[FALL, "AERELTXT"],
        "injury": injury.AERELTXT,
    }
    require(
        {k: v.strip().lower() for k, v in reasons.items()} == WHY,
        "Alternate cause fields changed",
    )
    require(
        injury.AESER == "N"
        and injury.AESTDTC == z.at[FALL, "AESTDTC"]
        and injury[KEY] == z.at[FALL, KEY],
        "Separate injury linkage",
    )


def audit(root):
    folder = root / "pfizer-verification"
    dirs = [root, root / "pfizer-day0", root / "trial-integrity-20261229", folder]
    meta = {k["id"]: k for k in json.loads((ROOT / "files.json").read_text())}
    e = cohort(root)
    cases = e[e.AESER.eq("Y")].copy()
    require(
        len(cases) == cases[KEY].nunique() == 2 and set(cases.AEDECOD) == {MI, FALL},
        "Case count",
    )
    pages = pages_for(folder / "support.pdf", set(cases.SUBJID))
    require(check_rows(cases, pages)[:3] == (2, 2, 0), "Missing supporting case pages")
    base = unique_index(read(dirs, "s1", "SEX VAX101DT VAX102DT VAX102TM VAX102 DTHDT"))
    analysis = read_diaries(
        dirs,
        "adae",
        "AESEQ AETPDOS VAXNO TRT01AN AERELTXT AEOUT AEREL AETOXGR AESHOSP AESLIFE AESTDY AEENDY AEENDTC",
        meta["pfizer-adae"],
    )
    ae = (
        e[e[KEY].isin(cases[KEY])]
        .join(base, on=KEY, validate="m:1")
        .merge(analysis, on=[KEY, "AESEQ"], validate="1:1", how="left")
    )
    extra = read_diaries(
        dirs, "suppae", "IDVAR IDVARVAL QNAM QVAL", meta["pfizer-suppae"]
    )
    alt = extra[extra.QNAM.eq("AERELTXT") & extra.IDVAR.eq("AESEQ")].copy()
    alt["AESEQ"] = pd.to_numeric(alt.IDVARVAL)
    ae = ae.merge(
        alt[[KEY, "AESEQ", "QVAL"]], on=[KEY, "AESEQ"], validate="1:1", how="left"
    )
    require(ae.QVAL.eq(ae.AERELTXT).all(), "SUPPAE and ADAE disagree")
    z = unique_index(ae[ae.AESER.eq("Y")], "AEDECOD")
    injury = ae[ae.AEDECOD.eq("Skin laceration")]
    require(len(injury) == 1, "Injury match")
    validate_reasons(z, injury.iloc[0])
    require(
        z.at[MI, "AETERM"].upper() == "NON-STEMI"
        and z.at[MI, "TRT01AN"] == 8
        and z.at[FALL, "TRT01AN"] == 9
        and z.at[MI, "VAX102"].startswith("BNT162b2")
        and z.at[FALL, "VAX102"].lower() == "placebo",
        "Check products",
    )
    require(
        z.AGE.between(70, 79).all() and z.SEX.eq("M").all(), "Check demographic band"
    )
    require(z.VAXNO.eq(2).all() and z.VAX102DT.eq(z.ref).all(), "Dose mismatch")
    offset = dates(z.AESTDTC) - z.VAX102DT
    elapsed = relative_minutes(z.AESTDTC, z.VAX102TM, offset)
    require(
        offset.eq(1).all()
        and elapsed.eq(z.AETPDOS).all()
        and (dates(z.AESTDTC) - z.VAX101DT + 1).eq(z.AESTDY).all(),
        "Check event timing",
    )
    require(
        z.AESHOSP.eq("Y").all()
        and z.AEREL.eq("NOT RELATED").all()
        and z.AEOUT.eq("RECOVERED/RESOLVED").all(),
        "Check outcome",
    )
    mh = read_diaries(dirs, "mh", "MHDECOD MHENRTPT", MH)
    for name, row in z.iterrows():
        histories = mh[mh[KEY].eq(row[KEY])]
        source = " ".join(pages[row.SUBJID])
        require(
            all(t.lower() in source for t in histories.MHDECOD),
            "Medical history mismatch",
        )
        current = set(histories.loc[histories.MHENRTPT.eq("ONGOING"), "MHDECOD"])
        require("Type 2 diabetes mellitus" in current, "Baseline mismatch")
        if name == MI:
            require(
                {
                    "Arteriosclerosis coronary artery",
                    "Hyperlipidaemia",
                    "Essential hypertension",
                }
                <= current,
                "Cardiac history mismatch",
            )
        else:
            require("Hypotension" in current, "History mismatch")

    return {
        "checked": len(z),
        "dose": 2,
        "calendar_day": 1,
        "age_band": "70–79",
        "sex": "Male",
        "both_hospitalized": True,
        "both_resolved": True,
        "alternate_reason_verified": True,
        "history_checked": True,
        "heart_attack": {
            "product": "BNT162b2",
            "term": "Non-ST-elevation myocardial infarction",
            "grade": int(z.at[MI, "AETOXGR"]),
            "rough_hours": round(elapsed.at[MI] / 60),
            "attribution": "The investigator cited three-vessel coronary disease.",
        },
        "fall": {
            "product": "Placebo",
            "term": "Fall",
            "grade": int(z.at[FALL, "AETOXGR"]),
            "rough_hours": round(elapsed.at[FALL] / 60),
            "attribution": "The explanation repeats the event name. Hypotension is entered on the separate injury record.",
        },
        "sha256": {
            "support": SUPPORT_SHA256,
            "history": MH["sha256"],
            "supplement": meta["pfizer-suppae"]["sha256"],
        },
        "methods": [
            "Link serious events from the missed-week cohort to the actual product, study day, analysis timing, specific causality fields and reported medical history. Require agreement with both supporting profiles. The case profiles, event files and histories come from the same sponsor.",
            "Elapsed time uses the recorded injection and onset clocks. Day 0 means the injection date. Hours shown here are rounded to the nearest hour. Exact ages, individual histories and patient identifiers are withheld.",
        ],
        "sources": [
            {
                "title": "Pfizer C4591001 · six-month clinical study report, serious events by term",
                "url": "https://icandecide.org/wp-content/uploads/2023/04/125742_S1_M5_5351_c4591001-interim-mth6-report-body-1.pdf#page=248",
            },
            {
                "title": "WHO · assessment of causality after immunization",
                "url": "https://iris.who.int/bitstream/handle/10665/340802/9789241516990-eng.pdf#page=19",
            },
        ],
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("restricted", type=Path)
    print(json.dumps(audit(cli.parse_args().restricted), indent=2, ensure_ascii=False))
