"""Audit the Czech age 77–101 estimate, retaining the original weekly risk sets.

Run locally in the same environment as dayzero_czech.py. Never export episode rows.
"""

import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile

import duckdb
import numpy as np
from dayzero_czech import PRIV, WEEK, DIGEST, histogram, components, PRODUCTS, ROOT

OUT = ROOT / "data/older"
BASE = dt.date(2020, 12, 21)
N = (dt.date(2023, 12, 31) - BASE).days // 7 + 1
MON = [BASE + dt.timedelta(weeks=i) for i in range(N)]
PERIODS = ["All"] + [f"{y} H{h}" for y in range(2021, 2024) for h in (1, 2)]
TIME = np.array(
    [max(0, m.year - 2021) * 2 + 1 + int(m.month >= 7 and m.year >= 2021) for m in MON]
)
AGE = ["77–101", "77–81", "82–86", "87–91", "92–96", "97–101", "77–86", "87–101"]
SEX = ["Both", "Female", "Male"]
DOSES = ["All", "1", "2", "3", "4", "5+"]
COLS = [
    "vDeaths",
    "vTime",
    "uDeaths",
    "uTime",
    "R",
    "S",
    "varianceTerm",
    "lostTime",
    "lostDeaths",
    "crude",
    "ratio",
    "low",
    "high",
]


def prepare(db, file, *, last_birth=1940):
    # Load only fields necessary for this analysis, including every dose date.
    def week(field):
        return (
            f"((strptime({field} || '-1','%G-%V-%u')::DATE - DATE '2020-12-21') // 7)"
        )

    datecodes = ["Prvni", "Druha", "Treti", "Ctvrta", "Pata", "Sesta", "Sedma"]
    extra = ", ".join(
        week(f"Datum_{s}_davka") + f" as d{i}, OckovaciLatkaKod_{s}_davka as p{i}"
        for i, s in enumerate(datecodes, 1)
    )
    read = "read_csv(?,header=true,all_varchar=true)"
    db.execute(
        f"""create temp table t as select try_cast(left(RokNarozeni,4) as int) as birth, ID::bigint > 12580942 as high_id, Pohlavi::int as sex, DCCI::int as score, TypTestu as test, bin_Hospitalizace is not null as hosp,
        {week("DatumPozitivity")} as pos, {week("DatumUmrtiLPZ")} as death,
        {week("Umrti")} as covid, {extra} from {read} where
        try_cast(left(RokNarozeni,4) as int) between 1920 and {int(last_birth)}
        and Infekce='1' and Pohlavi in ('1','2') and DatumPozitivity is not null""",
        [str(file)],
    )
    db.execute(f"""create temp view src as select *,
         greatest(pos+4,((make_date(isoyear(date '2020-12-21'+(pos*7)::int)::int+1,1,1) - date '2020-12-21' + 6)//7)) as ent,
         greatest(pos+4,0) as early,
         case p1 when 'CO01' then 1 when 'CO02' then 2 when 'CO03' then 3 else 0 end as brand,
         least(d2,d3,d4,d5,d6,d7) as later from t""")


def cohort(db, cond="score=0", entry="ent"):
    d = db.sql(f"""select birth,sex,score,hosp,coalesce(test,'Unknown') as test,pos,{entry} as start,brand,
            least(death,{N}) as dead,least(covid,{N}) as cov,
            {",".join(f"least(d{i},{N}) as d{i}" for i in range(1, 8))},
            {",".join(f"coalesce(p{i},'-') as p{i}" for i in range(1, 8))}
            from src where {cond} and {entry}<{N} and coalesce(death,{N})>={entry}
            and coalesce(d1,{N})>={entry}
            and (d1 is not null or later is null) and (later is null or later>=d1)
            order by birth,sex,pos,d1,death""").fetchnumpy()
    return {k: np.asarray(v) for k, v in d.items()}


def numbers(arr):
    v, x, u, y, r, s, z, _, _ = arr
    q = r / s if s > 0 else None
    factor = (
        math.exp(1.95996398454 * math.sqrt(z / (r * s)))
        if v >= 10 and u >= 10 and r * s > 0
        else None
    )
    return [
        int(a) if k not in (4, 5, 6) else round(float(a), 10) for k, a in enumerate(arr)
    ] + [
        round(float(val), 8) if val is not None else None
        for val in [
            v * y / (u * x) if u * x > 0 else None,
            q,
            q / factor if factor else None,
            q * factor if factor else None,
        ]
    ]


