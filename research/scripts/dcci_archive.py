"""Create a reproducible public research archive with explicit allowed inputs."""

import csv
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTENTS = [
    "docs/DCCI.md",
    "scripts/dcci.py",
    "scripts/dcci_archive.py",
    "scripts/dcci_reference.py",
    "scripts/dcci_insured.py",
    "scripts/dcci_diagnoses.py",
    "scripts/older.py",
    "scripts/dayzero_czech.py",
    "tests/test_dcci.py",
    "data/dayzero/weekly.json",
    "data/older/czech.json",
    "data/dcci/definition.json",
    "data/dcci/analysis.json",
    "data/dcci/insured.json",
    "data/dcci/reference.json",
    "data/dcci/diagnoses.json",
    "data/raw/older/provenance/pv-method.pdf",
    "data/raw/older/provenance/pv-schema.json",
    "data/raw/older/provenance/pv-verification.json",
    "data/raw/dcci/reference/cz-life.zip",
    "data/raw/dcci/reference/cz-life.pdf",
    "data/raw/dcci/reference/cz-life-methods.pdf",
    "data/raw/dcci/definition/Otevrena-data-NR-04-76-polymorbidita-obyvatel-okres-bydliste-pricina-umrti.csv-metadata.json",
    "data/raw/dcci/definition/Otevrena-data-OIS-12-01-ciselnik-vekove-skupiny-2024-01.csv",
] + [f"data/dcci/score{i}.json" for i in range(6)]


def write(dest):
    manifest = ""
    with zipfile.ZipFile(dest, "w") as archive:

        def add(name, blob):
            entry = zipfile.ZipInfo(name, (2026, 12, 28, 0, 0, 0))
            archive.writestr(entry, blob, compress_type=zipfile.ZIP_DEFLATED)

        for name in sorted(CONTENTS):
            f = ROOT / name
            allowed = (
                (ROOT / "data/raw").resolve() if name.startswith("data/raw/") else ROOT
            )
            assert not f.is_symlink() and f.resolve().is_relative_to(allowed)
            blob = f.read_bytes()
            manifest += f"{hashlib.sha256(blob).hexdigest()}  {name}\n"
            add(name, blob)
        add("SHA256SUMS", manifest.encode())


def table(dest):
    folder = ROOT / "data/dcci"
    spec = json.loads((folder / "analysis.json").read_text())
    with dest.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(spec["columns"])
        for i, count in enumerate(spec["sizes"]):
            rows = json.loads((folder / f"score{i}.json").read_text())["rows"]
            assert len(rows) == count
            for row in rows:
                labels = [
                    axis[idx] for axis, idx in zip(spec["labels"], row[:7], strict=True)
                ]
                writer.writerow(labels + row[7:])


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(exist_ok=True, parents=True)
    table(folder / "DCCI-comparisons.csv")
    write(folder / "Sources-and-analysis.zip")
