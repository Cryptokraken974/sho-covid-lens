"""Case severity screen and recorded deaths after a long COVID claim. No person linkage."""

import json
import math

from ade_inputs import OUT, PRODUCTS, ROOT, data, product

N = 158  # 2024-W01
ENDPOINTS = ["ICU with COVID primary", "All-cause death"]
BANDS = [
    "Any earlier week",
    "Same week",
    "1 week",
    "2–7 weeks",
    "8–25 weeks",
    "26+ weeks",
]
YEARS = ["2021–23", "2021", "2022", "2023"]
COLUMNS = [
    "endpoint",
    "year",
    "product",
    "lag",
    "vCases",
    "vEvents",
    "uCases",
    "uEvents",
    "lostCases",
    "lostEvents",
    "vPer1000",
    "uPer1000",
    "ratio",
    "low",
    "high",
]


def run(db):
    codes = ",".join(f"{product(f'p{i}')} as b{i}" for i in range(1, 8))

    def latest(prefix):
        return (
            "case "
            + " ".join(f"when d{i}<=pos then {prefix}{i}" for i in range(7, 0, -1))
            + " end"
        )

    # Eligibility rules are based on recorded test, sex and time, no score restriction.
    db.execute(
        f"""create temp table t as select *,{codes} from src where birth between 1920 and 2010 and test in ('AG','PCR')"""
    )
    db.execute(f"""create temp table cases as with c as (
          select *, {latest("b")} brand, pos-({latest("d")}) lag_w
          from t where pos>=2 and pos<{N}-3 and (died is null or died>=pos) and (reported is null or reported>=pos))
        select sex,birth,pos,year(date '2020-12-21'+pos*7) as yr, test,coalesce(brand,-1) as prod,
        case when lag_w is null then -1 when lag_w=0 then 1 when lag_w=1 then 2 when lag_w<8 then 3 when lag_w<26 then 4 else 5 end as timeband,
        count(*) n,count(*) filter(primary_covid='1' and icu-pos between 0 and 3) a,
        count(*) filter(died-pos between 0 and 3) d
        from c group by all""")
    inventory = db.sql(
        "select prod,sum(n),sum(a),sum(d) from cases group by 1 order by 1"
    ).fetchall()
    db.execute(
        """create temp table ref as select sex,birth,pos,test,n as u,a as icu0,d as death0 from cases where prod=-1"""
    )
    # Comparators repeat between exposure rows. Pool case counts before computing weights.
    db.execute("""create temp table paired as
        with x as (
        select sex,birth,pos,test,yr,if(pool,0,prod) as pr,if(earlier,0,timeband) as lagged,
            sum(n)::double v,sum(a)::double icu1,sum(d)::double death1
        from cases cross join (values(false),(true)) as x(pool)
            cross join (values(false),(true)) as y(earlier)
        where prod>0 and (not earlier or timeband>1)
        group by all)
        select x.*,coalesce(u,0)::double u,coalesce(icu0,0)::double icu0,coalesce(death0,0)::double death0
        from x left join ref using(sex,birth,pos,test)""")
    result = []
    for endpoint, name in enumerate(["icu", "death"]):
        sql = f"""with x as (select *,{name}1 a,{name}0 b,v+u t from paired)
        select coalesce(yr,0),pr,lagged,
          sum(if(u>0,v,0)),sum(if(u>0,a,0)),sum(u),sum(b),sum(if(u=0,v,0)),sum(if(u=0,a,0)),
          sum(a*u/t),sum(b*v/t),sum(v*u/t),sum((a+b)*v*u/t^2-a*b/t)
          from x group by grouping sets ((yr,pr,lagged),(pr,lagged)) order by 1,2,3"""
        for year, p, k, v, a, u, b, l, m, r, s, w, z in db.sql(sql).fetchall():
            if v + l < 100:
                continue
            ratio = r / s if s > 0 else None
            fac = (
                math.exp(1.95996398454 * math.sqrt(max(0, z) / (r * s)))
                if r * s and min(a, b) >= 10
                else None
            )
            result.append(
                [
                    endpoint,
                    year - 2020 if year else 0,
                    p,
                    k,
                    *[int(n) for n in (v, a, u, b, l, m)],
                    *[
                        round(f, 6) if f is not None else None
                        for f in (
                            1000 * r / w if w else None,
                            1000 * s / w if w else None,
                            ratio,
                            ratio / fac if fac else None,
                            ratio * fac if fac else None,
                        )
                    ],
                ]
            )
    # Require the claim before vaccination and 12+ weeks after first positive.
    # Select the first later vaccination of any kind, without using future outcomes.
    db.execute(f"""create temp table lc as
       with q as (select *,least({",".join(f"if(d{i}>lc,d{i},null)" for i in range(1, 8))}) next_shot from t
       where lc-pos>=12 and lc<{N} and (died is null or died>=lc) and (reported is null or reported>=lc))
       select *,case {" ".join(f"when d{i}=next_shot then b{i}" for i in range(7, 0, -1))} else 0 end as brand,
       least({",".join(f"if(d{i}>next_shot,d{i},null)" for i in range(1, 8))}) further from q""")
    flow = db.sql(f"""select count(*),count(*) filter(next_shot is not null and next_shot<{N}),
        count(*) filter(next_shot<{N}-12 and brand>0),count(*) filter(next_shot<{N}-12 and brand>0 and (died<next_shot or reported<next_shot)),
        count(*) filter(died-lc between 0 and 12 and lc<{N}-12),
        count(*) filter(lc<{N}-12)
        from lc""").fetchall()[0]
    db.execute(f"""create temp table post as select *,died-next_shot as delta, least(further-next_shot,13,died-next_shot+1) as span
                  from lc where next_shot<{N}-12 and brand>0 and coalesce(died,999)>=next_shot and coalesce(reported,999)>=next_shot""")
    subsequent = []
    for lo, hi in [(0, 0), (1, 1), (2, 3), (4, 7), (8, 12), (0, 12)]:
        for (
            p,
            n,
            b,
            d,
            t,
        ) in db.sql(f"""select coalesce(brand,0),count(*),count(*) filter(span>{lo}),
               count(*) filter(delta between {lo} and {hi} and delta<span),
               sum(greatest(least(span,{hi + 1})-{lo},0))
               from post group by grouping sets((brand),()) order by 1""").fetchall():
            subsequent.append([p, lo, hi, n, b, d, t])
    assert subsequent[0][3] == flow[2] - flow[3]
    assert sum(r[5] for r in subsequent if r[0] == 0 and r[2] - r[1] < 12) == next(
        r[5] for r in subsequent if r[0] == 0 and r[2] == 12 and r[1] == 0
    )
    checks = db.sql(
        """select count(*),count(lc),count(*) filter(lc<pos),count(*) filter(lc>died),count(*) filter(died<pos),count(*) filter(d1>died) from src"""
    ).fetchall()[0]
    return {
        "columns": COLUMNS,
        "labels": [ENDPOINTS, YEARS, PRODUCTS, BANDS],
        "rows": result,
        "inventory": inventory,
        "inventoryFields": ["product (-1 undosed, 0 other)", "cases", "icu", "deaths"],
        "longFlow": flow,
        "longLabels": [
            "claimAt12Weeks",
            "laterDoseThrough2023",
            "eligibleProductAndDates",
            "priorDeathConflicts",
            "lpzWithin13ClaimWeeks",
            "claimsWith13WeekWindow",
        ],
        "longColumns": [
            "brand",
            "from",
            "to",
            "records",
            "atStart",
            "lpzDeaths",
            "recordWeeks",
        ],
        "longRows": subsequent,
        "checks": checks,
        "checkColumns": [
            "knownSexFirstPositive",
            "claims",
            "claimBeforePositive",
            "claimAfterLPZ",
            "deathBeforePositive",
            "firstShotAfterLPZ",
        ],
        "source": json.loads((ROOT / "data/dayzero/weekly.json").read_text())[
            "sources"
        ][0],
        "note": "Known sex, first reported infection, AG or PCR, birth bands 1920–2014. Exclude death before test. 2021-W01 through 2023-W49. Match by positive week, sex, birth band and test type. Same-week dose and test order unknown. Any earlier excludes same-week events, shown separately. Endpoints measured in test week and three following weeks. Rates are documented events per 1,000 reported infections. No continuous follow-up can be verified.",
    }


def save(db):
    out = run(db)
    (OUT / "cases.json").write_text(
        json.dumps(out, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        + "\n"
    )
    print(out["inventory"], out["longFlow"], len(out["rows"]))


if __name__ == "__main__":
    with data(True) as db:
        save(db)
