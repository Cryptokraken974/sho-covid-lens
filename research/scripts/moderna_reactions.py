"""Audit P301 S3 adverse events and separate solicited reaction tables.

Run python -m scripts.moderna_reactions INPUTS with the seven reviewed files.
Only aggregates leave the calculation. Matching is an exploratory reconstruction.
"""

import argparse
import json
from pathlib import Path

import pandas as pd
from scripts.trial_outcomes import read, read_event

PREFIX = "moderna-p301-s3-"
FIELDS = "ADT PARAMCD ATOXGRN ANL01FL"
KEYS = ["USUBJID", "AESEQ"]
# A coded term can be more specific than the solicited symptom. These are
# proposed mappings, not clinical adjudications or a sponsor crosswalk.
TERMS = {
    "Headache": "HEADACHE",
    "Fatigue": "FATIGUE",
    "Arthralgia": "ARTHRALG",
    "Myalgia": "MYALGIA",
    "Injection site pain": "PAIN",
    "Chills": "CHILLS",
    "Nausea": "NAUSEA",
    "Vomiting": "NAUSEA",
    "Pyrexia": "FEVER",
    "Injection site erythema": "ERYTHDIA",
    "Injection site swelling": "SWELLDIA",
    "Injection site induration": "SWELLDIA",
    "Injection site lymphadenopathy": "LYMPH",
    "Axillary pain": "LYMPH",
}
EXTENDED = {
    **TERMS,
    "Vaccination site pain": "PAIN",
    "Vaccination site erythema": "ERYTHDIA",
    "Vaccination site swelling": "SWELLDIA",
    "Migraine": "HEADACHE",
}
GUIDE = (
    "https://fdahhs.ent.box.com/s/3psctdrfhsuz9cmyzufi57z78faps9d9/file/2204342435932"
)


def without_reuse(candidates):
    """Match interval ends first to the earliest compatible available day.

    Each symptom-day of a given grade is used at most once, even if recorded
    in multiple tables or by multiple evaluators. Multiple days can still be
    observations of one episode.
    """
    used = set()
    events = set()
    ordered = candidates.sort_values(["end", "start", "AESEQ", "ADT"])
    for row in ordered.itertuples(index=False):
        event = (row.USUBJID, row.AESEQ)
        day = (row.USUBJID, row.PARAMCD, row.ADT, row.ATOXGRN)
        if event not in events and day not in used:
            used.add(day)
            events.add(event)
    return len(events)


def match(events, measurements, mapping):
    src = events.assign(PARAMCD=events.AEDECOD.map(mapping))
    data = src.dropna(subset=["PARAMCD"]).merge(measurements, on=["USUBJID", "PARAMCD"])
    positive = data[data.ADT.between(data.start, data.end) & data.ATOXGRN.gt(0)]
    same = positive[positive.ATOXGRN.eq(positive.grade)]
    unique = same.drop_duplicates(KEYS)
    first_week = same[same.table.eq("ADAR")]
    worst = first_week[first_week.ANL01FL.eq("Y")].drop_duplicates(KEYS)
    return {
        "no_term_mapping": int(src.PARAMCD.isna().sum()),
        "positive_in_interval": len(positive.drop_duplicates(KEYS)),
        "same_grade": len(unique),
        "no_same_grade_candidate": len(src) - len(unique),
        "same_grade_without_day_reuse": without_reuse(same),
        "same_grade_in_adar": len(first_week.drop_duplicates(KEYS)),
        "same_grade_in_adarp7d": len(
            same[same.table.eq("ADARP7D")].drop_duplicates(KEYS)
        ),
        "grade_3_same_grade": int(unique.grade.eq(3).sum()),
        "grade_4_same_grade": int(unique.grade.eq(4).sum()),
        "grade_4_worst_in_adar": int(worst.grade.eq(4).sum()),
    }