class Study:
    def __init__(self, d, keys=("birth", "sex", "block")):
        self.d = d
        self.n = len(d["birth"])
        self.dead = d["dead"]
        self.end = np.minimum(self.dead + 1, N)
        self.start = d["start"]
        self.first = d["d1"]
        self.take = (d["brand"] > 0) & (self.first < self.end)
        d["block"] = d["pos"] // 13
        d["month"] = d["pos"] // 4
        d["wave"] = d["pos"] // 52
        _, self.g = np.unique(
            np.column_stack(
                [np.unique(d[k], return_inverse=True)[1] for k in keys]
                or [np.zeros(self.n)]
            ),
            axis=0,
            return_inverse=True,
        )
        self.ng = self.g.max() + 1
        self.t0, self.d0 = histogram(
            self.g, self.start, np.minimum(self.first, self.end), self.dead, self.ng, N
        )
        self.v, self.a = histogram(
            self.g[self.take],
            self.first[self.take],
            self.end[self.take],
            self.dead[self.take],
            self.ng,
            N,
        )
        self.m = components(self.v, self.a, self.t0, self.d0)
        self.bands = np.zeros(self.ng, int)
        self.sexes = np.zeros(self.ng, int)
        self.bands[self.g] = (1940 - d["birth"]) // 5 + 1
        self.sexes[self.g] = 3 - d["sex"]

    def result(self, period=None):
        mask = TIME == period if period else slice(None)
        return numbers(self.m[:, :, mask].sum(axis=(1, 2)))

    def profile(self):
        return dict(
            n=self.n,
            vaccinated=int(self.take.sum()),
            allU=int(self.d0.sum()),
            allUt=int(self.t0.sum()),
            commonStrata=int(((self.v > 0) & (self.t0 > 0)).sum()),
            unopposedU=int(self.d0[self.v == 0].sum()),
            unopposedUt=int(self.t0[self.v == 0].sum()),
        )

    def comparisons(self, start, end, choice):
        use = choice & self.take & (end > start)
        t, a = histogram(self.g[use], start[use], end[use], self.dead[use], self.ng, N)
        return components(t, a, self.t0, self.d0)

    def grid(self):
        rows = []
        d = self.d
        days = np.arange(N)
        # Individuals retain their first brand. A new numbered dose starts
        # an interval and ends the previous one, even across a brand change.
        for p, brand in enumerate(PRODUCTS):
            use = (d["brand"] == p) if p else self.take
            total = np.zeros_like(self.m)
            for k, dose in enumerate(DOSES):
                first = d[f"d{k}"] if k else self.first
                end = np.minimum(self.end, d[f"d{k + 1}"]) if k and k < 5 else self.end
                m = self.comparisons(first, end, use)
                if k:
                    total += m
                else:
                    whole = m
                for j, period in enumerate(PERIODS):
                    by_group = m[:, :, (TIME == j) if j else (days >= 0)].sum(axis=2)
                    for i, age in enumerate(AGE):
                        for b, sex in enumerate(SEX):
                            bands = {
                                0: self.bands > 0,
                                6: self.bands <= 2,
                                7: self.bands >= 3,
                            }.get(i, self.bands == i)
                            keep = bands & ((self.sexes == b) if b else True)
                            a = by_group[:, keep].sum(axis=1)
                            if a[1] + a[7] >= 100:
                                rows.append(
                                    [brand, dose, age, sex, period, *numbers(a)]
                                )
            assert np.array_equal(
                total[[0, 1, 7, 8]].sum(axis=(1, 2)),
                whole[[0, 1, 7, 8]].sum(axis=(1, 2)),
            )
        return rows

    def since(self):
        rows = []
        for i in range(1, 6):
            start = self.d[f"d{i}"]
            # Stop at the next numbered dose including for dose five.
            end = np.minimum(self.end, self.d[f"d{i + 1}"])
            for label, l, r in [
                ("0", 0, 1),
                ("1–2", 1, 3),
                ("0–2", 0, 3),
                ("3–12", 3, 13),
                ("13–25", 13, 26),
                ("26–51", 26, 52),
                ("52+", 52, N),
            ]:
                a = self.comparisons(
                    start + l, np.minimum(start + r, end), self.take
                ).sum(axis=(1, 2))
                if a[1] + a[7] >= 100:
                    rows.append([str(i), label, *numbers(a)])
        return rows


