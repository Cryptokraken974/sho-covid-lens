"""Audit whether Pfizer S1 clinical event negatives reached FDA tables 26–29.

python -m scripts.pfizer_derivation RESTRICTED > data/trial-integrity/pfizer_derivation.json
Read private Pfizer S1 XPT files. Print aggregate counts only.
"""

import argparse
import hashlib
import json
import struct
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.pfizer_assessments import MISSED
from scripts.pfizer_day0 import (
    BOX,
    KEY,
    ROOT,
    dates,
    manifest,
    read,
    require,
    source,
    unique_index,
)

DOSE = [KEY, "ATPTREF"]
ARMS = ["BNT162b2 Phase 2/3 (30 mcg)", "Placebo"]
COLUMNS = {
    "adfacevd": "ATPTREF KNOWVFL CUTUNBFL TRTA FATESTCD FAOBJ EVENTFL AVALC",
    "adcevd": "CETPTREF CEOCCUR CESTAT KNOWVFL EVENTFL CETERM",
    "ce": "CECAT CETERM CERFTDTC CEOCCUR CESTAT",
    "face": "FACAT FATESTCD FAOBJ FASTAT FAREASND FARFTDTC FADTC FATPT",
}

# FDA August 2021 clinical review, pp. 59–62. Columns in printed order within
# each age group (16–55 then >55): vaccine/placebo dose 1, vaccine/placebo dose 2.
FDA_N = [2899, 2908, 2682, 2684, 2008, 1989, 1860, 1833]
FDA_ANY = {
    "REDNESS": [156, 28, 151, 18, 106, 20, 133, 14],
    "SWELLING": [184, 16, 183, 5, 141, 23, 145, 13],
    "PAIN AT INJECTION SITE": [2426, 414, 2101, 312, 1408, 185, 1230, 143],
    "FEVER": [119, 25, 440, 11, 26, 8, 219, 4],
    "FATIGUE": [1431, 960, 1649, 614, 677, 447, 949, 306],
    "HEADACHE": [1262, 975, 1448, 652, 503, 363, 733, 259],
    "CHILLS": [479, 199, 1015, 114, 130, 69, 435, 57],
    "VOMITING": [34, 36, 58, 30, 10, 9, 13, 5],
    "DIARRHEA": [309, 323, 269, 205, 168, 130, 152, 102],
    "MUSCLE PAIN": [664, 329, 1055, 237, 274, 165, 537, 99],
    "JOINT PAIN": [342, 168, 638, 147, 175, 124, 353, 72],
    "MEDICATIONS": [805, 398, 1213, 320, 382, 224, 688, 170],
}


