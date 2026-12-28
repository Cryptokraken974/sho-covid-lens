"""Day-level audit from the Czech dated release. No individual outputs."""

import json
import math

import numpy as np
from ade_inputs import AGE, OUT, PRODUCTS, ROOT, SEX, data, product
from dayzero_czech import histogram

N = 735
WINDOWS = [(0, 0), (1, 6), (0, 6), (7, 13), (0, 13), (14, 27), (28, 55)]
DOSES = ["All doses", "1", "2", "3", "4", "5+"]
COLS = [
    "brand",
    "dose",
    "age",
    "sex",
    "from",
    "to",
    "deaths",
    "days",
    "uDeaths",
    "uDays",
    "noMatchDeaths",
    "noMatchDays",
    "crudeRate",
    "matchedRate",
    "unvaccinatedRate",
    "ratio",
    "low",
    "high",
]


def metrics(x):
    a, v, b, _u, e, f, r, s, var, w = x
    ratio = r / s if s > 0 else None
    ci = (
        math.exp(1.95996398454 * math.sqrt(var / (r * s)))
        if min(a, b) >= 10 and r * s > 0
        else None
    )
    return [int(z) for z in x[:6]] + [
        None if z is None else round(float(z), 7)
        for z in [
            1e6 * (a + e) / (v + f) if v + f else None,
            1e6 * r / w if w else None,
            1e6 * s / w if w else None,
            ratio,
            ratio / ci if ci else None,
            ratio * ci if ci else None,
        ]
    ]