def cross_check(db):
    # Independent risk-set check. Expand each original episode into weeks and
    # aggregate in SQL, avoiding the interval histograms and NumPy estimator.
    return db.execute(f"""with risk as (
        select birth,sex,floor(pos/13) as block,w,
        count(*) filter(where w>=d1 and brand>0) as v,
        count(*) filter(where w>=d1 and brand>0 and w=death) as a,
        count(*) filter(where d1 is null or w<d1) as u,
        count(*) filter(where (d1 is null or w<d1) and w=death) as b
        from src,unnest(range(ent,least(death+1,{N}))) as weeks(w)
        where score=0 and coalesce(d1,{N})>=ent and (later is null or later>=d1)
        group by all having v>0 and u>0)
        select sum(a),sum(v),sum(b),sum(u),sum(a*u/(u+v))/sum(b*v/(u+v))
        from risk""").fetchall()[0]


def split_score(db, cond, entry="ent"):
    pop = cohort(db, cond, entry)
    res = []
    for group in [pop["birth"] >= 1935, pop["birth"] <= 1930]:
        subset = {k: v[group] for k, v in pop.items()}
        study = Study(subset, ("birth", "sex", "block", "score"))
        res.append(
            dict(
                values=study.result(),
                n=study.n,
                periods=[study.result(i) for i in range(1, 7)],
            )
        )
    return res


def diagnostics(db, d, main):
    bad = d["cov"] < d["start"]
    info = dict(
        conflicts=int(bad.sum()),
        missingLPZ=int((bad & (d["dead"] == N)).sum()),
        noDose=int((bad & (d["d1"] == N)).sum()),
        noTest=int((bad & (d["test"] == "Unknown")).sum()),
        allMissingTest=int((d["test"] == "Unknown").sum()),
        vTime=int((main.end - main.first)[bad & main.take].sum()),
        uTime=int((np.minimum(main.first, main.end) - main.start)[bad].sum()),
        knownLater=int(
            ((d["cov"] >= d["start"]) & (d["cov"] < N) & (d["dead"] == N)).sum()
        ),
    )
    assert info["conflicts"] == 206 and info["noDose"] == 202
    sql = cross_check(db)
    assert (
        np.allclose(sql[:4], main.result()[:4])
        and abs(sql[4] - main.result()[-3]) < 1e-8
    )
    info["sql"] = list(sql)
    info["index"] = []
    for start, stop, year in [(-200, 2, 2020), (2, 54, 2021), (54, 106, 2022)]:
        match = (d["pos"] >= start) & (d["pos"] < stop)
        info["index"].append(
            [
                year,
                int(match.sum()),
                int((match & main.take).sum()),
                int((match & bad).sum()),
            ]
        )
    return info


BRANDS = [["CO01", "CO08", "CO09", "CO20", "CO21"], ["CO02", "CO15", "CO19"], ["CO03"]]


def current(study):
    d = study.d
    rows = []
    for i in range(1, 6):
        first = d[f"d{i}"]
        end = np.minimum(study.end, d[f"d{i + 1}"]) if i < 5 else study.end
        eligible = study.take & (first < end)
        # One sixth injection, same manufacturer as fifth. Keep 5+ together.
        assert not np.any(study.take & (d[f"d{i + 1}"] < N) & (d[f"d{i + 1}"] <= first))
        if i == 5:
            assert np.all(
                d["p6"][study.take & (d["d6"] < study.end)]
                == d["p5"][study.take & (d["d6"] < study.end)]
            )
            assert not np.any(study.take & (d["d7"] < study.end))
        assert set(d[f"p{i}"][eligible]) <= set(sum(BRANDS, []) + ["CO04"])
        for j, codes in enumerate(BRANDS, 1):
            use = eligible & np.isin(d[f"p{i}"], codes)
            a = study.comparisons(first, end, use).sum(axis=(1, 2))
            if a[1] + a[7] >= 100:
                rows.append(
                    [
                        PRODUCTS[j],
                        DOSES[i],
                        int(use.sum()),
                        int((use & (d["brand"] != j)).sum()),
                        *numbers(a),
                    ]
                )
    return rows


