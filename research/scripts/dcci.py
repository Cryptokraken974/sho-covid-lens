"""Audit score zero and compare all six Czech DCCI levels. Input stays private.
Output grids are aggregates. Age reached in 2021, first infection, ISO weeks.
"""

import hashlib
import itertools
import json
import os
import tempfile

import duckdb
import numpy as np
from dayzero_czech import DIGEST, PRIV, ROOT, WEEK, components, histogram
from older import (
    BRANDS,
    COLS,
    DOSES,
    PERIODS,
    PRODUCTS,
    SEX,
    TIME,
    N,
    Study,
    cohort,
    numbers,
)

OUT = ROOT / "data/dcci"
AGES = ["87–101", "87–91", "92–96", "97–101"]
SCORES = ["0", "1", "2", "3", "4", "5+"]
KEYS = ("birth", "sex", "block")
FACTOR = 365.25 / 7 * 1000
MAIN = "test is not null and (covid is null or covid>=ent)"
BASE = f"""ent<{N} and coalesce(death,{N})>=ent and coalesce(d1,{N})>=ent
and (d1 is not null or later is null) and (later is null or later>=d1)"""
FIELDS = COLS + ["overlapWeight", "weightedV", "weightedU"]
AXES = ["score", "age", "sex", "period", "mode", "product", "dose"]


def prepare(db, path):
    def wk(k):
        return f"((strptime({k} || '-1','%G-%V-%u')::DATE - DATE '2020-12-21') // 7)"

    datecodes = ["Prvni", "Druha", "Treti", "Ctvrta", "Pata", "Sesta", "Sedma"]
    shots = ",".join(
        wk("Datum_" + s + "_davka") + f" as d{i}, OckovaciLatkaKod_{s}_davka as p{i}"
        for i, s in enumerate(datecodes, 1)
    )
    db.execute(
        f"""create temp table t as select try_cast(left(RokNarozeni,4) as int) as birth, Pohlavi::int as sex, DCCI::int as score, TypTestu as test, bin_Hospitalizace is not null as hosp,
        {wk("DatumPozitivity")} as pos, {wk("DatumUmrtiLPZ")} as death,
        {wk("Umrti")} as covid, {wk("Vylecen")} as recovery, {wk("Long_COVID")} as lc, {wk("min_Hospitalizace")} as admit,
        {wk("DatumVysledku")} as result, Symptom as sx, {shots}
        from read_csv(?,header=true,all_varchar=true)
        where Infekce='1' and Pohlavi in ('1','2') and DatumPozitivity is not null
        and try_cast(left(RokNarozeni,4) as int) between 1920 and 1930""",
        [str(path)],
    )
    db.execute("""create temp view src as select *,
         greatest(pos+4,((make_date(isoyear(date '2020-12-21'+(pos*7)::int)::int+1,1,1) - date '2020-12-21' + 6)//7)) as ent,
         greatest(pos+4,0) as early,
         case p1 when 'CO01' then 1 when 'CO02' then 2 when 'CO03' then 3 else 0 end as brand,
         least(d2,d3,d4,d5,d6,d7) as later from t""")


def matrix(v, a, u, b):
    # The common harmonic weight ensures rateV/rateU = MH, even when
    # calendar coverage varies strongly between the two risk sets.
    return np.concatenate(
        [components(v, a, u, b), (v * u / np.maximum(v + u, 1))[None, :, :]]
    )


def metrics(sums):
    weight = sums[9]
    return (
        numbers(sums[:9])
        + [round(float(weight), 9)]
        + [round(float(FACTOR * x / weight), 6) if weight else None for x in sums[4:6]]
    )


def summary(study):
    return metrics(matrix(study.v, study.a, study.t0, study.d0).sum(axis=(1, 2)))


