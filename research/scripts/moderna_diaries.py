"""Reconcile Moderna P301 S3 early solicited reactions and diary coverage.

Run from research: python -m scripts.moderna_diaries PRIVATE_DIRECTORY
Use input folders from assessment_reasons plus moderna-diaries for ADARSUM.
Stream fixed-width XPORT observations. Keep only grade and observation arrays
in memory. No participant-level output or caches.
"""

import argparse
import hashlib
import json
import struct
import subprocess
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.assessment_reasons import FILE_INDEX, locate
from scripts.moderna_day0 import ARMS, INPUTS, RELEASE, iso, load, require, subjects

FILES = {k: FILE_INDEX[k] for k in ("face", "vs", "adar")}
FILES["adarsum"] = (
    "2204342539132",
    "247d25716bf9eeac4effda507931808567a860ffe79d9c429830d38f6618f359",
    1068202,
)
TIME = [
    "DAY 1, 30 MINUTES AFTER VACCINATION (AT STUDY CLINIC)",
    "DAY 1, AFTER VACCINATION (AT HOME)",
    *[f"DAY {i}" for i in range(2, 8)],
]
# Fixed order of 4 local reactions, 7 systemic reactions, then 3 summary variables.
FACE = [
    "Pain",
    "Erythema",
    "Swelling",
    "Underarm Gland Swelling or Tenderness",
    "Headache",
    "Fatigue",
    "Myalgia",
    "Arthralgia",
    "Nausea/Vomiting",
    "Chills",
    "Fever",
]
ADAR = [
    "PAIN",
    "ERYTHDIA",
    "SWELLDIA",
    "LYMPH",
    "HEADACHE",
    "FATIGUE",
    "MYALGIA",
    "ARTHRALG",
    "NAUSEA",
    "CHILLS",
    "FEVER",
]
SUMMARY = [
    "WPAIN",
    "WERYTH",
    "WSWELL",
    "WLYMPH",
    "WHEAD",
    "WFATIGUE",
    "WMYALGIA",
    "WARTHR",
    "WNAUSEA",
    "WCHILLS",
    "WFEVER",
    "WSLAR",
    "WSSAR",
    "WSAR",
]
FIELDS = {
    "face": "USUBJID FATPTREF FATPT FAOBJ FASTAT FASTRESC FAEVAL FATESTCD FADTC",
    "vs": "USUBJID VSTPTREF VSTPT VSTESTCD VSCAT VSSTAT VSSTRESC",
    "adar": "USUBJID ATPTREF ATPT PARAMCD ATOXGR FAEVAL",
    "adarsum": "USUBJID ATPTREF PARAMCD ATOXGR",
}


def batches(root, key):
    """Read character columns without expanding the full multi-GB tables."""
    filename = f"moderna-p301-s3-{key}.xpt"
    try:
        path = locate(root, filename)
    except FileNotFoundError:
        path = locate(root / "moderna-diaries", filename)
    h = hashlib.sha256()
    rows = 0
    cmd = ["zstd", "-qdc", str(path)] if path.suffix == ".zst" else ["cat", str(path)]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        header = proc.stdout.read(64000)
        h.update(header)
        offset = header.index(b"HEADER RECORD*******NAMESTR") + 80
        end = header.index(b"HEADER RECORD*******OBS")
        fields = [
            struct.unpack_from(">HHHH8s", header, i)
            for i in range(offset, end - 139, 140)
        ]
        names = [v[4].strip().decode() for v in fields]
        width = sum(v[2] for v in fields)
        items = {}
        for k in FIELDS[key].split():
            idx = names.index(k)
            require(fields[idx][0] == 2, f"Expected character field {k}")
            items[k] = (fields[idx][2], sum(v[2] for v in fields[:idx]))
        part = header[end + 80 :]
        while True:
            n = len(part) // width
            if n:
                rows += n
                yield {
                    k: np.ndarray(
                        (n,),
                        dtype=f"S{size}",
                        buffer=part,
                        offset=pos,
                        strides=(width,),
                    ).copy()
                    for k, (size, pos) in items.items()
                }
                part = part[n * width :]
            buf = proc.stdout.read(32 * 1024 * 1024)
            if not buf:
                break
            h.update(buf)
            part += buf
    _, digest, expected = FILES[key]
    require(
        proc.returncode == 0
        and rows == expected
        and len(part) < 80
        and not part.strip()
        and h.hexdigest() == digest,
        f"Unexpected {key} release",
    )


