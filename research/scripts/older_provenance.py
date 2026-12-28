"""Reproduce the 2024 Czech weekly release provenance audit from frozen checks.

uv run --with duckdb python scripts/older_provenance.py [private-path.csv.gz]

The permanent repository stores public metadata and digests only. The observations
in pv-verification.json come from HTTP range responses, restricted to bytes received.
Keys start and end are inclusive offsets, so request Range: bytes={start}-{end}
with If-Match set to the quoted release ETag to repeat the server-side comparison.
"""

import csv
import gzip
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/older/provenance"
OUTPUT = ROOT / "data/older/provenance.json"
DEFAULT = Path.home() / ".covid-lens-inputs/cz-20241011.csv.gz"
N_PDF = 12580942  # Methodology p.4
CSV_SHA = "fd8cf16b1d09f08ec3d1209135ebd651153ac7b4b9a4392927d3d68decad107b"
META_BASE = "https://data.mzcr.cz/data/schemata/402/Otevrena-data-NR-26-30-COVID-19-prehled-populace-2024-"
INFO = json.loads((RAW / "pv-verification.json").read_text())


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def compare(path):
    with path.open("rb") as f:
        require(
            hashlib.file_digest(f, "sha256").hexdigest() == CSV_SHA,
            "Private CSV snapshot changed",
        )
        require(
            path.stat().st_size == INFO["releases"]["01"]["bytes"], "CSV length changed"
        )
        counts = []
        for name, release in INFO["releases"].items():
            end = -1
            total = 0
            samples = 0
            for b in INFO["ranges"]:
                if b["release"] != name:
                    continue
                require(
                    b["start"] > end and b["start"] <= b["end"] < release["bytes"],
                    "Invalid or overlapping offsets",
                )
                end = b["end"]
                n = end - b["start"] + 1
                shifted = name == "09-11"
                f.seek(b["start"] - int(shifted and b["start"] != 0))
                block = f.read(n)
                if shifted and not b["start"]:
                    block = block.replace(b'"Pohlavi"', b'"pohlavi"', 1).replace(
                        b'"TypTestu"', b'"Typ_testu"', 1
                    )[:n]
                require(
                    hashlib.sha256(block).hexdigest() == b["sha256"],
                    f"Digest failed at {name} byte {b['start']}",
                )
                samples += 1
                total += n
            counts.append(
                [
                    f"2024-{name}.csv",
                    release["bytes"],
                    samples,
                    total,
                    round(100 * total / release["bytes"], 3),
                ]
            )
    return counts


def read_csv(db, path):
    schema, other = [
        json.loads((RAW / name).read_text())
        for name in ["pv-schema.json", "pv-former-schema.json"]
    ]
    require(schema["tableSchema"] == other["tableSchema"], "Schemas changed")
    with path.open(encoding="utf-8") as f:
        require(
            next(csv.reader(f))
            == [c["name"] for c in schema["tableSchema"]["columns"]],
            "CSV does not match schema",
        )
    db.execute("SET threads=4")
    db.execute(
        """create temp table x as
        select ID::bigint id, Infekce::int num, Pohlavi sex, RokNarozeni birth,
               DatumPozitivity positive, DatumUmrtiLPZ lpz,
               Datum_Prvni_davka v, DCCI::integer as c
        from read_csv(?, header=True,all_varchar=True)""",
        [str(path)],
    )


def calculations(db):
    n, unique, late, earliest, latest, early, early_lpz = db.execute(
        """select count(*), count(distinct id), countif(id>? and positive>='2024-35'),
               min(positive), max(positive), countif(positive<'2020-36'),
               countif(lpz<'2020-36')
        from x""",
        [N_PDF],
    ).fetchone()
    require(unique == n and latest == "2024-41", "Unexpected release")
    gap = n - N_PDF
    rows = db.execute(
        """select coalesce(cast(num as varchar),'No positive'), count(*), countif(c=0),
               countif(sex is null and birth='-'),
               countif(sex is null and birth='-' and v is null and lpz is null),
               countif(id>?)
        from x group by num order by num nulls first""",
        [N_PDF],
    ).fetchall()
    require(
        [r[0] for r in rows] == ["No positive", "1", "2", "3"]
        and rows[0][1] == rows[0][2]
        and sum(r[-1] for r in rows) == gap,
        "Unexpected infection ordinals or IDs",
    )
    weekly = db.execute(
        """with weeks as (
            select positive w, countif(num=1) n1, countif(num=2) n2, countif(num=3) n3
            from x where positive>='2024-34' group by positive
        ), cumul as (
            select *, sum(n2+n3) over(order by w desc) repeats from weeks
        )
        select replace(w,'-','-W'), n1, n2, n3, n2+n3, repeats, ?-repeats
        from cumul order by w""",
        [gap],
    ).fetchall()
    require(len(weekly) == 8, "Unexpected weekly coverage")
    return n, gap, late, earliest, latest, early, early_lpz, rows, weekly


