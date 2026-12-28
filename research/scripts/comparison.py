"""Validate the mortality and vaccine evidence and fingerprint its source snapshots.

Run after the four comparison extractors. --check compares raw files with the
saved manifest without changing it. --archive FILE.zip writes a portable copy
of inputs, scripts, manifest and extracted evidence. No network access.
"""

import argparse
import hashlib
import json
import math
import re
from datetime import date
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/comparison"
RAW = ROOT / "data/raw/comparison"
MANIFEST = OUT / "manifest.json"
MODULES = ("named", "korea", "review", "early")
FIELDS = {
    "sources": "id title issuer date url file",
    "series": "id title study country period population outcome denominator measure unit interval method limitations",
    "findings": "id title summary evidence interpretation limitations",
}
MEASURES = {
    "%": {"IFR", "Case mortality", "Report fatality", "Death share", "Effectiveness"},
    "ratio": {
        "HR",
        "Adjusted HR",
        "Weighted HR",
        "Adjusted RR",
        "IRR",
        "Observed / expected",
        "Relative incidence",
    },
    "per million": {
        "IFR",
        "Reported incidence",
        "Observed rate",
        "Reporting rate",
        "Excess risk",
        "Risk difference",
    },
    "events": {"Count"},
}
STRATA = "age sex health prior product dose window"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(partial=False):
    return {
        key: json.loads((OUT / f"{key}.json").read_text(encoding="utf-8"))
        for key in MODULES
        if not partial or (OUT / f"{key}.json").exists()
    }


def text_fields(obj, fields, label):
    for key in fields.split():
        require(
            isinstance(obj.get(key), str) and obj[key].strip(), f"{label} needs {key}"
        )


def check_counts(events, base, where):
    for n in events, base:
        require(n is None or (type(n) is int and n >= 0), f"Invalid count {where}")
    if base is not None:
        require(base > 0, f"Empty denominator {where}")
        require(events is None or events <= base, f"Events exceed denominator {where}")


def check_rows(series):
    key, unit, measure = series["id"], series["unit"], series["measure"]
    require(measure in MEASURES.get(unit, ()), f"{key} measure/unit mismatch")
    if measure == "IFR":
        require(
            unit == ("%" if key.startswith("named-") else "per million"),
            f"{key} IFR scale",
        )
    seen = set()
    require(series["rows"], f"{key} missing rows")
    for row in series["rows"]:
        text_fields(row, STRATA + " at", key)
        for k in ("group", "note"):
            require(isinstance(row.get(k, ""), str), f"Invalid {k} in {key}")
        identity = tuple(row.get(k, "") for k in (STRATA + " group").split())
        where = f"{key} {identity}"
        require(identity not in seen, f"Duplicate observation {where}")
        seen.add(identity)
        require(row["sex"] in ("Male", "Female", "Both"), where)
        d, b = row["events"], row["base"]
        check_counts(d, b, where)
        if "controlEvents" in row or "controlBase" in row:
            require(
                "controlEvents" in row and "controlBase" in row,
                f"Incomplete control arm {where}",
            )
            check_counts(row["controlEvents"], row["controlBase"], where)
        v, lo, hi = row["value"], row["low"], row["high"]
        for n in (v, lo, hi):
            if n is not None:
                require(
                    type(n) in (float, int) and math.isfinite(n),
                    f"Invalid number {where}",
                )
                require(
                    n >= 0
                    or measure in {"Effectiveness", "Excess risk", "Risk difference"},
                    f"Invalid sign {where}",
                )
                require(unit != "%" or n <= 100, f"Invalid percent {where}")
        if v is None:
            text_fields(row, "note", where)
            # Danish small cells sometimes disclose only the upper confidence limit.
            require(
                lo is None and (hi is None or key.startswith("review-ifr-wave")),
                f"Invalid censoring {where}",
            )
        elif hi is not None or lo is not None:
            require(
                lo is not None and hi is not None and lo <= v <= hi,
                f"Invalid interval {where}",
            )
        if measure == "Count":
            require(d is not None and d == v, f"Event count mismatch {where}")
        # Ratios, excess risks and Kaplan–Meier estimates cannot be recovered by division.
        if (
            d is not None
            and b is not None
            and measure
            in {
                "IFR",
                "Death share",
                "Report fatality",
                "Observed rate",
                "Reporting rate",
            }
        ):
            scale = 1_000_000 if unit == "per million" else 100
            # Rounded VSD rates, UK dose totals and German child IFRs.
            tolerance = {
                "early-vsd": 0.055,
                "early-tts": 0.1,
                "review-ifr-children": 0.5,
            }.get(key, 1e-8)
            require(
                v is not None and abs(v - scale * d / b) <= tolerance,
                f"Count mismatch {where}",
            )