def indices(values, choices):
    return pd.Index([k.encode().ljust(values.itemsize) for k in choices]).get_indexer(
        values
    )


def equals(values, term):
    return values == term.encode().ljust(values.itemsize)


def measurements(root, d):
    n = len(d)
    people = pd.Index([s.encode().ljust(25) for s in d.index])
    # Dose 1 followed by dose 2. Source status 0 absent, 1 not done, 2 observed.
    raw = np.zeros((n * 2, 8, 11), np.uint8)
    # Grade -1 means no graded observation. Keep investigators separate.
    ad = np.full_like(raw, -1, np.int8)
    investigator = np.full_like(ad, -1)
    summary = np.full((n * 2, len(SUMMARY)), -1, np.int8)
    counts = Counter()
    unlinked = set()
    for key in FIELDS:
        pre = {"face": "FA", "vs": "VS", "adar": "A", "adarsum": "A"}[key]
        for b in batches(root, key):
            dose = indices(
                b[pre + "TPTREF"],
                ["Vaccination 1", "Vaccination 2"]
                if pre == "A"
                else ["DOSE 1", "DOSE 2"],
            )
            person = people.get_indexer(b["USUBJID"])
            pid = dose * n + person
            good = (dose >= 0) & (person >= 0)
            if key != "adarsum":
                t = indices(b[pre + "TPT"], TIME)
            if pre != "A":
                if key == "face":
                    sym = indices(b["FAOBJ"], FACE)
                    # A second diameter measurement is not a second diary response.
                    keep = ~equals(b["FAEVAL"], "INVESTIGATOR") & ~equals(
                        b["FATESTCD"], "LDIAM"
                    )
                else:
                    sym = np.full_like(pid, 10)
                    keep = equals(b["VSCAT"], "REACTOGENICITY") & equals(
                        b["VSTESTCD"], "TEMP"
                    )
                counts[key + "_unlinked"] += int((keep & ~good).sum())
                counts[key + "_other_timepoints"] += int((keep & (t < 0)).sum())
                valid = good & keep & (t >= 0)
                status = np.where(
                    equals(b[pre + "STAT"], "NOT DONE"),
                    1,
                    np.where(equals(b[pre + "STRESC"], ""), 0, 2),
                )
                require(
                    not (valid & ((status == 0) | (sym < 0))).any(),
                    "Unclassified source record",
                )
                if key == "face":
                    unassigned = keep & ~good & (status == 2)
                    if unassigned.any():
                        require(
                            (person[unassigned] >= 0).all(), "Unknown FACE contributor"
                        )
                        unlinked.update(person[unassigned].tolist())
                        counts["unlinked_responses"] += int(unassigned.sum())
                        dates = iso(pd.Series(np.char.decode(b["FADTC"][unassigned])))
                        for anchor in ["TR01SDT", "DOSE2DT"]:
                            delta = (
                                dates
                                - d.iloc[person[unassigned]][anchor].reset_index(
                                    drop=True
                                )
                            ).dt.days
                            counts["unlinked_in_dose_window"] += int(
                                delta.between(0, 6).sum()
                            )
                np.maximum.at(raw, (pid[valid], t[valid], sym[valid]), status[valid])
            else:
                require(good.all(), "Unlinked analysis observation")
                sym = indices(b["PARAMCD"], ADAR if key == "adar" else SUMMARY)
                grades = indices(b["ATOXGR"], [f"Grade {i}" for i in range(5)])
                use = sym >= 0
                counts[key + "_ungraded_items"] += int((use & (grades < 0)).sum())
                if key == "adar":
                    require((t[use] >= 0).all(), "Unexpected analysis timepoint")
                    by_site = equals(b["FAEVAL"], "INVESTIGATOR")
                    for dest, keep in [(ad, ~by_site), (investigator, by_site)]:
                        valid = use & keep
                        np.maximum.at(
                            dest, (pid[valid], t[valid], sym[valid]), grades[valid]
                        )
                else:
                    counts["summary_records"] += int(use.sum())
                    counts["summary_any_records"] += int((sym == 13).sum())
                    summary[pid[use], sym[use]] = grades[use]
    require(
        counts["summary_records"] == int((summary >= 0).sum()),
        "Repeated or ungraded summary",
    )
    counts["unlinked_response_people"] = len(unlinked)
    affected = np.isin(np.arange(n), list(unlinked))
    for k in [0, 1]:
        received = (d.SAFFL.eq("Y") & d[f"DOSE{k + 1}FL"].eq("Y")).to_numpy()
        empty = ~(raw[k * n : (k + 1) * n, 1:] == 2).any(axis=(1, 2))
        counts["empty_with_unlinked_response"] += int(
            (affected & received & empty).sum()
        )
    return raw, ad, investigator, summary, counts


