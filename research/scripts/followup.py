"""Audit only recorded events. No medical-contact proxies or estimated attrition.

Run with Python 3.12, numpy 2.5.5 and DuckDB 2.0.1. The input never enters
the web tree. Output contains anonymous counts and unavailable estimates.
"""

import csv
import gzip
import hashlib
import json
import os
from pathlib import Path

import duckdb
import numpy as np
from dcci import BASE, MAIN, prepare
from followup_verify import DIGEST, INPUT
from followup_verify import run as verify
from older import MON, N

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/dcci/followup.json"
FIRST = 54
JAN23 = 106
# First week entirely after the last complete week in the catalog window.
W35 = 192
assert [MON[i].isoformat() for i in [FIRST, JAN23, N - 1]] == [
    "2022-01-03",
    "2023-01-02",
    "2023-12-25",
]


def fetch():
    if INPUT.stat().st_mode & 0o077:
        raise ValueError("Check file permissions")
    with INPUT.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != DIGEST:
            raise ValueError("Different weekly input")
    with duckdb.connect() as db:
        db.execute("set threads=3;set temp_directory='';set enable_progress_bar=false")
        prepare(db, INPUT)
        shots = ",".join(f"coalesce(d{i},999)" for i in range(1, 8))
        return np.array(
            db.sql(f"""select birth,sex,floor(pos/13),ent,coalesce(death,999),brand,{shots}
            from src where score=0 and {BASE} and {MAIN}""").fetchall(),
            dtype=np.int32,
        )


def confirmed_mortality():
    # An unrecorded criterion has unknown value for every record. Neither a
    # null LPZ nor a later event is evidence of time under observation.
    schema = (ROOT / "data/raw/older/provenance/pv-schema.json").read_bytes()
    if (
        hashlib.sha256(schema).hexdigest()
        != "5360454d6f211e5afe3ad08ddff2e4d6bff7fd3dda162c8b6505d86df23a5b6d"
    ):
        raise ValueError(
            "Reassess residence, observation and linkage fields in the updated dictionary"
        )
    fields = [r["name"] for r in json.loads(schema)["tableSchema"]["columns"]]
    with gzip.open(INPUT, "rt", encoding="utf-8-sig") as f:
        header = next(csv.reader(f))
    if len(fields) != 53 or [v.lower() for v in header] != [v.lower() for v in fields]:
        raise ValueError("Unexpected columns. Review against the data dictionary")
    absent = [
        "linked resident registration and departures",
        "continuous insurance intervals",
        "claims observability history",
        "independent ascertainment of vital status",
    ]
    return {
        "status": "Not estimable",
        "missing": absent,
        "fieldsReviewed": fields,
        "arms": [
            {
                "arm": arm,
                "confirmedRecords": 0,
                "deaths": None,
                "personWeeks": None,
                "rate": None,
            }
            for arm in ["Unvaccinated", "Vaccinated"]
        ],
        "ratio": None,
        "low": None,
        "high": None,
    }


