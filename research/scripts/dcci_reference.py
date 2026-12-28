"""Benchmark matched Czech death counts against national annual mortality rates.

Requires Python 3 and DuckDB. Uses the private weekly release in memory.
Only aggregate results can be published. Never export episode-level records.
"""

import csv
import datetime as dt
import hashlib
import io
import json
import math
import os
from pathlib import Path
from zipfile import ZipFile

import duckdb

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/dcci/reference.json"
RAW = ROOT / "data/raw/dcci/reference"
PRIVATE = Path.home() / ".covid-lens-inputs/cz-20241011.csv.gz"
DIGEST = "a4e94aa6e589e576e6d9e0b928a89bf0e6b2d32cd0f146332f9da782afd39ac0"
BASE = dt.date(2020, 12, 21)
N = (dt.date(2023, 12, 31) - BASE).days // 7 + 1
SEX = {1: "Male", 2: "Female"}
YEARS = (2021, 2022, 2023)
AGES = {
    "87–101": (1920, 1925, 1930),
    "87–91": (1930,),
    "92–96": (1925,),
    "97–101": (1920,),
    "77–86": (1935, 1940),
}
FILES = [
    (
        "cz-life.zip",
        "ČSÚ · Czech national life tables, single ages by sex and calendar year",
        "https://csu.gov.cz/docs/107508/2d188b33-cfd2-2943-8dbe-e3e150da3219/od_dem04_ut_cr_053025.zip?version=1.0",
        "27af11f76625a8c3eb871103215afaf54038c732b813f50ddd39bb0baf6b441d",
    ),
    (
        "cz-life.pdf",
        "ČSÚ · Life table definitions and indicator codes",
        "https://csu.gov.cz/docs/107508/05b78c1d-27e9-cd09-fd3b-7659e5d94e2f/130140-23dds.pdf?version=1.0",
        "468345f6a9555add23a3a5225fc0f7b36e2056818c16834f0c0085a321b09254",
    ),
    (
        "cz-life-methods.pdf",
        "ČSÚ · Modelled mortality at advanced ages, methodology pp. 2–3",
        "https://csu.gov.cz/docs/107516/f4682169-3fd1-7224-3877-172019fe78e5/metodika_ut_akt2023.pdf?version=1.0",
        "07cf83dcd831fafabf122e08109b22dc2b944bdc20cb24dc735f8f93f5335a68",
    ),
]


def sources():
    out = []
    for name, title, url, digest in FILES:
        raw = (RAW / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"Different source edition: {name}")
        out.append(
            {
                "id": "reference-" + name.replace(".", "-"),
                "title": title,
                "url": url,
                "file": name,
                "sha256": digest,
                "bytes": len(raw),
            }
        )
    return out


def national_rates():
    # 8817 = smoothed central mortality rate (mx), NOT annual probability qx.
    # 9379 = age-specific population on 1 July (Px).
    mx, px, dx = {}, {}, {}
    with ZipFile(RAW / "cz-life.zip") as z, z.open(z.namelist()[0]) as table:
        for row in csv.DictReader(io.TextIOWrapper(table, encoding="utf-8-sig")):
            year = int(row["casref_od"][:4])
            if year not in YEARS or row["stapro_kod"] not in ("8817", "9379", "5393"):
                continue
            age = int(row["vek_txt"])
            if not 76 <= age <= 103:
                continue
            sex = int(row["pohlavi_kod"])
            if (
                row["pohlavi_txt"] != {1: "muž", 2: "žena"}[sex]
                or row["vuzemi_txt"] != "Česká republika"
                or row["casref_do"] != f"{year}-12-31"
            ):
                raise ValueError("Invalid reference population")
            dst = {"8817": mx, "9379": px, "5393": dx}[row["stapro_kod"]]
            key = (year, sex, age)
            if key in dst:
                raise ValueError(key)
            dst[key] = float(row["hodnota"])
    if not (mx.keys() == px.keys() == dx.keys()) or len(mx) != 28 * 2 * 3:
        raise ValueError("Incomplete reference table")
    return mx, px, dx