def report(counts, stats):
    n, gap, late, earliest, _latest, early, early_lpz, rows, weekly = stats
    roster = rows[0][1] + rows[1][1]
    high, low = weekly[1][-2], weekly[2][-2]
    sources = []
    for name, ext, url, title, date in [
        (
            "method",
            "pdf",
            INFO["pdfOfficial"],
            "NZIP weekly methodology · mirrored PDF",
            "2024-09-04",
        ),
        (
            "schema",
            "json",
            META_BASE + "01.csv-metadata.json",
            "2024-01 CSV metadata",
            "2024-10-10",
        ),
        (
            "former-schema",
            "json",
            META_BASE + "09-11.csv-metadata.json",
            "2024-09-11 CSV metadata",
            "2024-10-10",
        ),
        (
            "index",
            "html",
            "https://data.mzcr.cz/data/distribuce/402/",
            "Distribution 402 · both CSV files",
            "2024-10-11",
        ),
        (
            "verification",
            "json",
            INFO["catalogue"],
            "NZIP catalogue · audit notes and HTTP range digests",
            "2024",
        ),
    ]:
        sources.append(
            {
                "id": "pv-" + name,
                "file": f"pv-{name}.{ext}",
                "url": url,
                "title": title,
                "date": date,
                "issuer": "ÚZIS ČR / COVID Lens"
                if name == "verification"
                else "ÚZIS ČR",
            }
        )

    def ref(name, at):
        return {"id": "pv-" + name, "at": at}

    data_ref = ref("schema", "ID, Infekce, DatumPozitivity, DatumUmrtiLPZ and DCCI")
    return {
        "sources": sources,
        "sections": [
            {
                "id": "pv-counts",
                "title": "Why are there more rows than documented?",
                "location": "Czechia",
                "period": "October 2024 release",
                "summary": f"The CSV has {n:,} data rows. The methodology lists {N_PDF:,}. The {gap:,} additional rows cannot tell us how many people or deaths changed.",
                "method": f"The file contains one row per recorded infection or one placeholder if none was recorded. Counting placeholders and first infections gives {roster:,} possible people. The other {n - roster:,} rows represent repeat infections. IDs identify rows. Only {late:,} IDs above the published count have a positive test from week 35 of 2024 onward.",
                "limitations": f"All {rows[0][1]:,} rows without a recorded infection have DCCI zero, including {rows[0][3]:,} with unknown sex and birth year. The methods describe scoring at positivity. Zero cannot establish good health, missing claims or residence status. The file lacks a stable person ID.",
                "columns": [
                    "Infection order",
                    "Rows",
                    "DCCI zero",
                    "Sex and birth year unknown",
                    "Also no dose 1 or LPZ week",
                    "ID above PDF count",
                ],
                "rows": rows,
                "refs": [
                    ref(
                        "method",
                        "pp. 2, 4–5 and 12–15 · row rule, total, random row ID, death week and DCCI",
                    ),
                    data_ref,
                ],
            },
            {
                "id": "pv-weeks",
                "title": "Could extra weeks explain the gap?",
                "location": "Czechia",
                "period": "2024 · weeks 34–41",
                "summary": f"Under a fixed roster, repeat infections after 31 August could account for {low:,}–{high:,} rows ({low / gap:.1%}–{high / gap:.1%} of the gap). That still leaves {gap - high:,}–{gap - low:,} rows unexplained.",
                "method": "Each row tests a different starting week through week 41. Assume the people and earlier records stay unchanged. A first infection replaces a placeholder. Each repeat adds one row. The catalogue ends on Saturday of week 35. Including none or all of that week’s repeats bounds the possible contribution of Sunday.",
                "limitations": f"This tests a possible later cutoff. We lack the exact file used for the PDF count. The catalogue starts on 1 September 2020, but the methods use ISO week {earliest[-2:]} of 2020. Before week 36 of 2020 the CSV already contains {early:,} positive records and {early_lpz:,} rows with death weeks. These are row counts and can overlap.",
                "columns": [
                    "Starting week",
                    "First",
                    "Second",
                    "Third",
                    "Weekly repeats",
                    "Repeats through W41",
                    "Gap left",
                ],
                "rows": weekly,
                "refs": [
                    ref("verification", "NZIP · Časové pokrytí (coverage dates)"),
                    ref(
                        "method",
                        "pp. 1–2, 4–5 · document dates, row definition, total and ISO weeks",
                    ),
                    data_ref,
                ],
            },
            {
                "id": "pv-bytes",
                "title": "Do the Ministry files match the working copy?",
                "location": "Czechia",
                "period": "11 October 2024",
                "summary": f"The local CSV matches the size and all {counts[0][3]:,} bytes checked against the Ministry’s 2024-01 file. The remaining bytes have not been independently verified.",
                "method": "We compared SHA-256 digests of nonoverlapping byte ranges against the decompressed local file. The second version is one byte longer. Its sampled bytes match after changing Pohlavi to pohlavi and TypTestu to Typ_testu in the header and shifting later offsets by one byte. Both published schemas list the same fields.",
                "limitations": "The samples cover only parts of the first 40% of each file. Transfers stopped early and further requests failed. No official whole-file digest was found. The two versions may differ elsewhere. The archived PDF came from a pinned mirror checked against the indexed NZIP text. The verification file records the mirror URL and sampled digests.",
                "columns": [
                    "CSV suffix",
                    "Official bytes",
                    "Ranges",
                    "Bytes checked",
                    "Checked (%)",
                ],
                "rows": counts,
                "refs": [
                    ref("index", "2024-01 and 2024-09-11 · both dated 11 October"),
                    ref("schema", "tableSchema"),
                    ref("former-schema", "tableSchema"),
                    ref(
                        "verification",
                        "Local verification record · releases, ranges, pdfMirror",
                    ),
                ],
            },
        ],
    }


def main(source):
    with tempfile.TemporaryDirectory(prefix="cz-provenance-") as work:
        path = Path(work) / "weekly.csv"
        with gzip.open(source, "rb") as f, path.open("wb") as out:
            shutil.copyfileobj(f, out, 1024 * 1024)
        counts = compare(path)
        with duckdb.connect() as db:
            db.execute("SET temp_directory = ?", [work])
            read_csv(db, path)
            result = report(counts, calculations(db))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT)