def grid(study, score):
    d = study.d
    rows = []

    def save(v, a, mode, brand, k):
        if v.sum() < 100:
            return
        m = matrix(v, a, study.t0, study.d0)
        for t in range(7):
            block = m.sum(axis=2) if not t else m[:, :, TIME == t].sum(axis=2)
            for i in range(4):
                age = (study.bands == i + 2) if i else (study.bands >= 3)
                for j in range(3):
                    mask = age & ((study.sexes == j) if j else True)
                    arr = block[:, mask].sum(axis=1)
                    if arr[1] + arr[7] >= 100:
                        rows.append([score, i, j, t, mode, brand, k, *metrics(arr)])

    # Keep dose weeks, including death in injection week. Last numbered dose
    # in a tied week takes precedence. Observed sixth doses share fifth brand.
    dates = [d[f"d{k}"] for k in range(1, 8)]
    assert not any(
        ((a > b) & (b < study.end) & study.take).any()
        for a, b in itertools.pairwise(dates)
    )
    assert not np.any((dates[6] < study.end) & study.take)
    assert np.isin(d["p6"][(dates[5] < study.end) & study.take], BRANDS[0]).all()
    assert np.isin(d["p5"][(dates[5] < study.end) & study.take], BRANDS[0]).all()
    for mode in range(2):
        for p in range(4):
            if mode and not p:
                continue  # pooled product always uses original cohort
            v, a = np.zeros_like(study.v), np.zeros_like(study.a)
            for k in range(1, 6):
                first = dates[k - 1]
                end = np.minimum(study.end, dates[k]) if k < 5 else study.end
                use = study.take & (first < end)
                if mode:
                    assert set(d[f"p{k}"][use]) <= set(
                        list(itertools.chain.from_iterable(BRANDS)) + ["CO04"]
                    )
                    use &= np.isin(d[f"p{k}"], BRANDS[p - 1])
                elif p:
                    use &= d["brand"] == p
                r, e = histogram(
                    study.g[use], first[use], end[use], study.dead[use], study.ng, N
                )
                save(r, e, mode, p, k)
                v += r
                a += e
            if not p:
                assert np.array_equal(v, study.v) and np.array_equal(a, study.a)
            save(v, a, mode, p, 0)
    return rows


def signals(db):
    result = []
    for score in range(6):
        group = cohort(db, f"score={score} and {MAIN}")
        study = Study(group)
        before = db.sql(f"""select count(*),countif(covid<ent),countif(test is null),countif(covid<ent and test is null)
         from src where score={score} and {BASE}""").fetchall()[0]
        rec = db.sql(f"""select countif(recovery is not null),countif(recovery<ent),countif(result<ent),countif(sx is not null),countif(sx='1'),countif(admit<ent),countif(lc<ent),countif(pos<2),countif(pos<2 and brand>0 and d1<=least(death,{N}-1)),countif(covid<{N} and death is null),count(covid)
         from src where score={score} and {MAIN} and {BASE}""").fetchall()[0]
        evidence = dict(
            zip(
                [
                    "recovery",
                    "recoveredBefore",
                    "resultBefore",
                    "symptomRecorded",
                    "symptomatic",
                    "admittedBefore",
                    "longBefore",
                    "positive2020",
                    "vaccinatedFrom2020",
                    "noDeathDate",
                    "anyReportedDeath",
                ],
                rec,
            )
        )
        assert before[0] - before[1] - before[2] + before[3] == study.n
        result.append(
            dict(
                score=SCORES[score],
                initial=before[0],
                conflict=before[1],
                unknown=before[2],
                both=before[3],
                **study.profile(),
                **evidence,
                values=summary(study),
            )
        )
    return result


def capture(db):
    # This is deliberately evaluated BEFORE survivor selection, among first
    # infection episodes with a second recorded death field through 2023.
    result = []
    for score, clause in [(s, "score=" + str(i)) for i, s in enumerate(SCORES)] + [
        ("1+", "score>0")
    ]:
        for start in [-200, 2]:
            rows = db.sql(f"""select test is not null,coalesce(d1<=covid,false),count(*),
                    countif(death is null),countif(death=covid),countif(abs(death-covid)<=2),countif(death is null and covid<ent and {BASE})
                from src where {clause} and covid between {start} and {N - 1}
                group by all order by all""").fetchall()
            for known, dosed, n, missing, eq, near, removed in rows:
                result.append(
                    {
                        "score": score,
                        "period": "2020–23" if start < 0 else "2021–23",
                        "known": known,
                        "dosed": dosed,
                        "n": n,
                        "missing": int(missing or 0),
                        "excludedBeforeEntry": int(removed or 0),
                        "same": int(eq or 0),
                        "withinTwo": int(near or 0),
                    }
                )
    return result