def validate(data, partial=False):
    """Validate the checked-in JSON alone, independent of local raw files."""
    index = {kind: {} for kind in FIELDS}
    require(
        data and set(data) <= set(MODULES) and (partial or set(data) == set(MODULES)),
        "Wrong module inventory",
    )
    for key in data:
        for kind, fields in FIELDS.items():
            items = data[key][kind]
            require(items, f"Missing {key} {kind}")
            for item in items:
                text_fields(item, fields, key)
                ident = item["id"]
                require(
                    ident.startswith(key + "-") and ident not in index[kind],
                    f"Invalid {kind} ID {ident}",
                )
                index[kind][ident] = item
    sources = index["sources"]
    for s in sources.values():
        date.fromisoformat(s["date"])
        require(
            re.fullmatch(r"[a-z0-9-]+\.[a-z0-9]+", s["file"])
            and s["file"].startswith(s["id"].split("-")[0] + "-")
            and s["url"].startswith("https://"),
            f"Invalid source {s['id']}",
        )
    require(
        len({s["file"] for s in sources.values()}) == len(sources),
        "Duplicate source filename",
    )
    cited = set()
    for item in [*index["series"].values(), *index["findings"].values()]:
        key = item["id"]
        require(item["refs"], f"Missing references {key}")
        for ref in item["refs"]:
            text_fields(ref, "id at", key)
            require(ref["id"] in sources, f"Unresolved reference {key} {ref['id']}")
            if "page" in ref:
                require(
                    type(ref["page"]) is int and ref["page"] >= 1, f"Invalid page {key}"
                )
            cited.add(ref["id"])
    require(cited == set(sources), f"Uncited sources {set(sources) - cited}")
    for f in index["findings"].values():
        require(
            f["seriesIds"] and set(f["seriesIds"]) <= set(index["series"]),
            f"Unknown series in {f['id']}",
        )
    for series in index["series"].values():
        check_rows(series)
    return index


def inputs(sources):
    """Include the frozen mortality tables read by comparison_review.py."""
    all_inputs = dict(sources)
    if any(key.startswith("review-") for key in sources):
        for country in ("denmark", "germany"):
            key = f"review-{country}-input"
            require(key not in sources, f"Duplicate input {key}")
            all_inputs[key] = {
                "file": f"review-{country}.json",
                "url": f"data/fatality/{country}.json",
            }
    return all_inputs


def check_mortality_inputs(series, raw=RAW):
    """Match age, sex, numerator and rate scale against the frozen IFR tables."""
    for country, suffixes in (
        (
            "denmark",
            (
                "wave1-30",
                "wave2-30",
                "wave1-60",
                "wave2-60",
                "omicron-30",
                "omicron-60",
            ),
        ),
        ("germany", ("children",)),
    ):
        source = json.loads(
            (raw / f"review-{country}.json").read_text(encoding="utf-8")
        )
        tables = {t["id"]: t for t in source["series"]}
        for suffix in suffixes:
            key = "review-ifr-" + suffix
            table = tables[f"{country}-{suffix}"]
            eligible = [
                r for r in table["rows"] if r["condition"] == "No recorded comorbidity"
            ]
            rows = series[key]["rows"]
            require(len(eligible) == len(rows), f"Missing strata {key}")
            for r, original in zip(rows, eligible):
                require(
                    r["health"] == "None recorded"
                    and r["product"] == "Infection"
                    and r["events"] == original["deaths"]
                    and all(r[k] == original[k] for k in ("age", "sex", "base", "at")),
                    f"Misaligned mortality records {key}",
                )
                for k in ("value", "low", "high"):
                    percent = original[k]
                    expected = None if percent is None else round(percent * 10_000, 7)
                    require(r[k] == expected, f"Incorrect IFR conversion {key} {k}")