def broader():
    """Comparable all-history Czech rates in full months shared with England."""
    import subprocess
    from dayzero_czech import EXACT

    file = PRIV / EXACT
    assert hashlib.sha256(file.read_bytes()).hexdigest() == DIGEST[EXACT]
    with tempfile.TemporaryDirectory() as work, duckdb.connect() as db:
        raw = Path(work) / "daily.csv"
        with raw.open("wb") as stream:
            subprocess.run(["tar", "-xOf", str(file)], stdout=stream, check=True)
        db.execute("set threads=6")
        db.execute("set temp_directory=?", [work])
        db.execute(
            """create temp table dated as select Rok_narozeni::int as birth,Pohlavikod as sex, Datum_1::date as first,
          DatumUmrti::date as died from read_csv(?,header=true,all_varchar=true)
          where Rok_narozeni::int<=1942 and Pohlavikod in ('F','M') and (DatumUmrti is null or DatumUmrti::date>=date '2021-04-01')
          and (Datum_1 is not null or least(Datum_2,Datum_3,Datum_4,Datum_5,Datum_6,Datum_7) is null)""",
            [str(raw)],
        )
        results = []
        for basis, adjust in [
            ("Year reached", "0"),
            ("July birthday", "if(month(m)<7,1,0)"),
        ]:
            vals = db.sql(f"""with monthly as (
                select m, sex, if(year(m)-birth-{adjust}>=90,90,80) as age,
                m::date as l, least((m+interval 1 month)::date,died+1) as r,
                first,died
                from dated cross join generate_series(date '2021-04-01',date '2022-12-01',interval 1 month) as months(m)
                where year(m)-birth-{adjust}>=80 and (died is null or died>=m))
                select age,year(m),quarter(m),month(m),sex,
                sum(if(died>=l and died<r and first<=died,1,0)) as a,
                sum(if(first is null,0,greatest(0,r-greatest(first,l)))) as v,
                sum(if(died>=l and died<r and (first>died or first is null),1,0)) as b,
                sum(greatest(0,least(first,r)-l)) as u,
                sum(r-l) as days,count_if(died>=l and died<r) as deaths
                from monthly group by all order by all""").fetchall()
            assert len(vals) == 84 and all(
                v + u == t and a + b == y and v * u > 0 for *_, a, v, b, u, t, y in vals
            )
            M = components(*np.asarray([[r[i] for r in vals] for i in (6, 5, 8, 7)]))
            for age, label in [(0, "80+"), (80, "80–89"), (90, "90+")]:
                for k, period in enumerate(
                    ["Apr 2021 – Dec 2022", "2021 H1", "2021 H2", "2022 H1", "2022 H2"]
                ):
                    use = [
                        (not age or row[0] == age)
                        and (not k or (row[1] - 2021) * 2 + (row[2] + 1) // 2 == k)
                        for row in vals
                    ]
                    results.append(
                        [basis, label, period, *numbers(M[:, use].sum(axis=1))]
                    )
        return results


def baseline(d):
    # Compare groups defined at a common landmark. Keep later switches in the
    # original landmark group and start time for both on the same Monday.
    outputs = []
    for mark in [28, 54, 80, 106, 132]:
        keep = (
            (d["start"] <= mark)
            & (d["dead"] >= mark)
            & ((d["d1"] > mark) | (d["brand"] > 0))
        )
        subset = {k: v[keep].copy() for k, v in d.items()}
        delayed = (
            (subset["d1"] > mark)
            & (subset["d1"] < N)
            & (subset["d1"] <= subset["dead"])
        )
        subset["start"][:] = mark
        subset["d1"] = np.where(subset["d1"] <= mark, mark, N)
        # 26 weeks or end of data. Late deaths contribute no events.
        finish = min(N, mark + 26)
        study = Study(subset)
        outputs.append(
            dict(
                week=MON[mark].isoformat(),
                n=study.n,
                v=int(study.take.sum()),
                later=int((delayed & (d["d1"][keep] < finish)).sum()),
                values=numbers(study.m[:, :, mark:finish].sum(axis=(1, 2))),
            )
        )
    return outputs


def assess(db):
    d = cohort(db)
    main = Study(d)
    old = json.loads((ROOT / "data/dayzero/weekly.json").read_text())
    rows = main.grid()
    for row in rows:
        p, k, a, s, t, *values = row
        if a == AGE[0] and k == "All":
            original = next(
                r
                for r in old["rows"]
                if r[:6] == [p, a, "All" if s == "Both" else s, t, "0+", "First"]
            )
            assert np.allclose(values[:9], original[6:], atol=1e-8, rtol=0)
    print("profile", main.profile())
    print("original", main.result())
    for row in rows:
        if (
            sum(
                v != base
                for v, base in zip(row[:5], [PRODUCTS[0], "All", AGE[0], "Both", "All"])
            )
            == 1
        ):
            print(
                *[v for v in row[:5] if v not in [PRODUCTS[0], "All", AGE[0], "Both"]],
                *row[5:9],
                *(round(v, 3) if v is not None else None for v in row[-4:]),
            )
    checks = []

    def add(name, c):
        print(name, c.n, c.result()[:4], c.result()[-4:])
        checks.append(
            dict(
                name=name,
                profile=c.profile(),
                values=c.result(),
                periods=[c.result(i) for i in range(1, 7)],
            )
        )

    add("Original", main)
    for name, keys in [
        ("Calendar week", ()),
        ("Week + age + sex", ("birth", "sex")),
        ("4-week infection blocks", ("birth", "sex", "month")),
        ("Exact infection week", ("birth", "sex", "pos")),
        ("Match test and hospital flag", ("birth", "sex", "block", "test", "hosp")),
    ]:
        add(name, Study(d, keys))
    for name, cond, entry in [
        ("Exclude death conflicts", "score=0 and (covid is null or covid>=ent)", "ent"),
        ("Known test type", "score=0 and test is not null", "ent"),
        (
            "Both checks",
            "score=0 and (covid is null or covid>=ent) and test is not null",
            "ent",
        ),
        (
            "PCR in 2020, no conflict",
            "score=0 and pos<2 and test='PCR' and (covid is null or covid>=ent)",
            "ent",
        ),
        ("Positive before rollout", "score=0 and pos<0", "ent"),
        ("First positive in 2020", "score=0 and pos<2", "ent"),
        ("First positive in 2021", "score=0 and pos>=2 and pos<54", "ent"),
        ("First positive in 2022", "score=0 and pos>=54 and pos<106", "ent"),
        ("Earlier entry", "score=0", "early"),
        ("PCR only", "score=0 and test='PCR'", "ent"),
        ("No hospital flag", "score=0 and not hosp", "ent"),
        ("Hospital flag", "score=0 and hosp", "ent"),
        ("DCCI 1", "score=1", "ent"),
        ("DCCI 2+", "score>=2", "ent"),
        ("All scores", "true", "ent"),
    ]:
        c = cohort(db, cond, entry)
        if c["birth"].size:
            add(
                name,
                Study(
                    c,
                    ("birth", "sex", "block", "score")
                    if name in ("All scores", "DCCI 2+")
                    else ("birth", "sex", "block"),
                ),
            )
        checks[-1]["split"] = split_score(db, cond, entry)
    # Row ordinals cannot identify which records changed between vintages.
    # This stress test simply asks what truncation by ID would do.
    add("ID cutoff only", Study(cohort(db, "score=0 and not high_id")))
    either = cohort(db, "score=0 and (covid is null or covid>=ent)")
    either["dead"] = np.minimum(either["dead"], either["cov"])
    add("Earlier of both dates", Study(either))
    checks[0]["split"] = split_score(db, "score=0")
    assert tuple(main.result()[:4]) == (377, 525806, 256, 375856)
    return dict(
        columns=["product", "dose", "age", "sex", "period"] + COLS,
        rows=rows,
        since=main.since(),
        checks=checks,
        review=diagnostics(db, d, main),
        current=current(main),
        landmarks=baseline(d),
        rules=[
            dict(name=j, rows=Study(cohort(db, cond)).grid())
            for j, cond in [
                (
                    "Exclude death conflicts",
                    "score=0 and (covid is null or covid>=ent)",
                ),
                (
                    "Both checks",
                    "score=0 and (covid is null or covid>=ent) and test is not null",
                ),
            ]
        ],
    )


def run(file):
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as work, duckdb.connect() as db:
        db.execute("set threads=6")
        db.execute("set temp_directory=?", [work])
        prepare(db, file)
        result = assess(db)
        result["broader"] = broader()
        dest = OUT / "czech.json"
        dest.write_text(
            json.dumps(
                result, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            )
            + "\n"
        )


if __name__ == "__main__":
    assert hashlib.sha256((PRIV / WEEK).read_bytes()).hexdigest() == DIGEST[WEEK]
    run(PRIV / WEEK)