def scenarios(db):
    checks = []
    for name, cond, keys in [
        ("LPZ alone", "true", KEYS),
        ("No pre-entry death conflict", "covid is null or covid>=ent", KEYS),
        ("Both checks", MAIN, KEYS),
        ("Recovered before entry", MAIN + " and recovery<ent", KEYS),
        ("Prior hospital admission", MAIN + " and admit<ent", KEYS),
        ("No admission flag", MAIN + " and not hosp", KEYS),
        ("Symptoms recorded as present", MAIN + " and sx='1'", KEYS),
        ("Symptoms recorded as absent", MAIN + " and sx='0'", KEYS),
        ("Symptoms or admission", MAIN + " and (sx='1' or admit<ent)", KEYS),
        ("Neither symptom nor admission", MAIN + " and sx='0' and not hosp", KEYS),
        ("First positive in 2020", MAIN + " and pos<2", KEYS),
        ("PCR only", MAIN + " and test='PCR'", KEYS),
        ("Match test and hospital flag", MAIN, KEYS + ("test", "hosp")),
        ("Match exact infection week", MAIN, ("birth", "sex", "pos")),
        ("Calendar week alone", MAIN, ("ones",)),
    ]:
        for score in ("0", "1", "2", "3+", "1+", "All"):
            match = score.endswith("+") or score == "All"
            sel = (
                "true"
                if score == "All"
                else f"score>={score[0]}"
                if match
                else f"score={score}"
            )
            d = cohort(db, f"({cond}) and {sel}")
            d["ones"] = np.zeros(len(d["birth"]), int)
            study = Study(d, keys + (("score",) if match else ()))
            checks.append(
                {"name": name, "score": score, "n": study.n, "values": summary(study)}
            )
    return checks


def bias(study, observed):
    m = summary(study)
    rr = m[10]
    v, a, u, b = study.v, study.a, study.t0, study.d0

    def remove(f):
        residual = np.maximum(u * (1 - f), b)  # retain at least one week per death
        new = metrics(matrix(v, a, residual, b).sum(axis=(1, 2)))
        return new[10], round(float((u - residual)[v > 0].sum()), 2)

    lo, hi = 0.0, 1.0
    for _ in range(55):
        mid = (lo + hi) / 2
        if remove(mid)[0] > 1:
            lo = mid
        else:
            hi = mid

    def correct(fu, fv=0):
        return round(rr * (1 - fu) / (1 - fv), 5)

    missing = [
        {"uMissing": f, "rr": correct(f)} for f in (0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5)
    ]
    # For illustration only. The Umrti subset includes different people and
    # events. This transport assumption cannot be tested with public data.
    pairs = [
        x
        for x in observed
        if x["period"] == "2020–23" and x["score"] == "0" and x["known"]
    ]
    rates = {x["dosed"]: x["missing"] / x["n"] for x in pairs}
    hidden = []
    for multiplier in [1.5, 2, 3, 4, 5, 8]:
        for fraction in [0, 0.10, 0.25]:
            needed = (rr * (1 + (multiplier - 1) * fraction) - 1) / (multiplier - 1)
            hidden.append(
                {
                    "risk": multiplier,
                    "u": fraction,
                    "v": round(needed, 5) if needed <= 1 else None,
                }
            )
    return {
        "missing": missing,
        "missingThreshold": 1 - 1 / rr,
        "transported": correct(rates[False], rates[True]),
        "weightedEvents": m[4] - m[5],
        "timeThreshold": hi,
        "timeRemoved": remove(hi)[1],
        "timeRatio": remove(hi)[0],
        "hidden": hidden,
    }