def pct(n, den):
    return round(100 * n / den, 3) if den else None


def rates(positive, evaluable, complete, full):
    """Extreme allocations concern unresolved negatives, never known positives."""
    n = len(positive)
    pos = int(positive.sum())
    comp = int((positive & complete).sum())
    uncertain = int((~positive & ~full).sum())
    return {
        "positive": pos,
        "evaluable": int(evaluable.sum()),
        "complete_positive": comp,
        "observed_pct": pct(pos, int(evaluable.sum())),
        "complete_pct": pct(comp, int(complete.sum())),
        "unresolved": uncertain,
        "lower_pct": pct(pos, n),
        "upper_pct": pct(pos + uncertain, n),
    }


def describe(idx, arm, dose, raw, ad, investigator, summary):
    source = raw[idx]
    observed = source == 2
    home = observed[:, 1:]
    clinic = observed[:, 0]
    complete = home.all(axis=(1, 2))
    empty = ~home.any(axis=(1, 2))
    all_missed = (source[:, 1:] == 1).all(axis=(1, 2))
    clinic_any = clinic.any(axis=1)
    fully_empty = empty & ~clinic_any
    full = complete & clinic.all(axis=1)
    combined = summary[idx]
    grade = combined[:, 13]
    negative = grade == 0
    subject = ad[idx]
    subject_max = subject.max(axis=(1, 2))
    home_max = subject[:, 1:].max(axis=(1, 2))
    has_inv = investigator[idx].max(axis=(1, 2)) >= 0
    types = {}
    for name, i, columns in (
        ("local", 11, slice(0, 4)),
        ("systemic", 12, slice(4, 11)),
    ):
        specific = combined[:, i]
        completed = home[:, :, columns].all(axis=(1, 2))
        types[name] = {
            "complete": int(completed.sum()),
            "no_category_grade": int((specific < 0).sum()),
            **rates(
                specific > 0,
                grade >= 0,
                completed,
                observed[:, :, columns].all(axis=(1, 2)),
            ),
        }
    return {
        "dose": dose,
        "arm": arm,
        "n": len(idx),
        "empty": int(empty.sum()),
        "partial": int((~empty & ~complete).sum()),
        "complete": int(complete.sum()),
        "all_home_days_represented": int(home.any(axis=2).all(axis=1).sum()),
        "complete_including_clinic": int(full.sum()),
        "empty_negative": int((empty & negative).sum()),
        "empty_positive": int((empty & (grade > 0)).sum()),
        "empty_no_summary": int((empty & (grade < 0)).sum()),
        "all_home_items_not_done": int(all_missed.sum()),
        "all_home_items_not_done_negative": int((all_missed & negative).sum()),
        "clinic_only": int((empty & clinic_any).sum()),
        "clinic_only_negative": int((empty & clinic_any & negative).sum()),
        "fully_empty": int(fully_empty.sum()),
        "fully_empty_negative": int((fully_empty & negative).sum()),
        "fully_empty_positive": int((fully_empty & (grade > 0)).sum()),
        "fully_empty_no_summary": int((fully_empty & (grade < 0)).sum()),
        "no_summary": int((grade < 0).sum()),
        "partial_negative": int((~empty & ~complete & negative).sum()),
        "home_days_without_entries": int((~home.any(axis=2)).sum()),
        "home_items_recorded": int(home.sum()),
        "home_items_not_done": int((source[:, 1:] == 1).sum()),
        "home_items_absent": int((source[:, 1:] == 0).sum()),
        "investigator_windows": int(has_inv.sum()),
        "investigator_changes_grade": int((subject_max != grade).sum()),
        "investigator_changes_zero_to_positive": int(
            ((subject_max == 0) & (grade > 0)).sum()
        ),
        "with_home_positive": int((~empty & (grade > 0)).sum()),
        "with_home_evaluable": int((~empty & (grade >= 0)).sum()),
        "with_home_pct": pct(
            int((~empty & (grade > 0)).sum()), int((~empty & (grade >= 0)).sum())
        ),
        "without_empty_zero_pct": pct(
            int((grade > 0).sum()), int(((grade >= 0) & ~(empty & negative)).sum())
        ),
        "home_only_positive": int((home_max > 0).sum()),
        "home_only_evaluable": int((home_max >= 0).sum()),
        "home_only_pct": pct(int((home_max > 0).sum()), int((home_max >= 0).sum())),
        "grade_counts": [int((grade == i).sum()) for i in range(5)],
        "grade_3_or_higher": rates(grade >= 3, grade >= 0, complete, full),
        **rates(grade > 0, grade >= 0, complete, full),
        **types,
    }