def audit(data, validation):
    birth, sex, block, entry, death, brand = data[:, :6].T
    shots = data[:, 6:]
    d1 = shots[:, 0]
    last = np.where(shots == 999, -1, shots).max(axis=1)
    first24 = np.where(shots >= N, shots, 999).min(axis=1)
    _, key = np.unique(
        np.stack((birth, sex, block), axis=1), axis=0, return_inverse=True
    )
    weeks = np.arange(FIRST, N)
    w = weeks[None, :]
    active = (entry[:, None] <= w) & (death[:, None] >= w)
    u = active & (d1[:, None] > w)
    v = active & (d1[:, None] <= w) & (brand[:, None] > 0)

    def group(matrix):
        grouped = np.zeros((key.max() + 1, len(weeks)), int)
        np.add.at(grouped, key, matrix)
        return grouped

    overlap = ((group(u) > 0) & (group(v) > 0))[key]

    def count(mask):
        return int(np.count_nonzero(mask))

    def outcome(mask, stop=N):
        dead = mask & (death < stop)
        after = mask & (death >= stop) & (death < 999)
        shot = mask & (death == 999) & (last >= stop)
        unknown = mask & (death == 999) & (last < stop)
        assert count(mask) == sum(map(count, [dead, after, shot, unknown]))
        return {
            "records": count(mask),
            "deaths": count(dead),
            "laterDeath": count(after),
            "laterDoseOnly": count(shot),
            "noLaterDeathOrDose": count(unknown),
        }

    def one(mask):
        remain = mask & (death >= N)
        return {
            **outcome(mask),
            "dateLimitedDeath": count(remain & (death < W35)),
            "dateLimitedDoseOnly": count(remain & (death >= W35) & (first24 < W35)),
        }

    start = u[:, 0]
    switched = start & (d1 < N)
    staying = start & ~switched
    fixed = staying & (death >= N)
    assert not count((d1 > death) & (d1 < 999))
    opening = {
        "startU": count(start),
        "startV": count(v[:, 0]),
        "switch": one(switched),
        "stayedU": one(staying),
        "vaccinated": one(v[:, 0]),
        "fixedBothYears": count(fixed),
        "fixedAnyMatched": count(fixed & overlap.any(axis=1)),
        "fixedAllMatched": count(fixed & overlap.all(axis=1)),
        "fixedMatchedAtEnd": count(fixed & overlap[:, -1]),
        "fixedDatedAtEnd": count(fixed & overlap[:, -1] & (death < 999)),
    }
    assert opening["startU"] == validation["openingFlow"]["unvaccinatedAtStart"]
    assert opening["stayedU"]["laterDeath"] == validation["openingFlow"]["laterLPZ"]
    # Partition week by week. No future field determines eligibility or weights.
    events = death[:, None] == w
    after = (death[:, None] > w) & (death[:, None] < 999)
    dose = (death[:, None] == 999) & (last[:, None] > w)
    rows = []
    for arm, matrix in (("Unvaccinated", u), ("Vaccinated", v)):
        code = arm[0]
        for matched in (False, True):
            subset = (matrix & overlap) if matched else matrix
            for period, lo, hi in [
                ("2022", FIRST, JAN23),
                ("2023", JAN23, N),
                ("2022–23", FIRST, N),
            ]:
                current = subset & ((w >= lo) & (w < hi))
                time = count(current)
                deaths = count(current & events)
                later = count(current & after)
                dosed = count(current & dose)
                unknown = time - deaths - later - dosed
                assert unknown == count(current & ~(events | after | dose))
                check = next(r for r in validation["totals"] if r["period"] == period)
                k = code.lower() if matched else "all" + code
                assert (deaths, time) == (check[k + "Deaths"], check[k + "Time"])
                rows.append(
                    {
                        "period": period,
                        "arm": arm,
                        "matched": matched,
                        "weeks": time,
                        "deathWeek": deaths,
                        "laterLPZ": later,
                        "laterDoseOnly": dosed,
                        "noLaterDeathOrDose": unknown,
                    }
                )
    closing = []
    for e in validation["yearEnd"]:
        if e["year"] == 2021:
            continue
        stop = JAN23 if e["year"] == 2022 else N
        sel = (v if e["exposed"] else u)[:, stop - FIRST - 1] & (death >= stop)
        if e["scope"] == "matched":
            sel = sel & overlap[:, stop - FIRST - 1]
        item = outcome(sel, stop)
        assert item["records"] == e["presumedSurvivors"]
        assert item["laterDeath"] == e["laterLPZ"]
        assert item["laterDoseOnly"] + item["laterDeath"] <= e["laterAny"]
        more = e["laterAny"] - item["laterDeath"] - item["laterDoseOnly"]
        closing.append(
            {
                "year": e["year"],
                "matched": e["scope"] == "matched",
                "arm": "Vaccinated" if e["exposed"] else "Unvaccinated",
                "atYearEnd": item["records"],
                "laterDeath": item["laterDeath"],
                "laterDoseOnly": item["laterDoseOnly"],
                "onlyClinicalField": more,
                "noLaterEvent": item["records"] - e["laterAny"],
            }
        )

    def spells(matrix):
        contributes = matrix.any(axis=1)
        return {
            "contributed": count(contributes),
            "entryAfterStart": count(contributes & ~matrix[:, 0]),
            "deaths": count(matrix & events),
            "atYearEnd": one(matrix[:, -1] & (death >= N)),
        }

    return {
        "source": DIGEST,
        "window": {
            "firstMonday": MON[FIRST].isoformat(),
            "lastMonday": MON[N - 1].isoformat(),
            "weeks": N - FIRST,
            "lastFullWeekInCatalogue": "2024-W34",
        },
        "confirmed": confirmed_mortality(),
        "opening": opening,
        "allU": spells(u),
        "allV": spells(v),
        "participantsBoth": count(u.any(axis=1) & v.any(axis=1)),
        "newlyDosedOther": count(u.any(axis=1) & (d1 < N) & (brand == 0)),
        "chronology": validation["chronology"],
        "closing": closing,
        "weeks": rows,
        "methods": [
            "Only the original first-infection record is used. DCCI zero, ages reached in 2021 of 87–101. Both entry checks required.",
            "Weeks assigned by Monday. Exposure starts in the first dose week, even if death has the same week. Matched weeks have both groups within sex, five-year birth band and 13-week first-positive block.",
            "Year-end counts start from those assumed to survive the final week. Later events are mutually exclusive in order of LPZ death, dose, hospital field or Long COVID claim. A clinical field alone is counted as a record only. No contact rule establishes follow-up.",
            "Week totals classify each original person-week by LPZ death that week, later LPZ, later dose without LPZ or neither. They do not measure verified time. No future event was used to calculate mortality.",
            "The release extends beyond its stated August 2024 window. The separate date-limited check uses events through ISO week 34, the last full week before the cutoff.",
            "No linked observation or residence spells. The restricted person-time, deaths and ratio are unknown. No medical contact proxy was substituted.",
        ],
        "links": {
            "source": "https://www.nzip.cz/data/2135-covid-19-prehled-populace",
            "methods": "https://www.nzip.cz/data/isin-covid/metodicke-popisy/Otevrena-data-NR-26-30-covid-19-prehled-populace-2024-01.pdf#page=2",
            "insurance": "https://www.uzis.cz/res/file/registry/nrhzs/nrhzs-datove-rozhrani-005-002.pdf#page=20",
            "request": "https://www.nzip.cz/zadosti-o-data",
        },
    }


if __name__ == "__main__":
    os.umask(0o077)
    result = audit(fetch(), verify())
    OUT.write_text(
        json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        "Both implementations agree on person-weeks and deaths. Strict mortality:",
        result["confirmed"]["status"],
    )
