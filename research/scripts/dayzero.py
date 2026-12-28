"""Verify the frozen day-zero evidence and package public aggregate inputs.

Private trial and population records never enter the archive. For a fresh
manifest intentionally omit --check only after reviewing all input changes.
"""

from pathlib import Path
import argparse
import hashlib
import json
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/dayzero"
RAW = ROOT / "data/raw"
PRIVATE = Path.home() / ".covid-lens-inputs"
MANIFEST = OUT / "manifest.json"
MODULES = ["daily", "weekly", "trials", "az", "revisions", "germany"]


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def validate(check_private=False):
    inventory = []
    public = []
    inputs = [
        r
        for name in MODULES
        for r in json.loads((OUT / (name + ".json")).read_text())["sources"]
    ]
    inputs.append(
        dict(
            id="cz-meta",
            file="cz-meta.json",
            url="https://data.mzcr.cz/data/schemata/402/Otevrena-data-NR-26-30-COVID-19-prehled-populace-2024-01.csv-metadata.json",
        )
    )
    for src in inputs:
        name = src["file"]
        if name != Path(name).name:
            raise ValueError(name)
        if name.endswith((".jmp", ".xpt", ".csv.gz", ".tar.xz")):
            if check_private:
                file = PRIVATE / name
                if file.is_symlink() or file.stat().st_mode & 0o077:
                    raise ValueError("Private file permissions")
                if digest(file) != src["sha256"]:
                    raise ValueError(name)
            inventory.append(
                dict(
                    id=src["id"],
                    file=name,
                    access="separate",
                    url=src["url"],
                    sha256=src["sha256"],
                    bytes=src["bytes"],
                )
            )
            continue
        file = (
            RAW
            / ("dossiers" if src["id"].startswith(("trial-", "az-")) else "dayzero")
            / name
        )
        if file.is_symlink() or not file.is_file():
            raise ValueError(name)
        sha = digest(file)
        if src.get("sha256", sha) != sha:
            raise ValueError(name)
        public.append(file)
        inventory.append(
            dict(
                id=src["id"],
                file=file.relative_to(ROOT).as_posix(),
                access="included",
                url=src["url"],
                sha256=sha,
                bytes=file.stat().st_size,
            )
        )
    if (
        len(set(r["id"] for r in inventory)) != len(inventory)
        or len(inventory) - len(public) != 6
    ):
        raise ValueError("Input inventory changed")
    return inventory, public


def package(path, public, inventory):
    files = public + [
        MANIFEST,
        ROOT / "docs/DAYZERO.md",
        ROOT / "tests/test_dayzero.py",
        ROOT / "app/dayzero.ts",
        ROOT / "scripts/dayzero.py",
    ]
    files += [
        ROOT / "scripts" / ("dayzero_" + k + ".py")
        for k in ["az", "trials", "czech", "germany", "revisions"]
    ]
    files += [OUT / (k + ".json") for k in MODULES]
    files += [
        ROOT / "data/dossiers" / (k + ".json")
        for k in ["micro", "moderna", "pfizer", "az", "registry"]
    ]
    digests = {r["file"]: r["sha256"] for r in inventory if r["access"] == "included"}
    if path.suffix != ".zip":
        raise ValueError("Use a .zip destination")
    with ZipFile(path, "w") as z:
        for f in sorted(files):
            filename = f.relative_to(ROOT).as_posix()
            data = f.read_bytes()
            if f in public and hashlib.sha256(data).hexdigest() != digests[filename]:
                raise ValueError(filename)
            z.writestr(ZipInfo(filename), data, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--private", action="store_true")
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    inventory, public = validate(args.private)
    if args.check:
        if inventory != json.loads(MANIFEST.read_text()):
            raise ValueError("Input hashes differ")
    else:
        MANIFEST.write_text(json.dumps(inventory, indent=2) + "\n")
    if args.archive:
        package(args.archive, public, inventory)
    print(
        f"{len(inventory)} sources, {len(public)} public snapshots, {len(inventory) - len(public)} held separately"
    )
