"""Reproduce the unlinked Czech insured-population comparison.

Run: uv run --with duckdb python scripts/dcci_insured.py [archive.7z] [weekly.csv.gz]
Without an archive path, prefer the private cache, falling back to a temporary download.
Requires bsdtar with 7z support or 7zz. Only the aggregate JSON is retained.
"""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/dcci/insured.json"
PRIVATE = Path.home() / ".covid-lens-inputs"
BASE = "https://data.mzcr.cz/data/"
NAME = "Otevrena-data-NR-04-76-polymorbidita-obyvatel-okres-bydliste-pricina-umrti"
AGE_CODES = "Otevrena-data-OIS-12-01-ciselnik-vekove-skupiny-2024-01.csv"
URL = BASE + "distribuce/455/" + NAME + ".7z"
DIGEST = "773bf9ff345c934d660a677503c747fb5ad296883092acf0620b8778de711e3a"
AGES = {66070079: "70–79", 66080089: "80–89", 66090999: "90+"}
SEXES = {1: "Male", 2: "Female"}
COLUMNS = [
    "year",
    "age",
    "sex",
    "n",
    "deaths",
    "nZero",
    "deathsZero",
    "zeroPct",
    "deathPctZero",
    "deathPctOther",
]


def scan():
    # Keep decompressed person records in the pipe, never in the report directory.
    with duckdb.connect() as db:
        db.execute(
            "set threads=2; set memory_limit='850MB'; set temp_directory=''; set enable_progress_bar=false"
        )
        return db.execute("""select rok::int,vek_kod::int,pohlavi::int,count(*) n,
            sum(umrti_bin::int) deaths,countif(DCCI::int=0) nZero,
            countif(DCCI::int=0 and umrti_bin='1') deathsZero,
            countif(umrti_bin is null or umrti_bin not in ('0','1') or DCCI is null or DCCI::int<0) invalid
            from read_csv('/dev/stdin',header=true,all_varchar=true,strict_mode=true,delim=',')
            group by all order by all""").fetchall()


def extract(path, worker=__file__):
    if (
        path.stat().st_size != 287311694
        or hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST
    ):
        raise ValueError("Unrecognised Ministry archive")
    command = (
        ["7zz", "x", "-so", str(path)]
        if shutil.which("7zz")
        else ["bsdtar", "-xOf", str(path)]
    )
    with subprocess.Popen(command, stdout=subprocess.PIPE) as stream:
        result = subprocess.check_output(
            [sys.executable, worker, "--aggregate"], stdin=stream.stdout
        )
        if stream.wait() != 0:
            raise ValueError("Failed to read the entire 7z archive")
    return json.loads(result)