def matched():
    """Rebuild the shared weekly risk sets from public field definitions."""
    if PRIVATE.stat().st_mode & 0o077:
        raise ValueError("Private file permissions")
    with PRIVATE.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != DIGEST:
            raise ValueError("Private input digest mismatch")
    with duckdb.connect(config={"threads": 4, "temp_directory": ""}) as db:

        def wk(field):
            return f"((strptime({field} || '-1','%G-%V-%u')::DATE - DATE '2020-12-21') // 7)"

        later = ",".join(
            wk(f"Datum_{j}_davka")
            for j in ("Druha", "Treti", "Ctvrta", "Pata", "Sesta", "Sedma")
        )
        db.execute(
            f"""CREATE TEMPORARY TABLE episodes AS
          SELECT left(RokNarozeni,4)::int AS birth, Pohlavi::int AS sex,
            DCCI::int AS score,
            {wk("DatumPozitivity")} AS pos,
            {wk("DatumUmrtiLPZ")} AS death,
            {wk("Umrti")} AS other_death,
            {wk("Datum_Prvni_davka")} AS d1,
            least({later}) AS later,
            OckovaciLatkaKod_Prvni_davka IN ('CO01','CO02','CO03') AS eligible
          FROM read_csv(?,header=true,all_varchar=true)
          WHERE try_cast(left(RokNarozeni,4) AS int) BETWEEN 1920 AND 1940
          AND Infekce='1' AND Pohlavi IN ('1','2') AND DatumPozitivity IS NOT NULL
          AND TypTestu IS NOT NULL AND DCCI IS NOT NULL""",
            [str(PRIVATE)],
        )
        # Entire exposure week included. Compare within both checks, by exact
        # DCCI, birth band, sex, infection block and calendar week.
        return db.sql(f"""WITH entrants AS (
          SELECT *, greatest(pos+4,
          (make_date(isoyear(date '2020-12-21'+(pos*7)::int)::int+1,1,1) - date '2020-12-21' + 6)//7) AS entry_week
          FROM episodes WHERE (d1 is not null or later is null) AND (later is null or later>=d1)
        ),included AS (
          SELECT * FROM entrants WHERE entry_week<{N}
          AND coalesce(death,{N})>=entry_week
          AND coalesce(other_death,{N})>=entry_week
          AND coalesce(d1,{N})>=entry_week
        ), risk AS (
          SELECT birth,sex,score,floor(pos/13) AS block,w,
          count(*) FILTER(WHERE w>=d1 AND eligible) AS v,
          count(*) FILTER(WHERE w>=d1 AND eligible AND death=w) AS a,
          count(*) FILTER(WHERE d1 IS NULL OR w<d1) AS u,
          count(*) FILTER(WHERE (d1 IS NULL OR w<d1) AND death=w) AS b
          FROM included,unnest(range(entry_week,least(death+1,{N}))) AS weeks(w)
          GROUP BY ALL HAVING v>0 AND u>0
        )
        SELECT birth,sex,score,w,sum(a),sum(v),sum(b),sum(u),
          sum(a*u/(u+v)),sum(b*v/(u+v)),sum(v*u/(v+u))
        FROM risk GROUP BY ALL ORDER BY birth,sex,score,w""").fetchall()


def reference_terms(w, birth, sex, mx, px, dx):
    monday = BASE + dt.timedelta(weeks=w)
    y = monday.year
    fraction = ((monday - dt.date(y, 1, 1)).days + 3.5) / (
        dt.date(y + 1, 1, 1) - dt.date(y, 1, 1)
    ).days
    assert 0 < fraction < 1 and y in YEARS
    # Across five possible birth years, six attained ages are possible before
    # everyone has had their birthday. Give outer ages fractional weight.
    ages = range(y - birth - 5, y - birth + 1)
    wts = [
        px[y, sex, a] * f
        for a, f in zip(ages, (1 - fraction, 1, 1, 1, 1, fraction), strict=True)
    ]
    rates = [mx[y, sex, a] for a in ages]
    if min(wts) < 0 or sum(wts) == 0:
        raise ValueError("No reference population at requested ages")
    weighted = sum(x * r for x, r in zip(wts, rates, strict=True)) / sum(wts)
    raw = sum(
        x * dx[y, sex, a] / px[y, sex, a] for a, x in zip(ages, wts, strict=True)
    ) / sum(wts)
    return y, tuple(v * 7 / 365.25 for v in (weighted, min(rates), max(rates), raw))


