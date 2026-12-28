"""Create a reproducible public research archive with explicit allowed inputs."""

import csv
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTENTS = [
    "docs/ADE.md",
    "scripts/ade_inputs.py",
    "scripts/ade_days.py",
    "scripts/ade_cases.py",
    "scripts/ade_archive.py",
    "scripts/dayzero_czech.py",
    "data/dayzero/daily.json",
    "data/dayzero/weekly.json",
    "data/ade/timing.json",
    "data/ade/cases.json",
    "data/ade/immunity.json",
    "data/ade/organs.json",
    "data/ade/persistence.json",
    "data/ade/context.json",
    "tests/test_ade.py",
    "data/raw/older/provenance/pv-method.pdf",
    "data/raw/older/provenance/pv-schema.json",
    "data/raw/older/provenance/pv-verification.json",
]


def write(dest, contents=CONTENTS):
    manifest = ""
    with zipfile.ZipFile(dest, "w") as archive:

        def add(name, blob):
            entry = zipfile.ZipInfo(name, (2026, 12, 28, 0, 0, 0))
            archive.writestr(entry, blob, compress_type=zipfile.ZIP_DEFLATED)

        for name in sorted(contents):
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


def decode(labels, columns, rows, **extra):
    for row in rows:
        decoded = [labels[i][v] if i < len(labels) else v for i, v in enumerate(row)]
        yield {**extra, **dict(zip(columns, decoded, strict=True))}


def package(folder):
    folder.mkdir(exist_ok=True, parents=True)

    def data(name):
        return json.loads((ROOT / f"data/ade/{name}.json").read_text())

    days, cases = data("timing"), data("cases")
    timings = []
    for field, rule in (
        ("rows", "Latest dose until next"),
        ("follow", "First dose through later doses"),
    ):
        timings.extend(decode(days["labels"], days["columns"], days[field], rule=rule))
    table(folder / "Timing.csv", timings)
    table(
        folder / "Cases.csv",
        list(decode(cases["labels"], cases["columns"], cases["rows"])),
    )
    table(
        folder / "Long-COVID.csv",
        list(decode(days["labels"][:1], cases["longColumns"], cases["longRows"])),
    )
    papers = [
        article
        for name in ("immunity", "organs", "persistence", "context")
        for article in data(name)
    ]
    links = [
        {"topic": p["title"], "classification": p["level"], **s}
        for p in papers
        for s in p["sources"]
    ]
    table(folder / "Sources.csv", links)
    (folder / "ADE.md").write_bytes((ROOT / "docs/ADE.md").read_bytes())
    write(folder / "Sources-and-analysis.zip")


if __name__ == "__main__":
    package(Path(sys.argv[1]))