def selected(path):
    # Second query is fully independent. No row linkage, no common identifiers.
    src = json.loads((ROOT / "data/dcci/analysis.json").read_text())["source"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != src["sha256"]:
        raise ValueError("Weekly release changed")
    with duckdb.connect() as db:
        db.execute(
            "set threads=4; set temp_directory=''; create macro iso(s) as strptime(s||'-1','%G-%V-%u')::DATE"
        )
        rows = db.execute(
            """with x as (
          select iso(DatumPozitivity) pos, DCCI::int score,
          iso(DatumUmrtiLPZ) dod, iso(Umrti) covid,
          iso(Datum_Prvni_davka) firstday, iso(least(Datum_Druha_davka,Datum_Treti_davka,
          Datum_Ctvrta_davka,Datum_Pata_davka,Datum_Sesta_davka,Datum_Sedma_davka)) additional,
          greatest(pos+28,date_trunc('week',make_date(isoyear(pos)+1,1,7))::date) ent
          from read_csv(?,header=true,all_varchar=true)
          where Infekce='1' and left(RokNarozeni,4) between '1920' and '1929'
          and Pohlavi in ('1','2') and DatumPozitivity is not null and TypTestu is not null)
          select isoyear(pos),count(*),countif(score=0) from x
          where ent<date '2024-01-01' and (dod is null or dod>=ent)
          and (covid is null or covid>=ent) and (firstday is null or firstday>=ent)
          and (additional is null or firstday<=additional)
          group by all order by all""",
            [str(path)],
        ).fetchall()
    return rows


def sources():
    def source(name, title, date, url, size, sha):
        return {
            "id": "insured-" + name,
            "title": title,
            "date": date,
            "issuer": "ÚZIS ČR",
            "url": url,
            "file": url.split("/")[-1],
            "bytes": size,
            "sha256": sha,
        }

    return [
        source(
            "population",
            "Publicly insured residents · diseases and deaths by year",
            "2025-05-22",
            URL,
            287311694,
            DIGEST,
        ),
        source(
            "schema",
            "NR-04-76 · official data dictionary",
            "2025-05-21",
            BASE + "schemata/455/" + NAME + ".csv-metadata.json",
            7990,
            "e75be4080b9b8b8cfed1a0ace95adadee06c65b85222d729be7c7b4a7444fe16",
        ),
        source(
            "ages",
            "NZIS · official age bands",
            "2024-11-15",
            BASE + "distribuce/403/" + AGE_CODES,
            34067,
            "24514f0ed35b7281b819d9014be17344aafa4a31bf43495c88145af8829962f0",
        ),
        {
            "id": "insured-method",
            "title": "NR-04-76 · methods, pp. 2 and 4",
            "issuer": "ÚZIS ČR",
            "url": "https://www.nzip.cz/data/nrhzs/metodicke-popisy/"
            + NAME
            + "-2025-01.pdf",
        },
    ]


def report(cells, comparison):
    if any(
        bad
        or (code in AGES and sex not in SEXES)
        or not 2014 <= year <= 2023
        or not (0 <= d0 <= n0 <= n and 0 <= d - d0 <= n - n0)
        for year, code, sex, n, d, n0, d0, bad in cells
    ):
        raise ValueError("Check years, sex, score and death flags")

    def pct(a, b):
        return round(100 * a / b, 6)

    rows = []
    for year in range(2014, 2024):
        for code, age in AGES.items():
            subset = {
                s: values[:4] for y, c, s, *values in cells if (year, code) == (y, c)
            }
            if set(subset) != set(SEXES):
                raise ValueError("Missing age group")
            for s, label in [(0, "Both"), *SEXES.items()]:
                n, d, n0, d0 = subset[s] if s else map(sum, zip(*subset.values()))
                rows.append(
                    [
                        year,
                        age,
                        label,
                        n,
                        d,
                        n0,
                        d0,
                        pct(n0, n),
                        pct(d0, n0),
                        pct(d - d0, n - n0),
                    ]
                )
    seniors = {r[0]: r for r in rows if r[1:3] == ["90+", "Both"]}
    _y, age, _sex, n, d, n0, d0, p0, pd0, pd1 = seniors[2023]
    findings = [
        {
            "title": "How common was score zero at 90+?",
            "detail": f"In 2023, {n0:,} of {n:,} publicly insured people aged 90+ had DCCI zero ({p0:.2f}%). Among them {d0:,} died that year ({pd0:.2f}%), compared with {pd1:.2f}% at higher scores.",
        },
        {
            "title": "The share with score zero changed after vaccine rollout",
            "detail": "Among people born in 1920–29 who passed both checks, the share with score zero versus the insured population aged 90+ was "
            + ", ".join(
                f"{pct(z, t):.1f}% vs {seniors[yr][7]:.1f}% in {yr}"
                for yr, t, z in comparison
            )
            + ". The infection cohort requires survival to entry and no dose before entry. Later cohorts therefore select a much smaller group. Age bands also differ slightly.",
        },
    ]
    return {
        "sources": sources(),
        "columns": COLUMNS,
        "rows": rows,
        "findings": findings,
        "inputRows": sum(r[3] for r in cells),
        "comparisonColumns": ["firstPositiveISOYear", "n", "nZero"],
        "comparison": comparison,
        "comparisonSource": "cz-week",
        "method": "Each person contributes once per covered year. We counted all deaths using umrti_bin, without filtering on cause. DCCI zero share uses the whole age and sex group. Annual death percentages use each score group separately. The independent weekly comparison uses first positives in birth bands 1920–29 with known test type and no recorded pre-entry death. Entry is the later of four weeks after the positive test and the first Monday of the next year. We excluded earlier vaccination. The weekly source is the same as the main DCCI analysis.",
        "limitations": "Only publicly insured people identifiable in basic registers are covered. The five-year DCCI window includes the observation year, including care before death that year. A zero score cannot establish the absence of illness. These annual fractions are descriptive. They cannot establish registry completeness, vaccination effects or baseline mortality for a selected cohort. No individuals were linked.",
    }


if __name__ == "__main__":
    if sys.argv[1:] == ["--aggregate"]:
        print(json.dumps(scan()))
    else:
        with tempfile.TemporaryDirectory() as work:
            path = Path(sys.argv[1]) if len(sys.argv) > 1 else PRIVATE / "cz-insured.7z"
            if len(sys.argv) == 1 and not path.exists():
                path = Path(work) / "insured.7z"
                subprocess.run(["curl", "-fsSL", "-o", str(path), URL], check=True)
            data = report(
                extract(path),
                selected(
                    Path(sys.argv[2])
                    if len(sys.argv) > 2
                    else PRIVATE / "cz-20241011.csv.gz"
                ),
            )
            OUT.write_text(
                json.dumps(data, ensure_ascii=False, allow_nan=False) + "\n",
                encoding="utf-8",
            )
