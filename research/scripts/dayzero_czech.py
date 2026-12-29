"""Rebuild aggregate tables from two independent Czech releases. No record linkage.
Use a private working directory. Inputs stay outside the repository and web root.
"""

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import tempfile
import subprocess
import duckdb
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/dayzero"
PRIV = Path.home() / ".covid-lens-inputs"
EXACT = "cz-20240314.tar.xz"
WEEK = "cz-20241011.csv.gz"
DIGEST = {
    EXACT: "7c99723a376ba115cb4661b5464781c886c176a85056749efba49fbbf31b29e5",
    WEEK: "a4e94aa6e589e576e6d9e0b928a89bf0e6b2d32cd0f146332f9da782afd39ac0",
}
PRODUCTS = ["All three", "Pfizer", "Moderna", "AstraZeneca"]
COLUMNS = [
    "product",
    "age",
    "sex",
    "period",
    "window",
    "dose",
    "vDeaths",
    "vTime",
    "cDeaths",
    "cTime",
    "R",
    "S",
    "varianceTerm",
    "vExcludedTime",
    "vExcludedDeaths",
]


def windows(weekly):
    if weekly:
        return [
            ("0+", 0, 10000),
            ("0", 0, 1),
            ("1", 1, 2),
            ("0–1", 0, 2),
            ("2–3", 2, 4),
            ("4–12", 4, 13),
            ("13–25", 13, 26),
            ("26+", 26, 10000),
        ]
    return [
        ("0+", 0, 10000),
        ("0", 0, 1),
        ("1–6", 1, 7),
        ("0–6", 0, 7),
        ("7–13", 7, 14),
        ("0–13", 0, 14),
        ("14–27", 14, 28),
        ("28–89", 28, 90),
        ("90–179", 90, 180),
        ("180+", 180, 10000),
    ]


def make_table(db, raw, weekly):
    if weekly:

        def wk(k):
            return (
                f"((strptime({k},'%G-%V-%u')::DATE - DATE '2020-12-21') // 7)".replace(
                    k, f"({k} || '-1')"
                )
            )

        names = ["Prvni", "Druha", "Treti", "Ctvrta", "Pata", "Sesta", "Sedma"]
        expressions = [
            "Pohlavi as sex",
            "try_cast(left(RokNarozeni,4) as int) as birth",
            "Infekce as inf",
            "DCCI::int as score",
            wk("DatumPozitivity") + " as pos",
            wk("DatumUmrtiLPZ") + " as died",
            wk("Umrti") + " as covid",
        ]
        expressions += [
            wk(f"Datum_{k}_davka") + f" as d{i}" for i, k in enumerate(names, 1)
        ]
        expressions += ["OckovaciLatkaKod_Prvni_davka as p1"]
    else:

        def day(k):
            return f"({k}::date - DATE '2020-12-27')"

        expressions = [
            "Pohlavikod as sex",
            "Rok_narozeni::int as birth",
            day("DatumUmrti") + " as died",
        ]
        expressions += [day(f"Datum_{i}") + f" as d{i}" for i in range(1, 8)]
        expressions += [f"OckovaciLatkaKod_{i} as p{i}" for i in range(1, 8)]
    db.execute(
        "create temp table src as select "
        + ",".join(expressions)
        + " from read_csv(?, all_varchar=true, header=true)",
        [str(raw)],
    )


def histogram(group, start, stop, dead, size, n):
    """Integer half-open ranges [start,stop), with death-day exposure counted."""
    assert np.all((0 <= start) & (start <= stop) & (stop <= n))
    offset = group.astype(np.int64) * (n + 1)

    def bins(arr):
        return np.bincount(arr, minlength=size * (n + 1)).reshape(size, n + 1)

    risk = (bins(offset + start) - bins(offset + stop)).cumsum(axis=1)[:, :n]
    ix = (dead >= start) & (dead < stop)
    events = bins((offset + dead)[ix])[:, :n]
    assert (
        risk.sum() == (stop - start).sum()
        and events.sum() == ix.sum()
        and (risk >= events).all()
    )
    return risk, events


