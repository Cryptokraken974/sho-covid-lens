"""Public aggregates only. Reproduce from owner-only Pfizer C4591001 S1 files.

python -m scripts.pfizer_youth_safety RESTRICTED [MORE_DIRECTORIES...]
Inputs: pfizer-s1.xpt and pfizer-adae.xpt (or compressed .xpt.zst).
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from scripts.pfizer_assessments import read_diaries
from scripts.pfizer_day0 import (
    BOX,
    KEY,
    ROOT,
    manifest,
    pair,
    read,
    require,
    unique_index,
)

OUT = ROOT / "pfizer_youth_safety.json"
CUTOFF = "2021-03-13"
SPONSOR = "https://phmpt.org/wp-content/uploads/2024/01/125742-45_S211_M5_c4591001-interim-ado-report-body.pdf#page="
FDA = "https://www.fda.gov/media/149528/download#page="
EMA = "https://www.ema.europa.eu/en/documents/variation-report/comirnaty-h-c-5735-ii-0030-epar-assessment-report-variation_en.pdf#page="
ADRG = "https://icandecide.org/wp-content/uploads/2022/03/125742_S1_M5_c4591001-A-adrg.pdf#page="
VACCINE = "BNT162b2 Phase 2/3 (30 mcg)"
ADSL = "AGE AGEGR1 AGETR01 AGETR03 PHASE SAFFL SAF1FL SAF2FL VAX101DT VAX102DT VAX201DT VAX202DT TRT01P TRT01A BDCSRDT STCSRDT UNBLNDDT V01DT DTHDT"
ADAE = "AGEGR1 AGE AGETR01 TRT01A TRT01P VAX201DT AECAT AEIMMFL VPHASEN INWDFL AESER APERIOD ASTDT AESEQ ATOXGRN AREL AESHOSP AEACN AEDECOD"


def people(rows):
    return pair(rows.drop_duplicates(KEY))


def families(rows):
    serious = rows[rows.AESER.eq("Y")]
    nonserious = rows[rows.AESER.eq("N")]
    overlap = nonserious[KEY].isin(serious[KEY])
    return {
        "any": people(rows),
        "serious": people(serious),
        "nonserious": people(nonserious),
        "both": people(nonserious[overlap]),
        "nonserious_only": people(nonserious[~overlap]),
        "hospital": people(rows[rows.AESHOSP.eq("Y")]),
        "serious_events": pair(serious),
        "hospital_events": pair(rows[rows.AESHOSP.eq("Y")]),
        "serious_onsets": pair(serious.drop_duplicates([KEY, "ASTDT"])),
    }


def table_row(label, reported, rows, n, source):
    return {
        "label": label,
        "reported": reported,
        "people": people(rows),
        "events": pair(rows),
        "denominator": n,
        "source": source,
    }


def crossover(s, a, all_ae):
    # Test the two published descriptions as a set. No person-level output.
    other = all_ae[
        all_ae.VPHASEN.eq(5)
        & all_ae.AECAT.eq("ADVERSE EVENT")
        & all_ae.AESER.eq("Y")
        & all_ae.ATOXGRN.eq(4)
        & all_ae.TRT01P.eq("Placebo")
        & all_ae.AGE.between(16, 17)
        & all_ae.AGETR01.between(16, 17)
    ]
    expected = other.AEDECOD.map({"Anaphylactoid reaction": 3, "Depression": 7})
    lag = other.ASTDT - other.VAX201DT
    matched = other[lag.add(1).eq(expected)]
    require(
        matched.AEDECOD.nunique() == matched[KEY].nunique() == 2,
        "Review age and study day comparison",
    )
    return {
        "unblinded": pair(s, s.UNBLNDDT.notna()),
        "dose3": pair(s, s.VAX201DT.notna()),
        "dose4": pair(s, s.VAX202DT.notna()),
        "post_crossover_serious": people(a[a.APERIOD.eq(2) & a.AESER.eq("Y")]),
        "older_term_day_matches": int(matched[KEY].nunique()),
        "older_elapsed_matches": int(other[lag.eq(expected)][KEY].nunique()),
        "summary": "EMA pp. 59–60 describe two serious events after adolescents turned 16 and switched from placebo to vaccine. None appear in the S1 crossover records for those initially aged 12–15. Two grade 4 events among participants initially aged 16–17 match both descriptions by term and timing if the injection counts as day 1. Neither matches using elapsed days. EMA p. 56 and the sponsor report p. 128 also place the reaction in the older group. This cannot establish identity.",
        "scope": "FDA p. 11 describes 23 placebo recipients electing unblinding upon turning 16. S1 records 63 with an unblinding date and 49 who crossed over, including 19 who received both open-label doses. EMA p. 36 also reports 49 and 19. An unblinding date alone gives no reason. The difference from 23 remains unresolved.",
    }


def audit(dirs):
    dirs = [*dirs, *(d / "trial-integrity-20261229" for d in dirs)]
    meta = next(
        f
        for f in json.loads((ROOT / "files.json").read_text())
        if f["id"] == "pfizer-adae"
    )
    subjects = read(dirs, "s1", ADSL)
    s = unique_index(
        subjects[subjects.AGEGR1.eq("12-15 Years") & subjects.SAFFL.eq("Y")].copy()
    )
    require(
        s.AGE.between(12, 15).all()
        and s.AGETR01.between(12, 15).all()
        and s.PHASE.eq("Phase 3").all()
        and s.SAF1FL.eq("Y").all()
        and s.SAF2FL.eq("Y").all()
        and s.TRT01A.isin([VACCINE, "Placebo"]).all()
        and s.TRT01A.eq(s.TRT01P).all()
        and s.VAX101DT.notna().all(),
        "Check youth safety population",
    )
    s["vac"] = s.TRT01A.eq(VACCINE)
    n = pair(s)
    n2 = pair(s, s.VAX102DT.notna())
    require(n == [1131, 1129] and n2 == [1124, 1117], "Check published denominators")
    cut = (pd.Timestamp(CUTOFF) - pd.Timestamp("1960-01-01")).days
    require(
        s.BDCSRDT.max() == s.STCSRDT.max() == cut and s.DTHDT.isna().all(),
        "Check cutoff or death status",
    )
    all_ae = read_diaries(dirs, "adae", ADAE, meta)
    a = all_ae[all_ae.AECAT.eq("ADVERSE EVENT")].join(
        s[["vac", "V01DT", "VAX101DT", "VAX102DT", "BDCSRDT", "UNBLNDDT"]],
        on=KEY,
        how="inner",
    )
    require(
        a.AESEQ.notna().all()
        and not a.duplicated([KEY, "AESEQ"]).any()
        and a.TRT01A.eq(VACCINE).eq(a.vac).all()
        and a.AESER.isin(["Y", "N"]).all(),
        "Check event keys and classifications",
    )
    blinded = a[a.VPHASEN.isin([1, 2, 3, 99])]
    month = a[a.VPHASEN.isin([1, 2])]
    require(
        blinded.ASTDT.between(blinded.VAX101DT, blinded.BDCSRDT).all()
        and (blinded.UNBLNDDT.isna() | blinded.ASTDT.lt(blinded.UNBLNDDT)).all()
        and blinded.VPHASEN.isin([1, 2]).eq(blinded.ASTDT.le(blinded.V01DT)).all()
        and a.VPHASEN.isin([1, 2, 3, 99]).eq(a.APERIOD.eq(1) & a.INWDFL.eq("Y")).all(),
        "Review adverse event reporting periods",
    )
    rows = []
    for dose, reported, denom in [(1, [0, 4], n), (2, [2, 3], n2)]:
        immediate = month[month.VPHASEN.eq(dose) & month.AEIMMFL.eq("Y")]
        rows.append(
            table_row(
                f"Within 30 minutes · dose {dose}",
                reported,
                immediate,
                denom,
                "FDA Table 15",
            )
        )
    rows.append(
        table_row(
            "Non-serious AE · month 1",
            [64, 66],
            month[month.AESER.eq("N")],
            n,
            "FDA Table 15",
        )
    )
    for period, subset, table, any_count, serious, severe in [
        ("month 1", month, "EMA Table 24", [68, 67], [4, 1], [7, 2]),
        ("blinded", blinded, "EMA Table 25", [72, 71], [5, 2], [9, 3]),
    ]:
        for label, reported, events in [
            ("Any AE", any_count, subset),
            ("Serious AE", serious, subset[subset.AESER.eq("Y")]),
            ("Severe · grade 3", severe, subset[subset.ATOXGRN.eq(3)]),
            ("Life-threatening · grade 4", [1, 1], subset[subset.ATOXGRN.eq(4)]),
            ("Assessed as related", [33, 21], subset[subset.AREL.eq("RELATED")]),
            (
                "Vaccination withdrawn",
                [2, 0],
                subset[subset.AEACN.eq("DRUG WITHDRAWN")],
            ),
        ]:
            rows.append(table_row(f"{label} · {period}", reported, events, n, table))
    follow = blinded[~blinded.VPHASEN.isin([1, 2])]
    return {
        "order": ["BNT162b2", "Placebo"],
        "trial": "C4591001",
        "age": "12–15 years",
        "cutoff": CUTOFF,
        "people": n,
        "dose2": n2,
        "deaths": pair(s, s.DTHDT.notna()),
        "rows": rows,
        "month": families(month),
        "blinded": families(blinded),
        "later": families(follow),
        "crossover": crossover(s, a, all_ae),
        "summary": "The May 2021 FDA review and the S1 guide use the same 13 March 2021 cutoff. The serious-event participant counts match in both windows. The FDA non-serious count differs by two vaccine recipients when anyone with a non-serious record is counted.",
        "findings": [
            "At month 1, 66 vaccine recipients and 66 placebo recipients had a non-serious event. Two vaccine recipients also had a serious event. Counting only those without a serious event gives 64 and 66, matching FDA Table 15. The table does not specify that exclusion.",
            "FDA p. 30 describes five serious events in five people. Seven S1 records collapse to five distinct person-onset dates. EMA p. 58 describes concurrent events. Later follow-up adds four records on three person-onset dates in three people, including one previously counted.",
            "Immediate participant counts match FDA Table 15. Placebo has six and five immediate records after doses 1 and 2. FDA p. 25 describes five and four events. The reason remains unclear.",
            "EMA Table 25 gives 72/1,131 (6.4%) and 71/1,129 (6.3%) with any adverse event. Page 51 reverses the percentages. EMA p. 59 and the sponsor report p. 121 print 0.02% for two placebo recipients with serious events. The fraction is 0.18%, shown as 0.2% in both tables.",
        ],
        "methods": [
            "Use the S1 safety population, AGEGR1 12–15 Years and SAFFL Y. Count by actual treatment TRT01A, which agrees with assignment here. Use those receiving dose 2 for its immediate denominator. Separate solicited diary symptoms are outside this comparison.",
            "Use ADAE category ADVERSE EVENT and the S1 guide p. 84. VPHASEN 1 or 2 covers dose 1 through the one-month assessment after dose 2. AEIMMFL identifies immediate events. Add phases 3 and 99 for blinded follow-up. All included onset dates fall from the first injection through BDCSRDT.",
            "The month window ends at V01DT. Page 69 uses visit 3 blood collection or the visit date, then dose 2 plus 35 days or dose 1 plus 58 days as fallbacks. Unblinding truncates the window at the day before. It is not a fixed 30-day rule.",
            "Count people once per category and event records by distinct participant and AESEQ. AESER Y means serious and AESHOSP Y indicates hospitalization or prolonged hospitalization. Records and onset dates cannot count distinct admissions. Grade, treatment relatedness and seriousness are separate classifications.",
            "The same cutoff does not establish identical database snapshots. Comparisons use the S1 submission and published aggregate tables. We did not independently verify a separate adolescent EUA dataset.",
        ],
        "sources": [
            {"title": title, "url": link}
            for title, link in [
                ("FDA May 2021 review · unblinding and cutoff, pp. 11–12", FDA + "11"),
                ("FDA Table 15 · safety, pp. 24–25", FDA + "24"),
                ("FDA · serious event descriptions, pp. 30–31", FDA + "30"),
                ("EMA · crossover, p. 36", EMA + "36"),
                ("EMA Tables 24–25 · safety, pp. 41–42", EMA + "41"),
                ("EMA · percentages, p. 51", EMA + "51"),
                ("EMA · crossover age group, p. 56", EMA + "56"),
                ("EMA · serious events, pp. 58–60", EMA + "58"),
                (
                    "Pfizer adolescent report · serious events and Table 31, pp. 121–122",
                    SPONSOR + "121",
                ),
                (
                    "Pfizer adolescent report · crossover age group, p. 128",
                    SPONSOR + "128",
                ),
                ("Pfizer S1 analysis guide · cutoff, p. 8", ADRG + "8"),
                ("Pfizer S1 analysis guide · visit timing, p. 69", ADRG + "69"),
                ("Pfizer S1 analysis guide · reporting windows, p. 84", ADRG + "84"),
                ("FDA release · S1 ADSL", BOX + manifest()["s1"]["reference"]),
                ("FDA release · S1 ADAE", BOX + meta["reference"]),
            ]
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="+", type=Path)
    args = parser.parse_args()
    OUT.write_text(json.dumps(audit(args.folders), indent=2, ensure_ascii=False) + "\n")