def audit(folder, first_week=None):
    raw = read(
        folder,
        PREFIX + "ae",
        "AESEQ AESTDTC AEENDTC AECAT AEOUT AESER AETOXGR AEDECOD AETERM AESDTH",
    ).set_index(KEYS)
    analysis = read_event(folder, PREFIX + "adae")
    if not raw.index.is_unique or not analysis.index.is_unique:
        raise ValueError("Check event keys")
    left = raw[~raw.index.isin(analysis.index)]
    reactions = left[left.AECAT.eq("REACTOGENICITY")].copy()
    other = left[left.AECAT.eq("ADVERSE EVENT")]
    if len(reactions) + len(other) != len(left):
        raise ValueError("Additional category needs review")
    supp = read(folder, PREFIX + "suppae", "IDVAR QNAM IDVARVAL QVAL")
    if not supp.IDVAR.eq("AESEQ").all():
        raise ValueError("Check supplemental key")
    supp["AESEQ"] = pd.to_numeric(supp.IDVARVAL, errors="raise")
    supp = supp.set_index(KEYS)
    flags = supp[supp.QNAM.eq("REMOVEFL") & supp.QVAL.eq("Y")]
    medical = supp[supp.QNAM.eq("MAAEFL")].QVAL
    if not flags.index.is_unique or not medical.index.is_unique:
        raise ValueError("Repeated event metadata")
    reactions["attended"] = medical.reindex(reactions.index)
    reactions["grade"] = pd.to_numeric(reactions.AETOXGR, errors="coerce")
    for field, col in [("start", "AESTDTC"), ("end", "AEENDTC")]:
        dates = pd.to_datetime(
            reactions[col].str[:10], format="%Y-%m-%d", errors="raise"
        )
        reactions[field] = (dates - pd.Timestamp("1960-01-01")).dt.days
    if (
        reactions[["start", "end"]].isna().any().any()
        or reactions.start.gt(reactions.end).any()
    ):
        raise ValueError("Unresolved event interval")
    reactions = reactions.reset_index()
    dm = read(folder, "moderna-dm", "RFXSTDTC ACTARMCD").set_index("USUBJID")
    adsl = read(folder, "moderna-adsl", "SAFFL").set_index("USUBJID")
    other = other.reset_index().join(
        dm[["RFXSTDTC", "ACTARMCD"]], on="USUBJID", validate="many_to_one"
    )
    if not other.USUBJID.isin(dm.index).all():
        raise ValueError("Unlinked demographic record")
    blank = (
        other[["AESTDTC", "AEENDTC", "AETERM", "AEDECOD", "AESER"]]
        .fillna("")
        .eq("")
        .all(axis=1)
    )
    no_exposure = other[["RFXSTDTC", "ACTARMCD"]].fillna("").eq("").all(
        axis=1
    ) & ~other.USUBJID.isin(adsl.index)
    if not (blank ^ no_exposure).all():
        raise ValueError("Other unlinked events need review")
    if first_week is None:
        first_week = read(folder, PREFIX + "adar", FIELDS)
    later = read(folder, PREFIX + "adarp7d", FIELDS)
    tables = []
    for name, table in [("ADAR", first_week), ("ADARP7D", later)]:
        tables.append(
            table.loc[
                table.USUBJID.isin(reactions.USUBJID), ["USUBJID", *FIELDS.split()]
            ].assign(table=name)
        )
    measurements = pd.concat(tables, ignore_index=True)
    grade4 = reactions[reactions.grade.eq(4)]
    return {
        "source": GUIDE,
        "unlinked": len(left),
        "flagged_reactions": len(flags),
        "removal_flag_key_disagreements": len(
            set(flags.index) ^ set(reactions.set_index(KEYS).index)
        ),
        "reaction_rows": len(reactions),
        "people": int(reactions.USUBJID.nunique()),
        "medically_attended": int(reactions.attended.eq("Y").sum()),
        "marked_serious": int(reactions.AESER.eq("Y").sum()),
        "resolved": int(reactions.AEOUT.eq("RECOVERED/RESOLVED").sum()),
        "grade_3": int(reactions.grade.eq(3).sum()),
        "grade_4": len(grade4),
        "grade_4_people": int(grade4.USUBJID.nunique()),
        "grade_4_medically_attended": int(grade4.attended.eq("Y").sum()),
        "other_rows": len(other),
        "other_blank_term_dates_and_seriousness": int(blank.sum()),
        "other_no_exposure_date_or_arm_and_absent_from_adsl": int(no_exposure.sum()),
        "primary": match(reactions, measurements, TERMS),
        "expanded_mapping": match(reactions, measurements, EXTENDED),
        "limits": "The linkage compares symptoms, dates, grades and participants. It cannot prove the identity of an episode or inclusion in a particular published analysis. Severity and regulatory seriousness are separate fields.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    print(json.dumps(audit(parser.parse_args().inputs), indent=2))