def compute_rows(rows):
    mx, px, dx = national_rates()
    prepared = []
    for birth, sex, score, w, a, v, b, u, r, s, h in rows:
        year, rates = reference_terms(w, birth, sex, mx, px, dx)
        prepared.append((birth, SEX[sex], score, str(year), a, v, b, u, r, s, h, rates))

    def get(group, gender, period, score_group):
        vd = vt = ud = ut = 0
        r = s = overlap = 0.0
        ev = [0.0, 0.0, 0.0, 0.0]
        eu = [0.0, 0.0, 0.0, 0.0]
        eh = [0.0, 0.0, 0.0, 0.0]
        for birth, sex, score, year, a, v, b, u, t, z, h, rates in prepared:
            if (
                birth not in AGES[group]
                or gender not in ("Both", sex)
                or period not in ("All", year)
            ):
                continue
            if (
                score < int(score_group[:-1])
                if score_group.endswith("+")
                else score != int(score_group)
            ):
                continue
            vd += a
            vt += v
            ud += b
            ut += u
            r += t
            s += z
            overlap += h
            for i, rate in enumerate(rates):
                ev[i] += v * rate
                eu[i] += u * rate
                eh[i] += h * rate
        if vt < 100 or ut < 100:
            return None
        row = {
            "age": group,
            "sex": gender,
            "period": period,
            "score": score_group,
            "vDeaths": vd,
            "vTime": vt,
            "uDeaths": ud,
            "uTime": ut,
            "vExpected": ev[0],
            "uExpected": eu[0],
            "vSMR": vd / ev[0],
            "uSMR": ud / eu[0],
            "vLow": vd / ev[2],
            "vHigh": vd / ev[1],
            "uLow": ud / eu[2],
            "uHigh": ud / eu[1],
            "vRawSMR": vd / ev[3],
            "uRawSMR": ud / eu[3],
            "weightedVRawSMR": r / eh[3],
            "weightedURawSMR": s / eh[3],
            "vRate": vd * 365250 / (7 * vt),
            "uRate": ud * 365250 / (7 * ut),
            "vReferenceRate": ev[0] * 365250 / (7 * vt),
            "uReferenceRate": eu[0] * 365250 / (7 * ut),
            "R": r,
            "S": s,
            "overlapWeight": overlap,
            "weightedReferenceRate": eh[0] * 365250 / (7 * overlap),
            "weightedVRate": r * 365250 / (7 * overlap),
            "weightedURate": s * 365250 / (7 * overlap),
            "weightedExpected": eh[0],
            "weightedVSMR": r / eh[0],
            "weightedUSMR": s / eh[0],
            "weightedVLow": r / eh[2],
            "weightedVHigh": r / eh[1],
            "weightedULow": s / eh[2],
            "weightedUHigh": s / eh[1],
            "ratio": r / s if s > 0 else None,
        }
        return {
            k: round(value, 9) if isinstance(value, float) else value
            for k, value in row.items()
        }

    response = []
    for age in AGES:
        for gender in ("Both", "Female", "Male"):
            for period in ("All", "2021", "2022", "2023"):
                row = get(age, gender, period, "0")
                if row is not None:
                    response.append(row)
    by_score = [
        get("87–101", "Both", "All", score)
        for score in ("0", "1", "2", "3+", "2+", "1+", "3", "4", "5+")
    ]
    return response, by_score


def verify(rows, by_score):
    if any(row is None for row in by_score):
        raise ValueError("Missing groups in the reference calculation")
    if by_score[0] != rows[0]:
        raise ValueError("Inconsistent zero-score result")
    main = rows[0]
    totals = tuple(main[k] for k in ("vDeaths", "vTime", "uDeaths", "uTime"))
    if totals != (152, 64189, 99, 59159) or not math.isclose(
        main["ratio"], 1.93090345, abs_tol=1e-8
    ):
        raise ValueError("The matched cohort differs from the original audit")
    for row in rows + by_score:
        if row["ratio"] is not None and not math.isclose(
            row["weightedVSMR"] / row["weightedUSMR"], row["ratio"], rel_tol=1e-6
        ):
            raise ValueError("Benchmark decomposition mismatch")
        for arm in "vu":
            if not row[arm + "Low"] <= row[arm + "SMR"] <= row[arm + "High"]:
                raise ValueError("Benchmark outside within-band margin")
    for col in (
        "vTime",
        "uTime",
        "vDeaths",
        "uDeaths",
        "vExpected",
        "uExpected",
        "R",
        "S",
        "overlapWeight",
        "weightedExpected",
    ):
        for parent, children in [(4, (2, 3)), (5, (1, 2, 3)), (3, (6, 7, 8))]:
            if not math.isclose(
                by_score[parent][col],
                sum(by_score[i][col] for i in children),
                abs_tol=1e-7,
            ):
                raise ValueError(f"{col} mismatch in pooled scores")
        for key in ("sex", "age", "period"):
            subset = [
                r
                for r in rows
                if r[key] != main[key]
                and r["age"] != "77–86"
                and all(r[k] == main[k] for k in ("sex", "age", "period") if key != k)
            ]
            if not math.isclose(sum(r[col] for r in subset), main[col], abs_tol=1e-7):
                raise ValueError(f"{col} mismatch across {key}")