def projected_xpt(dirs, key, meta):
    """Project character columns in blocks, avoiding a 4 GB ADFACEVD allocation."""
    path = next(
        (
            d / f"pfizer-{key}.{ext}"
            for d in dirs
            for ext in ("xpt", "xpt.zst")
            if (d / f"pfizer-{key}.{ext}").is_file()
        ),
        None,
    )
    require(
        path is not None and not path.stat().st_mode & 0o077,
        f"Missing or shared input {key}",
    )
    digest = hashlib.sha256()
    cols = [KEY, *COLUMNS[key].split()]
    frames = []
    with source(path) as src:
        head = src.read(640)
        require(head[560:584] == b"HEADER RECORD*******NAME", "Expected XPT v5")
        variables = int(head[614:618])
        head += src.read(80 * ((140 * variables + 79) // 80 + 1))
        require(
            head[-80:].startswith(b"HEADER RECORD*******OBS"), "Unexpected XPT header"
        )
        pos = 0
        names = []
        offsets = []
        formats = []
        for i in range(variables):
            off = 640 + 140 * i
            kind, _, length = struct.unpack_from(">HHH", head, off)
            name = head[off + 8 : off + 16].decode().strip()
            if name in cols:
                require(kind == 2, "Non-character column")
                names.append(name)
                offsets.append(pos)
                formats.append("S" + str(length))
            pos += length
        require(set(cols) == set(names) and pos >= 80, "Invalid layout")
        dtype = np.dtype(
            {"names": names, "offsets": offsets, "formats": formats, "itemsize": pos}
        )
        digest.update(head)
        remaining = (meta["bytes"] - len(head)) // pos
        while remaining:
            n = min(25000, remaining)
            body = src.read(n * pos)
            require(len(body) == n * pos, "Incomplete XPT")
            digest.update(body)
            a = np.frombuffer(body, dtype=dtype)
            b = pd.DataFrame(
                {k: pd.Series(a[k].copy()).astype("string").str.rstrip() for k in cols}
            )
            if key == "face":
                b = b[
                    b.FACAT.eq("REACTOGENICITY")
                    & b.FATESTCD.eq("OCCUR")
                    & ~b.FAOBJ.str.startswith("HOSPITALIZED")
                    & b.FASTAT.eq("NOT DONE")
                    & b.FAREASND.eq(MISSED)
                ]
            if key == "ce":
                b = b[b.CECAT.eq("REACTOGENICITY")]
            frames.append(b.drop_duplicates())
            remaining -= n
        digest.update(src.read(80))
        require(
            not src.read(1) and digest.hexdigest() == meta["sha256"], "Wrong release"
        )
    return pd.concat(frames, ignore_index=True).drop_duplicates()


def missed_weeks(p, ce, fa):
    """Require all 10 planned symptom checks missing on every one of seven days."""
    fa = fa.copy()
    fa["ref"] = dates(fa.FARFTDTC)
    require(
        set(fa.FAOBJ) == set(FDA_ANY) - {"FEVER", "MEDICATIONS"}, "Unexpected symptoms"
    )
    day = fa.FATPT.str.removeprefix("DAY ").astype(int)
    require(
        day.between(1, 7).all() and dates(fa.FADTC).eq(fa.ref + day - 1).all(),
        "Unresolved diary day",
    )
    ref = [KEY, "ref"]
    n = fa.groupby([*ref, "FATPT"]).FAOBJ.nunique()
    full = n.eq(10).groupby(level=[0, 1]).sum()
    weeks = full[full.eq(7)].reset_index(name="days").join(p, on=KEY, how="inner")
    weeks = weeks[
        weeks.PHASEN.ne(1)
        & weeks.RAND1FL.eq("Y")
        & weeks.ref.between(weeks.VAX101DT, weeks.BDCSRDT - 6)
    ].copy()
    require(
        (weeks.ref.eq(weeks.VAX101DT) | weeks.ref.eq(weeks.VAX102DT)).all(),
        "Ambiguous reference",
    )
    weeks["ATPTREF"] = weeks.ref.eq(weeks.VAX101DT).map(
        {True: "VACCINATION 1", False: "VACCINATION 2"}
    )
    ce = ce.copy()
    ce["ref"] = dates(ce.CERFTDTC)
    entries = ce.merge(weeks[ref], on=ref, validate="many_to_one")
    entries["neg"] = entries.CEOCCUR.eq("N") & entries.CESTAT.eq("")
    entries["missing"] = entries.CEOCCUR.eq("") & entries.CESTAT.eq("NOT DONE")
    stats = entries.groupby(ref).agg(
        negative=("neg", "sum"),
        not_done=("missing", "sum"),
        symptoms=("CETERM", "nunique"),
    )
    require(
        len(stats) == len(weeks)
        and stats.symptoms.eq(11).all()
        and (stats.negative + stats.not_done).eq(11).all()
        and stats.negative.isin([0, 11]).all(),
        "Ambiguous CE summary",
    )
    return weeks.join(stats, on=ref, validate="one_to_one")


def eligibility(af):
    """Dose-specific arm and safety filters before the required known-value check."""
    return (
        af.scope
        & af.CUTUNBFL.ne("Y")
        & af.TRTA.isin(ARMS)
        & ~(af.changed & af.ATPTREF.eq("VACCINATION 2"))
    )


def follow(weeks, af, ac, selected):
    """Trace participant-dose links, never deciding eligibility by participant alone."""
    linked = weeks[DOSE].merge(af, on=DOSE, validate="one_to_many")
    require(
        len(linked[DOSE].drop_duplicates()) == len(weeks), "Unmatched dose in ADFACEVD"
    )
    ac_rows = weeks[DOSE].merge(ac, on=DOSE, validate="one_to_many")
    require(
        len(ac_rows) == int(weeks.negative.sum())
        and ac_rows.CEOCCUR.eq("N").all()
        and not ac_rows.duplicated([*DOSE, "CETERM"]).any(),
        "ADCEVD mapping changed",
    )
    med = linked[linked.FAOBJ.eq("MEDICATIONS") & linked.FATESTCD.eq("MEDTFVPN")]

    def doses(frame):
        return len(frame[DOSE].drop_duplicates())

    counted = weeks[DOSE].merge(selected[DOSE].drop_duplicates(), on=DOSE)
    other = weeks[DOSE].merge(
        selected[DOSE].drop_duplicates(), on=KEY, suffixes=["", "_other"]
    )
    return {
        "doses": len(weeks),
        "participants": int(weeks[KEY].nunique()),
        "outside_age": int(weeks.AGEGR1N.eq(1).sum()),
        "outside_hiv": int(weeks.HIVFL.eq("Y").sum()),
        "participant_scope": int(weeks.scope.sum()),
        "arm_dose_scope": doses(linked[eligibility(linked)]),
        "adcevd_rows": len(ac_rows),
        "adcevd_unknown_rows": int(ac_rows.KNOWVFL.eq("N").sum()),
        "adfacevd_known_doses": doses(linked[linked.KNOWVFL.eq("Y")]),
        "adfacevd_medication_record": doses(med),
        "adfacevd_medication_no": doses(med[med.AVALC.eq("N")]),
        "in_fda_tables": len(counted),
        "participants_with_other_dose_counted": int(
            other[other.ATPTREF.ne(other.ATPTREF_other)][KEY].nunique()
        ),
    }


def reproduce(selected):
    keys = ["AGEGR1N", "ATPTREF", "TRTA", "FAOBJ"]
    flags = selected[[KEY, *keys, "EVENTFL"]].drop_duplicates()
    require(
        not flags.duplicated([KEY, *keys]).any()
        and flags.EVENTFL.isin(["Y", "N"]).all(),
        "Mixed event status",
    )
    counts = flags.groupby(keys).size()
    events = flags[flags.EVENTFL.eq("Y")].groupby(keys).size()
    rows = []
    for i, denom in enumerate(FDA_N):
        age = [2, 5][i // 4]
        dose = 1 + i // 2 % 2
        arm = ARMS[i % 2]
        prefix = (age, f"VACCINATION {dose}", arm)
        denominators = {k: int(counts.get((*prefix, k), 0)) for k in FDA_ANY}
        numerators = {k: int(events.get((*prefix, k), 0)) for k in FDA_ANY}
        expected = {k: v[i] for k, v in FDA_ANY.items()}
        rows.append(
            {
                "age": "16–55" if age == 2 else ">55",
                "dose": dose,
                "arm": "BNT162b2" if i % 2 == 0 else "Placebo",
                "published_n": denom,
                "min_n": min(denominators.values()),
                "max_n": max(denominators.values()),
                "published_events": expected,
                "reconstructed_events": numerators,
                "numerators_matched": sum(
                    numerators[k] == expected[k] for k in FDA_ANY
                ),
            }
        )
    return {
        "numerators_checked": len(rows) * len(FDA_ANY),
        "numerators_matched": sum(t["numerators_matched"] for t in rows),
        "denominators_checked": len(rows),
        "denominators_matched": sum(
            t["min_n"] == t["max_n"] == t["published_n"] for t in rows
        ),
        "rows": rows,
    }


def audit(root):
    dirs = [root, root / "pfizer-day0", root / "trial-integrity-20261229"]
    files = {t["id"]: t for t in json.loads((ROOT / "files.json").read_text())}
    meta = {
        "s1": manifest()["s1"],
        "ce": files["pfizer-ce"],
        "adcevd": files["pfizer-adcevd"],
        "adfacevd": files["pfizer-fda-2199083905902"],
    }
    face = next(
        t
        for t in json.loads((ROOT / "inventory.json").read_text())
        if t["reference"] == "2199083898702"
    )
    meta["face"] = {**face, "sha256": files[face["id"]]["sha256"]}
    p = unique_index(
        read(
            dirs,
            "s1",
            "VAX101DT VAX102DT VAX101 VAX102 BDCSRDT PHASEN AGEGR1N SAFFL HIVFL MULENRFL RAND1FL",
        )
    )
    p["scope"] = (
        p.PHASEN.ne(1)
        & p.AGEGR1N.ne(1)
        & p.MULENRFL.ne("Y")
        & p.SAFFL.eq("Y")
        & p.HIVFL.ne("Y")
    )
    p["changed"] = p.VAX101.ne(p.VAX102) & p.VAX101.ne("") & p.VAX102.ne("")
    weeks = missed_weeks(
        p,
        projected_xpt(dirs, "ce", meta["ce"]),
        projected_xpt(dirs, "face", meta["face"]),
    )
    af = projected_xpt(dirs, "adfacevd", meta["adfacevd"]).join(
        p[["scope", "changed", "AGEGR1N"]], on=KEY, validate="many_to_one"
    )
    ac = projected_xpt(dirs, "adcevd", meta["adcevd"]).rename(
        columns={"CETPTREF": "ATPTREF"}
    )
    selected = af[eligibility(af) & af.KNOWVFL.eq("Y") & af.FAOBJ.isin(FDA_ANY)]
    return {
        "negative": follow(weeks[weeks.negative.eq(11)], af, ac, selected),
        "not_done": follow(weeks[weeks.not_done.eq(11)], af, ac, selected),
        "reproduction": reproduce(selected),
        "methods": METHODS,
        "sha256": {k: v["sha256"] for k, v in meta.items()},
        "sources": [
            {"title": "Pfizer C4591001 S1 " + v["domain"], "url": BOX + v["reference"]}
            for v in meta.values()
        ]
        + SOURCES,
    }


METHODS = [
    "C4591001 S1. Rebuild the blinded first-enrollment phase 2/3 weeks in pfizer_assessments.json from FACE and CE. Require explicit missed electronic diary status for all ten core symptoms on each of seven days and match all eleven CE summaries by participant and dose reference date. Counts are doses unless labelled participants.",
    "Trace each dose through ADCEVD and ADFACEVD by participant and vaccination number. A negative CEOCCUR field can coexist with KNOWVFL=N, which means there is no known value for analysis. A later MEDTFVPN medication response clusters with the negative summaries. It does not answer the symptom questions. The S1 analysis programs do not explain the earlier CE coding decision.",
    "The medication response alone cannot explain the coding. One all-negative week lacked that response, while three weeks with all summaries marked NOT DONE had it. Pfizer's SDTM definition specifies NOT DONE for an unassessed symptom. The ADCEVD program starts from existing CE entries and filters out those with a populated completion status before merging other findings. The upstream CE assignment remains unresolved.",
    "The six-month analysis plan excludes entirely missing weeks for that dose. The local and systemic table programs use ADFACEVD. Its SAS specification 5.3 excludes non-participant medication entries as a basis for a known medication value. The later table step assigning severity NONE to some occurrence rows runs only after filtering to known values.",
    "Independently reconstruct FDA tables 26–29 for age 16 and up. Participant scope requires SAFFL=Y, PHASEN and AGEGR1N other than 1, MULENRFL and HIVFL other than Y. Arm and dose scope also requires actual phase 2/3 BNT162b2 or placebo, CUTUNBFL other than Y and no dose 2 switch between two documented products. Only KNOWVFL=Y qualifies. Count each person once per dose, administered arm, age and outcome, with EVENTFL=Y for the numerator.",
    "Compare each published age, dose and arm denominator against the range across all twelve outcomes. Compare the three local reactions, eight systemic events and medication use with the printed any-event counts. This checks published counts from released analysis flags, not independent derivation of symptom severity, other endpoints, or effects of incomplete follow-up.",
]
SOURCES = [
    {
        "title": "Pfizer S1 SDTM define.xml · COM.CE.VSD.CESTAT",
        "url": BOX + "2199083603502",
    },
    {
        "title": "FDA clinical review · tables 26–29, pp. 59–62",
        "url": "https://www.fda.gov/media/152256/download#page=59",
    },
    {
        "title": "Pfizer six-month statistical analysis plan · pp. 47–49",
        "url": "https://phmpt.org/wp-content/uploads/2022/07/125742_S1_M5_5351_c4591001-interim-mth6-sap.pdf#page=48",
    },
    {
        "title": "Pfizer S1 analysis data reviewer guide · pp. 26, 38",
        "url": "https://phmpt.org/wp-content/uploads/2022/03/125742_S1_M5_c4591001-A-adrg.pdf#page=38",
    },
    {
        "title": "Pfizer S1 ADaM define.xml · known value flags",
        "url": BOX + "2199083524302",
    },
    {"title": "Pfizer S1 ADCEVD SAS · specification 4", "url": BOX + "2199083461902"},
    {
        "title": "Pfizer S1 ADFACEVD SAS · specification 5.3",
        "url": BOX + "2199083730702",
    },
    {
        "title": "Pfizer S1 local reaction SAS · adce-s010-lr-p3-saf",
        "url": BOX + "2199083421102",
    },
    {
        "title": "Pfizer S1 systemic event SAS · adce-s020-se-p3-saf",
        "url": BOX + "2199083699502",
    },
]
if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    print(json.dumps(audit(cli.parse_args().root), indent=2, ensure_ascii=False))