def manifest(sources, raw=RAW):
    result = []
    for key, s in sorted(inputs(sources).items()):
        path = raw / s["file"]
        require(
            path.is_file() and not path.is_symlink() and path.stat().st_size > 0,
            f"Missing or invalid file {path}",
        )
        content = path.read_bytes()
        result.append(
            {
                "id": key,
                "file": s["file"],
                "bytes": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
                "url": s["url"],
            }
        )
    return result


def verify_manifest(entries, sources):
    sources = inputs(sources)
    require([e["id"] for e in entries] == sorted(sources), "Invalid manifest inventory")
    for e in entries:
        source = sources[e["id"]]
        require(
            e["file"] == source["file"] and e["url"] == source["url"],
            f"Wrong source in manifest {e['id']}",
        )
        require(
            type(e["bytes"]) is int
            and e["bytes"] > 0
            and re.fullmatch("[0-9a-f]{64}", e["sha256"]),
            f"Invalid fingerprint {e['id']}",
        )
    require(
        len({e["sha256"] for e in entries}) == len(entries),
        "Duplicate raw file content",
    )


def archive(destination, entries):
    require(destination.suffix.lower() == ".zip", "Expected an archive ending in .zip")
    files = [
        ROOT / "docs/COMPARISON.md",
        ROOT / "tests/test_comparison.py",
        MANIFEST,
        *(OUT / f"{key}.json" for key in MODULES),
        ROOT / "scripts/comparison.py",
        *(ROOT / f"scripts/comparison_{key}.py" for key in MODULES),
    ]
    hashes = {RAW / e["file"]: e["sha256"] for e in entries}
    destination.parent.mkdir(exist_ok=True, parents=True)
    with ZipFile(destination, "w") as bundle:
        for path in sorted([*files, *hashes]):
            content = path.read_bytes()
            if path in hashes:
                require(
                    hashlib.sha256(content).hexdigest() == hashes[path],
                    f"Changed while packaging {path}",
                )
            # Avoid embedding local paths and run-specific timestamps.
            name = path.relative_to(ROOT).as_posix()
            bundle.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify all source files against the existing manifest",
    )
    parser.add_argument(
        "--archive",
        type=Path,
        metavar="FILE.zip",
        help="Save the source files, scripts and report data",
    )
    parser.add_argument(
        "--partial",
        action="store_true",
        help="Validate available modules without writing a manifest or archive",
    )
    args = parser.parse_args()
    if args.partial and (args.check or args.archive):
        parser.error("--check and --archive require all modules")
    data = load(args.partial)
    index = validate(data, args.partial)
    entries = manifest(index["sources"])
    verify_manifest(entries, index["sources"])
    if "review" in data:
        check_mortality_inputs(index["series"])
    if args.check:
        expected = json.loads(MANIFEST.read_text(encoding="utf-8"))
        verify_manifest(expected, index["sources"])
        for saved, current in zip(expected, entries):
            require(saved == current, f"Source changed {saved['file']}")
    elif not args.partial:
        MANIFEST.write_text(
            json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    if args.archive:
        archive(args.archive, entries)
    observations = sum(len(t["rows"]) for t in index["series"].values())
    print(
        f"{len(entries)} input files, {len(index['series'])} series, {observations} observations, {len(index['findings'])} findings"
    )


if __name__ == "__main__":
    main()
