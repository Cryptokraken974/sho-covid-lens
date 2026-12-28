"""Recompute the first four weeks, including death dates on vaccination dates."""

import json

from ade_days import run
from ade_inputs import ROOT, data

OUT = ROOT / "data/causes"
WEEKS = [(0, 0), (0, 6), (7, 13), (14, 20), (21, 27), (0, 13), (0, 27)]
AGES = [(5, 11), (12, 17), (18, 24), (25, 29), (30, 39), (12, 29), (102, 111), (18, 39)]


def produce(db):
    result = run(db, windows=WEEKS, extra_bands=AGES, daily=False)
    direct = []
    for i in range(1, 8):
        stop = "least(dead+1,735" + "".join(f",d{j}" for j in range(i + 1, 8)) + ")"
        values = db.sql(f"""select p{i}, count(*), count(*) filter(dead=d{i}),count(*) filter(dead<{stop} and dead-d{i} between 0 and 27),sum(least({stop}-d{i},28))
              from base where d{i}<{stop} and p{i}>0 group by 1 order by 1""").fetchall()
        direct.extend([[p, i, *counts] for p, *counts in values])
    rows = [r for r in result["rows"] if r[4:6] != [0, 13]]
    for r in rows:
        p, d, a, s, l, h = r[:6]
        if a or s or (l, h) != (0, 27):
            continue
        selected = [
            x for x in direct if (not p or x[0] == p) and (not d or min(x[1], 5) == d)
        ]
        assert sum(x[4] for x in selected) == r[6] + r[10]
        assert sum(x[5] for x in selected) == r[7] + r[11]
    # Hold the observation window and deaths fixed to isolate a change of time origin.
    # This is not a comparison of vaccinated and unvaccinated people.
    result["clockColumns"] = [
        "sex",
        "age",
        "deaths",
        "nearFirst",
        "nearLatest",
        "moved",
    ]
    result["clock"] = db.sql("""
    with q as (
      select if(g%2=1,'Male','Female') as sex,
       case when g//2+5<40 then '18–39' when g//2+5<60 then '40–59' else '60+' end as age,
       dead-d1 as dt, dead-greatest(d1,if(d2<=dead,d2,null),if(d3<=dead,d3,null),
        if(d4<=dead,d4,null),if(d5<=dead,d5,null),if(d6<=dead,d6,null),if(d7<=dead,d7,null)) as elapsed
      from base where g//2+5>=18 and p1 in (1,2) and dead<735 and dead-d1 between 0 and 174
      and d1 between 0 and (date '2021-12-08'-date '2020-12-27')
    ) select sex,age,count(*),countif(dt<=27),countif(elapsed<=27),countif(dt>27 and elapsed<=27)
      from q group by all order by 1,2""").fetchall()
    for _, _, _, first, latest, moved in result["clock"]:
        assert latest - first == moved
    print(result["clock"])
    result.pop("follow")
    result.update(
        rows=rows,
        checks=direct,
        checkColumns=[
            "product",
            "dose",
            "administrations",
            "day0Deaths",
            "deathsUnder28",
            "daysUnder28",
        ],
    )
    print("checked", len(rows), "published cells", len(direct), "dose and brand checks")
    OUT.mkdir(exist_ok=True, parents=True)
    (OUT / "dates.json").write_text(
        json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        + "\n"
    )


if __name__ == "__main__":
    with data(False) as db:
        produce(db)