def audit(d, raw, ad, investigator, summary, counts):
    n = len(d)
    eligible = np.concatenate(
        [(d.SAFFL.eq("Y") & d[f"DOSE{i}FL"].eq("Y")).to_numpy() for i in [1, 2]]
    )
    solicited = np.concatenate([d[f"SAR{i}FL"].eq("Y").to_numpy() for i in [1, 2]])
    arms = np.tile(d.TRT01A.to_numpy(), 2)
    require(
        (d.SAFFL.eq("Y") == (d.RANDFL.eq("Y") & d.DOSE1FL.eq("Y"))).all(), "Safety set"
    )
    require(np.isin(arms[eligible], ARMS).all(), "Missing safety arm")
    require((~solicited | eligible).all(), "Unexpected solicited set")
    all_grades = np.maximum(ad, investigator).max(axis=1)
    expected = np.column_stack(
        [
            all_grades,
            all_grades[:, :4].max(axis=1),
            all_grades[:, 4:].max(axis=1),
            all_grades.max(axis=1),
        ]
    )
    counts.update(
        {
            "eligible_windows": int(eligible.sum()),
            "solicited_windows": int(solicited.sum()),
            "safety_people": int(d.SAFFL.eq("Y").sum()),
            "assignment_differs": int((d.SAFFL.eq("Y") & d.TRT01A.ne(d.TRT01P)).sum()),
            "summary_outside_safety_doses": int(
                ((summary[:, 13] >= 0) & ~eligible).sum()
            ),
            "summary_membership_disagreements": int(
                (((summary[:, 13] >= 0) != solicited) & eligible).sum()
            ),
            "source_items": int((raw[eligible] == 2).sum()),
            "source_vs_adar_presence_mismatches": int(
                ((raw[eligible] == 2) != (ad[eligible] >= 0)).sum()
            ),
            "adar_vs_summary_grade_mismatches": int(
                (expected[eligible] != summary[eligible]).sum()
            ),
            "any_grade_mismatches": int(
                (expected[eligible, 13] != summary[eligible, 13]).sum()
            ),
        }
    )
    require(
        counts["summary_membership_disagreements"] == 0
        and counts["source_vs_adar_presence_mismatches"] == 0
        and counts["adar_vs_summary_grade_mismatches"] == 0,
        "Reconcile the current release",
    )
    rows = []
    for dose in [1, 2]:
        for arm in ARMS:
            idx = np.flatnonzero(
                eligible & (arms == arm) & (np.arange(n * 2) // n == dose - 1)
            )
            rows.append(describe(idx, arm, dose, raw, ad, investigator, summary))
    keys = [
        "n",
        "empty",
        "partial",
        "complete",
        "empty_negative",
        "clinic_only",
        "clinic_only_negative",
        "fully_empty",
        "fully_empty_negative",
        "fully_empty_positive",
        "fully_empty_no_summary",
        "all_home_items_not_done",
        "all_home_items_not_done_negative",
        "investigator_changes_grade",
        "investigator_changes_zero_to_positive",
        "evaluable",
        "positive",
    ]
    return {
        "order": ARMS,
        "rows": rows,
        "totals": {key: sum(row[key] for row in rows) for key in keys},
        "checks": dict(counts),
    }


def compare_flags(root, d, raw, summary):
    """Compare by person only. P07.04 does not consistently identify a dose."""
    dv = load(root, "addv", ["APERIOD", "DVTERM", "DVSIG", "DVSCAT"])
    flags = dv[
        dv.USUBJID.isin(d.index[d.SAFFL.eq("Y")])
        & dv.APERIOD.eq(1)
        & dv.DVTERM.str.startswith("P07.04")
        & dv.DVSIG.eq("SIGNIFICANT")
        & dv.DVSCAT.eq("Missing Endpoint Assessments")
    ]
    flagged = d.index.isin(flags.USUBJID)
    eligible = np.concatenate(
        [(d.SAFFL.eq("Y") & d[f"DOSE{i}FL"].eq("Y")).to_numpy() for i in [1, 2]]
    )
    empty = eligible & ~(raw[:, 1:] == 2).any(axis=(1, 2))

    def unique_people(windows):
        people = windows.reshape(2, -1).any(axis=0)
        return {
            "people": int(people.sum()),
            "with_flag": int((people & flagged).sum()),
            "without_flag": int((people & ~flagged).sum()),
        }

    home = unique_people(empty)
    return {
        "method": "Count distinct people across both doses. Link any significant Part A P07.04 whole-diary deviation by participant only. Its text does not consistently identify a specific dose. Flag coding and reconstructed coverage can differ.",
        "flag_records": len(flags),
        "flagged_people": int(flagged.sum()),
        "empty": home,
        "empty_negative": unique_people(empty & (summary[:, 13] == 0)),
        "fully_empty": unique_people(empty & ~(raw[:, 0] == 2).any(axis=1)),
        "flagged_without_empty_home": int(flagged.sum()) - home["with_flag"],
    }


def build(root):
    d = subjects(root)
    data = measurements(root, d)
    results = audit(d, *data)
    results["deviation_check"] = compare_flags(root, d, data[0], data[3])
    inputs = {k: INPUTS[k][1:] for k in ("adsl", "dm", "addv")}
    inputs.update({k: v[:2] for k, v in FILES.items()})
    return {
        **results,
        "methods": {
            "population": "P301 S3 Part A. Count each received dose in the randomized safety population once, including dose day. Use the actual treatment group TRT01A per the analysis plan. Participants can contribute once per dose. Totals count dose windows, not distinct people.",
            "coverage": "Seven at-home check-ins start on dosing day. Each has ten symptoms in FACE and temperature in VS. Count distinct answered items, excluding duplicate diameter records, medication use and investigator entries. Empty means zero of 77, partial means 1–76 and complete means all 77. Count items explicitly marked NOT DONE separately from absent records.",
            "clinic": "Track eleven items at the separate supervised 30-minute check. Clinic only means at least one clinic response and no home responses. Fully empty means neither clinic nor home responses, regardless of investigator assessments.",
            "grade": "Recalculate the worst grade in ADAR over both clinic and home timepoints and all evaluators, including investigator assessments. Match to ADARSUM WSAR, WSLAR, WSSAR and the eleven individual symptoms. Grade 0 means no graded reaction in available data. A missing summary has no grade.",
            "observed": "Observed percent is the number with a recorded grade ≥1 divided by the dose-specific solicited set SAR1FL or SAR2FL. Local and systemic use the same denominator and identify absent category grades separately. Grade ≥3 is a severity threshold, distinct from regulatory seriousness.",
            "complete": "Complete percent uses participants with all 77 home items, retaining clinic and investigator assessments when calculating their worst grade. Local and systemic complete subsets require all home items in that category. Completion is self-selected.",
            "sensitivity": "With home requires any home item but retains the full grade. Home only recalculates the worst grade using only home responses. Without empty zero drops just the grade-zero windows with no home item, a deliberately asymmetric calculation.",
            "bounds": "Extreme missing-data scenarios use every received dose as denominator. The lower limit counts recorded positives only. The upper adds all remaining windows missing any relevant home or clinic item. These are assumptions about missing data, not confidence intervals.",
            "validation": "Source checks compare the presence of each participant item against ADAR grades, not the underlying symptom's severity assignment. Investigator records are separate. Compare all fourteen worst grades per safety dose with ADARSUM, including missing grades. Exclude summaries outside the randomized safety doses.",
            "unassigned": "Do not assign FACE responses with a missing dose link by date alone. Check whether any belonged to participants with an empty home window. VS observations outside the eight scheduled checkpoints are excluded.",
        },
        "sources": [
            {
                "title": "Moderna P301 statistical analysis plan v2, pp. 24–25. Solicited safety population",
                "url": "https://cdn.clinicaltrials.gov/large-docs/27/NCT04470427/SAP_001.pdf#page=24",
            },
            {
                "title": "Moderna P301 statistical analysis plan v2, pp. 63–64. Reaction grades and denominators",
                "url": "https://cdn.clinicaltrials.gov/large-docs/27/NCT04470427/SAP_001.pdf#page=63",
            },
            {
                "title": "P301 protocol amendment 10, p. 96. Later account of the Part A diary schedule",
                "url": "https://cdn.clinicaltrials.gov/large-docs/27/NCT04470427/Prot_000.pdf#page=96",
            },
            {
                "title": "P301 analysis data reviewer’s guide, §§5.2.3–5.2.5",
                "url": RELEASE + "2204342435932",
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
        "source_rows": {k: v[2] for k, v in FILES.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(build(parser.parse_args().root), indent=2, ensure_ascii=False))