def build():
    inputs = sources()
    rows, by_score = compute_rows(matched())
    verify(rows, by_score)
    main = rows[0]
    y1, y2, y3 = rows[1:4]
    return {
        "sources": inputs,
        "rows": rows,
        "scoreRows": by_score,
        "methods": [
            "Compare first-infection records with known test type, no recorded death before entry and both exposure states present. Match calendar week, five-year birth band, sex, 13-week first-positive block and recorded DCCI score (five or more grouped). Age labels refer to age reached in 2021.",
            "Count all-cause deaths from LPZ and follow the first Pfizer, Moderna or AstraZeneca dose through later doses. Unvaccinated time ends at the first injection week. Each week counts as seven days, including the death week. Assign calendar year by Monday. Annual reference rates cannot model seasonal peaks.",
            "Apply Czech national mortality rates by attained age, sex and year from 2021 to 2023. ČSÚ indicator 8817 is the central rate mx, smoothed and modelled at older ages. As a sensitivity, replace it with recorded deaths divided by the midyear population, indicators 5393 and 9379.",
            "Six attained ages can occur in a five-year birth band. Weight ages by the national midyear population. At midweek, weight the oldest age by the fraction of the year elapsed and the youngest by the fraction remaining. Actual birthdays and the cohort’s age mix within bands are unknown.",
            "Expected deaths sum each group’s weeks × 7/365.25 × national rate. The standardized mortality ratio (SMR) divides recorded by expected deaths. Low and high vary the benchmark from the highest to the lowest rate among possible ages in each stratum. These sensitivity scenarios describe age uncertainty only.",
            "For a direct decomposition of the matched ratio, weight the weekly national rate by vaccinated weeks × unvaccinated weeks ÷ total weeks in each matched stratum. Divide both Mantel–Haenszel components by this shared expected value. Their ratio reproduces the matched estimate. Rates are per 1,000 person-years.",
            "All national rates combine vaccinated and unvaccinated people across health profiles. Survival to entry, prior infection, delayed vaccination, frailty, care setting, coding, migration and incomplete follow-up can affect these comparisons. The differences cannot identify missing deaths or establish a cause.",
        ],
        "findings": [
            {
                "title": "Both groups recorded fewer deaths than the national benchmark",
                "detail": f"At ages 87–101 with score zero, vaccinated time had {main['vDeaths']} deaths against {main['vExpected']:.1f} expected and still-unvaccinated time had {main['uDeaths']} against {main['uExpected']:.1f}. The corresponding ratios were {main['vSMR']:.2f} and {main['uSMR']:.2f}. Using unsmoothed national rates gave {main['vRawSMR']:.2f} and {main['uRawSMR']:.2f}.",
            },
            {
                "title": "The larger shortfall is in unvaccinated time",
                "detail": f"With the same weights as the matched comparison, the two ratios to the national benchmark were {main['weightedVSMR']:.3f} and {main['weightedUSMR']:.3f}. Dividing them gives {main['ratio']:.2f}. A selected group with fewer recorded illnesses may have lower mortality than the general population.",
            },
            {
                "title": "The two groups diverged after 2021",
                "detail": f"The weighted ratios, vaccinated then unvaccinated, were {y1['weightedVSMR']:.2f} and {y1['weightedUSMR']:.2f} in 2021, {y2['weightedVSMR']:.2f} and {y2['weightedUSMR']:.2f} in 2022 and {y3['weightedVSMR']:.2f} and {y3['weightedUSMR']:.2f} in 2023. Check residence and vital-status linkage before attributing this to vaccination.",
            },
            {
                "title": "The comparison reverses at positive scores",
                "detail": f"Using the same entry rules and matching each recorded positive score, pooled weighted ratios were {by_score[5]['weightedVSMR']:.2f} and {by_score[5]['weightedUSMR']:.2f}. Health and documentation can differ systematically across scores.",
            },
        ],
    }


if __name__ == "__main__":
    os.umask(0o077)
    data = build()
    OUT.parent.mkdir(exist_ok=True, parents=True)
    OUT.write_text(
        json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        + "\n"
    )
    print(
        f"{len(data['rows'])} score-zero groups and {len(data['scoreRows'])} score comparisons"
    )
