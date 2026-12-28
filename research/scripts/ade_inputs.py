"""Private, temporary projections for the timing and severity audits."""

import contextlib
import hashlib
import os
import subprocess
import tempfile
from pathlib import Path

import duckdb
from dayzero_czech import DIGEST, EXACT, PRIV, ROOT, WEEK, make_table

OUT = ROOT / "data/ade"
PRODUCTS = ["Combined", "Pfizer", "Moderna", "AstraZeneca"]
AGE = ["All ages", "5–39", "40–59", "60–86", "87–101"]
SEX = ["Both", "Female", "Male"]


def extract(work, weekly):
    path = PRIV / (WEEK if weekly else EXACT)
    if path.stat().st_mode & 0o077:
        raise ValueError("Check file permissions")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != DIGEST[path.name]:
            raise ValueError("Wrong release")
    with duckdb.connect() as db:
        db.execute(
            "set threads=4;set enable_progress_bar=false;set memory_limit='2300MB'"
        )
        db.execute("set temp_directory=?", [str(work)])
        if weekly:

            def wk(k):
                return f"((strptime({k}||'-1','%G-%V-%u')::DATE - date '2020-12-21') // 7)::int"

            names = ["Prvni", "Druha", "Treti", "Ctvrta", "Pata", "Sesta", "Sedma"]
            doses = ",".join(
                f"{wk('Datum_' + s + '_davka')} as d{i}, OckovaciLatkaKod_{s}_davka as p{i}"
                for i, s in enumerate(names, 1)
            )
            db.execute(
                f"""create temp table src as select Pohlavi as sex,try_cast(left(RokNarozeni,4) as int) as birth, DCCI::int score,
              {wk("DatumPozitivity")} pos,{wk("DatumUmrtiLPZ")} died,{wk("Umrti")} reported,{wk("Long_COVID")} lc,
              {wk("min_JIP")} icu, {wk("min_Hospitalizace")} hosp, PrimPricinaHospCOVID as primary_covid, TypTestu as test, {doses}
              from read_csv(?,all_varchar=true,header=true)
              where Infekce='1' and Pohlavi in ('1','2') and DatumPozitivity is not null""",
                [str(path)],
            )
        else:
            raw = work / "daily.csv"
            with raw.open("wb") as target:
                subprocess.run(["tar", "-xOf", str(path)], stdout=target, check=True)
            make_table(db, raw, False)
        db.execute(
            "copy src to ? (format parquet)",
            [str(work / ("weekly.parquet" if weekly else "daily.parquet"))],
        )


@contextlib.contextmanager
def data(weekly):
    os.umask(0o077)
    OUT.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as work, duckdb.connect() as db:
        root = Path(work)
        extract(root, weekly)
        db.execute(
            "set threads=4;set enable_progress_bar=false;set memory_limit='2400MB'"
        )
        db.execute("set temp_directory=?", [work])
        db.read_parquet(
            str(root / ("weekly.parquet" if weekly else "daily.parquet"))
        ).create_view("src")
        yield db


CODES = [
    ["CO01", "CO06", "CO08", "CO09", "CO16", "CO20", "CO21", "CO23", "CO24"],
    ["CO02", "CO15", "CO19"],
    ["CO03"],
]


def product(field):
    return (
        "case "
        + " ".join(
            f"when {field} in ({','.join(repr(x) for x in codes)}) then {n}"
            for n, codes in enumerate(CODES, 1)
        )
        + " else 0 end"
    )