def components(t1, d1, t0, d0):
    """Mantel-Haenszel person-time rate ratio components within overlap."""
    both = (t1 > 0) & (t0 > 0)
    w = t1 / np.maximum(t0 + t1, 1)
    return np.array(
        [
            d1 * both,
            t1 * both,
            d0 * both,
            t0 * both,
            (1 - w) * d1,
            w * d0,
            w * (1 - w) * (d0 + d1),
            t1 * ~both,
            d1 * ~both,
        ]
    )


def report(weekly, db, strict=False, pre_rollout=False, *, explorer_product=None):
    base = dt.date(2020, 12, 21 if weekly else 27)
    n = (
        ((dt.date(2023, 12, 31) - base).days // 7 + 1)
        if weekly
        else (dt.date(2022, 12, 31) - base).days + 1
    )
    stats = {}

    def stat(key, condition):
        stats[key] = db.execute(
            "select count(*) from src where " + condition
        ).fetchone()[0]

    stat("rows", "true")
    stat("allDeathRows", "died is not null")
    stat("noFirstDose", "d1 is null and least(d2,d3,d4,d5,d6,d7) is not null")
    if weekly:
        stat("infectionOne", "inf='1'")
        stat("noRecord", "inf is null")
        stat("noRecordZero", "inf is null and score=0")
        stat("repeatDeaths", "inf in ('2','3') and died is not null")
        stat("missingLPZ", "covid is not null and died is null")
        stat("differentWeeks", "covid<>died")
        stat("negativeGap", "died < pos")
        stat("postDeathDose", "d1 > died")
        entry = "greatest(0,pos+4)"
        if strict:
            # First Monday in calendar year AFTER ISO index year. The DCCI
            # definition can use the whole year of positivity. Do not select
            # on diagnoses accrued in the year of vaccination.
            entry = "greatest(pos+4,((make_date(isoyear(date '2020-12-21'+(pos*7)::int)::int+1,1,1) - date '2020-12-21' + 6)//7))"
        where = f"""inf='1' and pos is not null and score=0
        and birth between 1920 and 2010 and sex in ('1','2')
        and {entry}<{n} and coalesce(died,{n})>={entry}
        and coalesce(d1,{n})>={entry}
        and (d1 is not null or least(d2,d3,d4,d5,d6,d7) is null)
        and (least(d2,d3,d4,d5,d6,d7) is null or least(d2,d3,d4,d5,d6,d7)>=d1)"""
        age = "case when birth>=2005 then '7–16' when birth>=1995 then '17–26' when birth>=1985 then '27–36' when birth>=1975 then '37–46' when birth>=1965 then '47–56' when birth>=1955 then '57–66' when birth>=1945 then '67–76' else '77–101' end"
        # Week 0 contains the first injection date. For the pre-rollout
        # analysis require a positive test strictly before this week.
        if pre_rollout:
            where += " and pos<0"
        stratum = "floor(pos / 13)"
    else:
        stat("missingSex", "sex is null")
        stat("diedFirstDose", "died=d1")
        stat("diedAnyDose", "died in (d1,d2,d3,d4,d5,d6,d7)")
        stat("lateFirst", f"d1>={n}")
        entry = "0"
        where = f"""birth<=2016 and sex in ('F','M') and coalesce(died,{n})>=0
        and (d1 is not null or least(d2,d3,d4,d5,d6,d7) is null)"""
        age = "case when birth>=2010 then '5–11' when birth>=2004 then '12–17' when birth>=1992 then '18–29' when birth>=1982 then '30–39' when birth>=1972 then '40–49' when birth>=1962 then '50–59' when birth>=1952 then '60–69' when birth>=1942 then '70–79' else '80+' end"
        stratum = "1"
    stat("cohort", where)
    common = f"""select *, {entry} as ent, {age} as ageband,
    case when sex in ('M','1') then 'Male' else 'Female' end as label,
    dense_rank() over(order by birth,sex,{stratum})::int-1 as g
    from src where {where}"""
    db.execute("create or replace temp table elig as " + common)
    meta = db.sql("select distinct g,ageband,label from elig order by g").fetchall()
    ng = len(meta)
    assert meta[-1][0] == ng - 1
    ages = np.array([i[1] for i in meta])
    sexes = np.array([i[2] for i in meta])

    def fetch(fields):
        return [
            v for v in db.sql("select " + fields + " from elig").fetchnumpy().values()
        ]

    g, begin, dead, first = fetch(f"g,ent,coalesce(died,{n}) as d, least(d1,{n}) as f")
    end = np.minimum(dead + 1, n)
    assert np.all(begin <= first) and np.all(end > begin)
    t0, d0 = histogram(g, begin, np.minimum(first, end), dead, ng, n)
    stats.update(
        unvaccinatedTime=int(t0.sum()),
        unvaccinatedDeaths=int(d0.sum()),
        followup=int((end - begin).sum()),
        deaths=int((dead < n).sum()),
        vaccinated=int((first < end).sum()),
        day0=int(((first == dead) & (dead < n)).sum()),
    )
    assert d0.sum() + ((dead >= first) & (dead < n)).sum() == stats["deaths"]
    divisions = [("All", 0, n)]
    for year in range(2021, 2024 if weekly else 2023):
        for half in [1, 2]:
            left = dt.date(year, 1 if half == 1 else 7, 1)
            right = dt.date(year, 7, 1) if half == 1 else dt.date(year + 1, 1, 1)

            def index(t):
                return min(
                    n,
                    max(
                        0,
                        ((t - base).days + (6 if weekly else 0))
                        // (7 if weekly else 1),
                    ),
                )

            divisions.append(
                (
                    str(year) + " H" + str(half),
                    0 if year == 2021 and half == 1 else index(left),
                    index(right),
                )
            )
    result = []
    labels = ["All"] + sorted(set(ages), key=lambda a: int(a.split("–")[0].strip("+")))
    geo = [
        (
            a,
            b,
            ((ages == a) if a != "All" else np.ones(ng, dtype=bool))
            & ((sexes == b) if b != "All" else True),
        )
        for a in labels
        for b in ["All", "Female", "Male"]
    ]

    def push(t1, d1, p, w, dose):
        matrix = components(t1, d1, t0, d0)
        if explorer_product:
            # Standardise the two absolute rates to the same distribution.
            weight = t1 * t0 / np.maximum(t1 + t0, 1)
            matrix = np.concatenate((matrix, weight[None, :, :]))
        for period, L, H in divisions:
            summary = matrix[:, :, L:H].sum(axis=2)
            for ageband, sex, mask in geo:
                vals = summary[:, mask].sum(axis=1)
                if vals[1] + vals[7] < 100:
                    continue
                numbers = [
                    int(x) if i not in (4, 5, 6, 9) else round(float(x), 10)
                    for i, x in enumerate(vals)
                ]
                result.append([p, ageband, sex, period, w, dose, *numbers])

    # A missing second-dose sequence number is common after Janssen.
    # First-product analysis retains later follow-up without redefining product.
    doses = ["First"] if weekly else ["First", "Dose 1", "Dose 2", "Dose 3", "Dose 4"]
    if explorer_product:
        assert not weekly
        doses.extend(["Dose 5", "Dose 6", "Dose 7"])
        aggregate = {"Latest": {}, "Dose 5+": {}}
    for dose in doses:
        index = 1 if dose == "First" else int(dose[-1])
        nextdose = ",".join("d" + str(i) for i in range(index + 1, 8))
        expression = (
            explorer_product(f"p{index}")
            if explorer_product
            else f"case p{index} when 'CO01' then 1 when 'CO02' then 2 when 'CO03' then 3 else 0 end"
        )
        g, dead, start, nxt, prod = (
            fetch(f"""g,coalesce(died,{n}) as d,least(d{index},{n}) as a,
        {f"least({nextdose},{n})" if nextdose else n} as b,{expression} as p""")
        )
        stop = np.minimum(dead + 1, nxt if dose != "First" else n)
        good = (start < stop) & (prod > 0)
        byProduct = []
        for code in (1, 2, 3):
            idx = good & (prod == code)
            group, orig, last, deaths = [x[idx] for x in (g, start, stop, dead)]
            byProduct.append((group, orig, last, deaths))
        for window, a, b in windows(weekly):
            if (
                not explorer_product
                and dose != "First"
                and window not in ("0+", "0", "1–6", "7–13", "0–13")
            ):
                continue
            totalT = np.zeros_like(t0)
            totalD = np.zeros_like(d0)
            for name, (group, orig, last, deaths) in zip(
                PRODUCTS[1:], byProduct, strict=True
            ):
                x = np.minimum(orig + a, last)
                y = np.minimum(orig + b, last)
                T, D = histogram(group, x, y, deaths, ng, n)
                totalT += T
                totalD += D
                if index < 5:
                    push(T, D, name, window, dose)
                if explorer_product and dose != "First":
                    for label in ["Latest", "Dose 5+"] if index >= 5 else ["Latest"]:
                        pooled = aggregate[label]
                        if (name, window) not in pooled:
                            pooled[name, window] = np.zeros((2, ng, n), dtype=np.int64)
                        pooled[name, window][0] += T
                        pooled[name, window][1] += D
            if index < 5:
                push(totalT, totalD, PRODUCTS[0], window, dose)
            if dose == "First" and window == "0+":
                stats["threeTime"] = int(totalT.sum())
                stats["threeDeaths"] = int(totalD.sum())
            if dose == "First" and window == "0":
                stats["threeDay0"] = int(totalD.sum())
            if dose == "First" and window in ("0–13", "0–1"):
                stats["threeEarlyDeaths"] = int(totalD.sum())
    if explorer_product:
        # Pool exposure and deaths first, so each comparator enters only once.
        for label, pooled in aggregate.items():
            for window, _, _ in windows(False):
                combined = np.zeros((2, ng, n), dtype=np.int64)
                for name in PRODUCTS[1:]:
                    pair = pooled[name, window]
                    combined += pair
                    push(*pair, name, window, label)
                push(*combined, PRODUCTS[0], window, label)
    stats["otherDeaths"] = (
        stats["deaths"] - stats["threeDeaths"] - stats["unvaccinatedDeaths"]
    )
    stats["otherTime"] = (
        stats["followup"] - stats["threeTime"] - stats["unvaccinatedTime"]
    )
    assert stats["otherDeaths"] >= 0 and stats["otherTime"] >= 0
    fields = COLUMNS + (["weight"] if explorer_product else [])
    return dict(columns=fields, stats=stats, rows=result)


def run(weekly):
    path = PRIV / (WEEK if weekly else EXACT)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == DIGEST[path.name]
    with tempfile.TemporaryDirectory() as work, duckdb.connect() as db:
        raw = Path(work) / "input.csv"
        with raw.open("wb") as out:
            subprocess.run(
                ["gzip", "-cd", str(path)] if weekly else ["tar", "-xOf", str(path)],
                stdout=out,
                check=True,
            )
        db.execute("set threads=6")
        db.execute("set temp_directory=?", [work])
        make_table(db, raw, weekly)
        result = report(weekly, db, strict=weekly)
        if weekly:
            result["sensitivity"] = report(True, db)
            result["preRollout"] = report(True, db, strict=True, pre_rollout=True)
        result["sources"] = [
            dict(
                id="cz-week" if weekly else "cz-day",
                file=path.name,
                bytes=path.stat().st_size,
                sha256=DIGEST[path.name],
                issuer="Czech Ministry of Health · NZIP"
                if weekly
                else "ÚZIS · Palacký University copy",
                title="Population overview · vaccination, infection, DCCI and death week"
                if weekly
                else "Population and COVID-19 vaccination · anonymous dated records",
                date="2024-10-11" if weekly else "2024-03-14",
                url="https://www.nzip.cz/data/2135-covid-19-prehled-populace"
                if weekly
                else "https://github.com/PalackyUniversity/uzis-data-analysis/tree/main/data",
                download="https://media.githubusercontent.com/media/skirsch/KCOR/main/data/Czech/Otevrena-data-NR-26-30-COVID-19-prehled-populace-2024-01.csv.gz"
                if weekly
                else "https://media.githubusercontent.com/media/PalackyUniversity/uzis-data-analysis/main/data/Vesely_106_202403141131.tar.xz",
                csvSHA256=hashlib.sha256(raw.read_bytes()).hexdigest(),
            )
        ]
        print(result["stats"], len(result["rows"]))
        (OUT / ("weekly.json" if weekly else "daily.json")).write_text(
            json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n"
        )


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=["daily", "weekly"])
    only = parser.parse_args().only
    if only != "daily":
        run(True)
    if only != "weekly":
        run(False)