def comparison(db):
    # Compare scores using one common set of weeks with every score represented
    # in both arms. Weight all six rates by the original score-zero overlap.
    d = cohort(db, MAIN)
    study = Study(d)
    states = []
    for score in range(6):
        group = d["score"] == score
        sel = group & study.take
        v, a = histogram(
            study.g[sel], study.first[sel], study.end[sel], study.dead[sel], study.ng, N
        )
        u, b = histogram(
            study.g[group],
            study.start[group],
            np.minimum(study.first, study.end)[group],
            study.dead[group],
            study.ng,
            N,
        )
        states.append((v, a, u, b))
    common = np.logical_and.reduce([(v > 0) & (u > 0) for v, a, u, b in states])
    v, a, u, b = states[0]
    w = v * u / np.maximum(v + u, 1)
    fraction = w[common].sum() / w.sum()
    w = w[common] / w[common].sum()
    points = []
    for score, (v, a, u, b) in enumerate(states):
        vRate = float((w * a[common] / v[common]).sum() * FACTOR)
        uRate = float((w * b[common] / u[common]).sum() * FACTOR)
        points.append(
            {
                "score": SCORES[score],
                "vRate": vRate,
                "uRate": uRate,
                "ratio": vRate / uRate,
                "vDeaths": int(a[common].sum()),
                "uDeaths": int(b[common].sum()),
            }
        )
    return points, float(fraction), int(common.sum())


def dump(dest, obj):
    (OUT / dest).write_text(
        json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        + "\n"
    )


def contrast(db):
    # Quality markers. The second surveillance death field is not a
    # cause-specific endpoint. Later data are used only for diagnostics.
    return db.sql(f"""select score,count(*) as first_count,
        countif(death is null and covid<{N}) as missing,countif(covid<{N}) as reported,
        countif(lc is not null and {MAIN} and {BASE}) as long_any,
        countif(d4=d5 and d5<least(death+1,{N}) and brand>0 and {MAIN} and {BASE}) as tied
        from src group by score order by score""").fetchall()


def support(study):
    out = []
    m = matrix(study.v, study.a, study.t0, study.d0)
    for lower in [1, 5, 10, 20, 30]:
        use = (study.v >= lower) & (study.t0 >= lower)
        out.append(
            {
                "min": lower,
                "strata": int(use.sum()),
                "values": metrics(m[:, use].sum(axis=1)),
            }
        )
    return out


def run():
    os.umask(0o077)
    OUT.mkdir(exist_ok=True, parents=True)
    file = PRIV / WEEK
    assert hashlib.sha256(file.read_bytes()).hexdigest() == DIGEST[WEEK]
    with tempfile.TemporaryDirectory() as work, duckdb.connect() as db:
        db.execute("set threads=6")
        db.execute("set temp_directory=?", [work])
        prepare(db, file)
        info = signals(db)
        observed = capture(db)
        sensitivity = scenarios(db)
        common, coverage, shared = comparison(db)
        sizes = []
        bounds = []
        for i in range(6):
            study = Study(cohort(db, MAIN + f" and score={i}"))
            bounds.append(support(study))
            if not i:
                impact = bias(study, observed)
                assert abs(summary(study)[10] - 1.93090345) < 1e-8
            rows = grid(study, i)
            assert all(x[0] == i for x in rows)
            sizes.append(len(rows))
            dump(f"score{i}.json", {"rows": rows})
            print(i, study.n, len(rows), summary(study)[10:])
        dump(
            "analysis.json",
            {
                "columns": AXES + FIELDS,
                "labels": [
                    SCORES,
                    AGES,
                    SEX,
                    PERIODS,
                    ["First", "Current"],
                    PRODUCTS,
                    DOSES,
                ],
                "sizes": sizes,
                "markers": contrast(db),
                "markerColumns": [
                    "score",
                    "firstCount",
                    "missingLPZ",
                    "reported",
                    "longAny",
                    "tied45",
                ],
                "support": bounds,
                "signals": info,
                "capture": observed,
                "checks": sensitivity,
                "bias": impact,
                "comparison": common,
                "coverage": coverage,
                "shared": shared,
                "source": json.loads((ROOT / "data/dayzero/weekly.json").read_text())[
                    "sources"
                ][0],
            },
        )


if __name__ == "__main__":
    run()