def run(db, *, windows=WINDOWS, extra_bands=(), daily=True):
    condition = """birth<=2016 and sex in ('F','M') and coalesce(died,735)>=0
        and (d1 is not null or least(d2,d3,d4,d5,d6,d7) is null)"""
    db.execute(f"""create temp table base as select ((2016-birth)*2+(sex='M')::int)::int as g,
        coalesce(died,{N}) as dead, {",".join(f"least(d{i},{N}) as d{i},{product('p' + str(i))}::int as p{i}" for i in range(1, 8))}
        from src where {condition}""")
    ng = db.sql("select max(g)+1 from base").fetchall()[0][0]
    g, dead, first = db.execute("select g,dead,d1 from base").fetchnumpy().values()
    count = len(g)
    assert count == 10225461
    u, b = histogram(g, np.zeros_like(g), np.minimum(first, dead + 1), dead, ng, N)
    del g, dead, first
    grid = np.arange(ng)
    age = grid // 2 + 5
    selectors = [
        (i, j, m & ((grid % 2 == j - 1) if j else True))
        for i, m in enumerate(
            [
                age >= 5,
                age <= 39,
                (age >= 40) & (age <= 59),
                (age >= 60) & (age <= 86),
                (age >= 87) & (age <= 101),
                *[(age >= a) & (age <= b) for a, b in extra_bands],
            ]
        )
        for j in range(3)
    ]

    def summaries(pair):
        v, a = pair
        assert np.all(v >= a) and np.all(a >= 0)
        overlap = (v > 0) & (u > 0)
        w = v / np.maximum(v + u, 1)
        fields = np.array(
            [
                a * overlap,
                v * overlap,
                b * overlap,
                u * overlap,
                a * ~overlap,
                v * ~overlap,
                (1 - w) * a,
                w * b,
                w * (1 - w) * (a + b),
                w * u,
            ]
        )
        return fields.sum(axis=2)

    # Retain exact calendar day and birth year. Shift start counts one day,
    # deduct those who already died, changed dose or reached the end of data.
    def by_day(dose):
        for i in [5, 6, 7] if dose == 5 else [dose]:
            later = ",".join(f"d{j}" for j in range(i + 1, 8))
            stop = f"least(dead+1,{N}" + ("," + later if later else "") + ")"
            cols = db.execute(f"""select g,d{i} as start_day,{stop} as end_day,dead,p{i} as brand
                from base where d{i}<{stop} and p{i}>0""").fetchnumpy()
            yield cols

    def pairs(dose):
        current = np.zeros((4, ng, N), dtype=np.int32)
        removals = [[] for _ in range(56)]
        fatalities = [[] for _ in range(56)]
        for cols in by_day(dose):
            start, end, brand = cols["start_day"], cols["end_day"], cols["brand"]
            ix = (brand * ng + cols["g"]) * N + start
            current += (
                np.bincount(ix, minlength=current.size)
                .reshape(current.shape)
                .astype(np.int32)
            )
            ix = (brand * ng + cols["g"]) * N + end - 1
            keep = end - start <= 56
            ix = ix[keep]
            lag = (end - start)[keep]
            died = (cols["dead"] + 1 == end)[keep]
            for t in range(56):
                stop = lag == t + 1
                removals[t].append(ix[stop])
                fatalities[t].append(ix[stop & died])
            del cols
        for t in range(56):
            events = np.zeros_like(current)
            np.add.at(events.ravel(), np.concatenate(fatalities[t]), 1)
            yield np.stack((current, events))
            np.subtract.at(current.ravel(), np.concatenate(removals[t]), 1)
            current = np.roll(current, 1, axis=2)
            current[:, :, 0] = 0

    rows = []

    def emit(pair, dose, l, h):
        for p in range(4):
            one = pair[:, p] if p else pair.sum(axis=1)
            if not one[0].any():
                continue
            fields = summaries(one)
            for i, j, mask in selectors:
                if h == l and l > 0 and (j != 0 or i not in (0, 4)):
                    continue
                x = fields[:, mask].sum(axis=1)
                if x[1] + x[5] >= 100:
                    rows.append([p, dose, i, j, l, h, *metrics(x)])

    def build(dose, stream):
        sums = {k: np.zeros((2, 4, ng, N), np.int32) for k in windows}
        for day, pair in enumerate(stream):
            if daily and 0 < day < 28:
                emit(pair, dose, day, day)
            for (l, h), arr in sums.items():
                if l <= day <= h:
                    arr += pair
        for (l, h), pair in sums.items():
            emit(pair, dose, l, h)

    # Pool by summing risk sets before matching, never by summing controls.
    def streams():
        by_dose = {
            d: {k: np.zeros((2, 4, ng, N), np.int32) for k in windows}
            for d in range(1, 6)
        }
        for day, parts in enumerate(zip(*(pairs(d) for d in range(1, 6)), strict=True)):
            for d, part in enumerate(parts, 1):
                if daily and 0 < day < 28:
                    emit(part, d, day, day)
                for (l, h), arr in by_dose[d].items():
                    if l <= day <= h:
                        arr += part
            yield sum(parts)
        for d, lookup in by_dose.items():
            for (l, h), part in lookup.items():
                emit(part, d, l, h)

    build(0, streams())
    # Same dose-one recipients and time origin, now continue past every later dose.
    # This comparison is descriptive and overlaps the current-dose tables.
    follow = []
    for p in range(4):
        brand = f"p1={p}" if p else "p1>0"
        temp = db.execute(f"""select g,d1,least(dead+1,{N}) as lastday,dead
        from base where {brand} and d1<least(dead+1,{N})""").fetchnumpy()
        start, end = temp["d1"], temp["lastday"]
        for lo, hi in [(0, 13), (14, 27), (28, 55)]:
            v, a = histogram(
                temp["g"],
                np.minimum(start + lo, end),
                np.minimum(start + hi + 1, end),
                temp["dead"],
                ng,
                N,
            )
            sums = summaries((v, a))
            for i, j, mask in selectors:
                x = sums[:, mask].sum(axis=1)
                if x[1] + x[5] >= 100:
                    follow.append([p, 1, i, j, lo, hi, *metrics(x)])
    # Independent counts from SQL using direct date differences.
    audit = []
    for i in range(1, 8):
        stop = "least(dead+1,735" + "".join(f",d{j}" for j in range(i + 1, 8)) + ")"
        a = db.sql(f"""select count(*), count(*) filter(dead=d{i}),count(*) filter(dead-d{i} between 0 and 13 and dead<{stop}),
                  sum(least({stop}-d{i},14)) from base where d{i}<{stop} and p{i}>0""").fetchall()[
            0
        ]
        audit.append([i, *a])
    for win, idx in [([0, 0], 2), ([0, 13], 3)]:
        row = next(r for r in rows if r[:6] == [0, 0, 0, 0, *win])
        assert row[6] + row[10] == sum(r[idx] for r in audit)
        assert row[7] + row[11] == sum(r[1 if idx == 2 else 4] for r in audit)
    return {
        "columns": COLS,
        "labels": [PRODUCTS, DOSES, [*AGE, *(f"{a}–{b}" for a, b in extra_bands)], SEX],
        "cohort": count,
        "rows": sorted(rows),
        "follow": follow,
        "checks": audit,
        "checkColumns": [
            "dose",
            "administrations",
            "day0Deaths",
            "first14Deaths",
            "first14Days",
        ],
        "source": json.loads((ROOT / "data/dayzero/daily.json").read_text())["sources"][
            0
        ],
        "note": "Rates per million person-days. Elapsed days from latest injection, stop before next dose. All-cause deaths. Unvaccinated control time stops before the first dose. Overlap weights by exact birth year, sex and day. Ages reached in 2021. Omit cells with fewer than 100 exposed person-days. No intervals below 10 deaths on either side.",
    }


def save(db):
    out = run(db)
    (OUT / "timing.json").write_text(
        json.dumps(out, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        + "\n"
    )
    print(out["checks"], len(out["rows"]))


if __name__ == "__main__":
    with data(False) as db:
        save(db)
