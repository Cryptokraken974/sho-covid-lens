"""Create a reproducible public research archive with explicit allowed inputs."""

import csv
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTENTS = [
    "docs/FOLLOWUP.md",
    "scripts/followup.py",
    "scripts/followup_verify.py",
    "scripts/followup_archive.py",
    "scripts/dcci.py",
    "scripts/older.py",
    "scripts/dayzero_czech.py",
    "data/dcci/analysis.json",
    "data/dcci/score0.json",
    "data/dcci/followup.json",
    "tests/test_followup.py",
    "data/raw/older/provenance/pv-method.pdf",
    "data/raw/older/provenance/pv-schema.json",
    "data/raw/older/provenance/pv-verification.json",
]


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


def table(dest, rows):
    with dest.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def package(folder):
    folder.mkdir(exist_ok=True, parents=True)
    data = json.loads((ROOT / "data/dcci/followup.json").read_text())
    for name in ("closing", "weeks"):
        table(folder / f"Follow-up-{name}.csv", data[name])
    write(folder / "Sources-and-analysis.zip")


if __name__ == "__main__":
    package(Path(sys.argv[1]))
