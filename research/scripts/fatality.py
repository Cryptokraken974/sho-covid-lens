"""Validate the aggregate mortality report and fingerprint its source snapshots.

Run after the six extraction scripts. --check compares raw files with the
saved manifest without changing it. --archive FILE.zip writes a portable copy
of inputs, scripts, manifest and extracted evidence. No network access.
"""

import argparse
import hashlib
import json
import math
import re
from collections import defaultdict
from datetime import date
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/fatality"
RAW = ROOT / "data/raw/fatality"
MANIFEST = OUT / "manifest.json"
MODULES = ("age", "denmark", "conditions", "certificates", "germany", "hospital")
FIELDS = {
    "sources": "id title issuer date url file",
    "series": "id title study country period population numerator denominator measure unit interval method limitations",
    "findings": "id title summary evidence interpretation limitations",
}
UNITS = {
    "IFR": "%",
    "CFR": "%",
    "Death share": "%",
    "30-day case mortality": "%",
    "Population risk": "%",
    "Excess deaths / infections": "%",
    "Population rate": "per 100,000",
    "HR": "ratio",
    "OR": "ratio",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load():
    return {
        key: json.loads((OUT / f"{key}.json").read_text(encoding="utf-8"))
        for key in MODULES
    }


def text_fields(obj, fields, label):
    for key in fields.split():
        require(
            isinstance(obj.get(key), str) and obj[key].strip(), f"{label} needs {key}"
        )


def check_rows(series):
    key, unit = series["id"], series["unit"]
    require(UNITS.get(series["measure"]) == unit, f"{key} measure/unit mismatch")
    seen = set()
    require(series["rows"], f"{key} missing rows")
    for row in series["rows"]:
        text_fields(row, "age sex condition at", key)
        if "date" in row:
            date.fromisoformat(row["date"])
        identity = tuple(row.get(k) for k in ("age", "sex", "condition", "date"))
        where = f"{key} {identity}"
        require(identity not in seen, f"Duplicate observation {where}")
        seen.add(identity)
        require(row["sex"] in ("Male", "Female", "Both"), where)
        d, b = row["deaths"], row["base"]
        v, lo, hi = row["value"], row["low"], row["high"]
        for n in (d, b):
            require(n is None or (type(n) is int and n >= 0), f"Invalid count {where}")
        for n in (v, lo, hi):
            if n is not None:
                require(
                    type(n) in (float, int) and math.isfinite(n) and n >= 0,
                    f"Invalid number {where}",
                )
                require(unit != "%" or n <= 100, f"Invalid percent {where}")
        if v is None:
            text_fields(row, "note", where)
            # Some small Danish cells disclose only an upper confidence limit.
            require(
                lo is None and (hi is None or key.startswith("denmark-wave")),
                f"Invalid censoring {where}",
            )
        elif hi is not None or lo is not None:
            require(
                lo is not None and hi is not None and lo <= v <= hi,
                f"Invalid interval {where}",
            )
        if b == 0:
            require(d == 0 and v is None, f"Cannot divide by zero {where}")
        elif d is not None and b is not None:
            require(d <= b, f"Deaths exceed denominator {where}")
            # Model coefficients cannot be recovered from unadjusted counts.
            if unit == "%":
                calculated = 100 * d / b
                # These publications round their point estimates and infection counts.
                tolerance = 1e-10
                if key.startswith("age-spain-"):
                    require(
                        abs(row["recalculated"] - calculated) < 1e-10,
                        f"Recalculation {where}",
                    )
                    tolerance = 0.05 if v is not None and v >= 10 else 0.005
                if key == "germany-children":
                    # Original is rounded to 0.01 per 10,000 (0.0001 percentage points).
                    tolerance = 0.00005
                if key == "denmark-retired-regional":
                    tolerance = 0.05 if row["age"] == "70+" else 0.005
                require(
                    v is not None and abs(v - calculated) <= tolerance,
                    f"Count mismatch {where}",
                )


def check_certificates(series):
    def rows(name):
        return series["certificates-" + name]["rows"]

    for key, table in series.items():
        if key.startswith("certificates-burden-"):
            groups = defaultdict(list)
            for row in table["rows"]:
                groups[row["age"], row["sex"]].append(row)
            for records in groups.values():
                total = sum(r["deaths"] for r in records)
                require(
                    len(records) == 6 and {r["base"] for r in records} == {total},
                    f"Condition categories fail to partition {key}",
                )

    # Compare underlying and all-mention counts after regrouping single ages.
    for year, excluded in (("2020", 23), ("2021", 4)):
        detail = rows("single-" + year)
        totals = rows("underlying-" + year)
        rates = rows("rates-" + year)
        require(
            len(detail) == 107 and len(totals) == len(rates) == 63,
            f"Incomplete ages {year}",
        )
        for group, rate in zip(totals, rates):
            require(
                all(group[k] == rate[k] for k in ("age", "sex", "deaths")),
                f"Certificate mismatch {year}",
            )
            require(
                rate["deaths"] >= 10
                or rate["value"] is None
                or "unreliable" in rate["note"],
                f"ONS rate suppression {year}",
            )
        for field in ("deaths", "base"):
            ages = [r[field] for r in detail[1:]]
            require(
                sum(ages) == totals[0][field] == detail[0][field],
                f"Annual totals {year}",
            )
            edges = [0, 1, *range(5, 91, 5), 106]
            for i, group in enumerate(totals[1:21]):
                require(
                    sum(ages[edges[i] : edges[i + 1]]) == group[field],
                    f"Age regrouping {year} {group['age']}",
                )
        # Line order exclusions apply only to the number-of-conditions table.
        require(
            rows("named-" + year)[0]["base"]
            == totals[0]["deaths"]
            == rows("burden-" + year)[0]["base"] + excluded,
            f"Unexpected exclusions {year}",
        )


def validate(data):
    """Validate the checked-in JSON alone, independent of local raw files."""
    index = {kind: {} for kind in FIELDS}
    for key in MODULES:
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
    check_certificates(index["series"])
    return index


def manifest(sources, raw=RAW):
    result = []
    for key, s in sorted(sources.items()):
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
        MANIFEST,
        *(OUT / f"{key}.json" for key in MODULES),
        *(ROOT / "scripts").glob("fatality*.py"),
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
    args = parser.parse_args()
    index = validate(load())
    entries = manifest(index["sources"])
    verify_manifest(entries, index["sources"])
    if args.check:
        expected = json.loads(MANIFEST.read_text(encoding="utf-8"))
        verify_manifest(expected, index["sources"])
        for saved, current in zip(expected, entries):
            require(saved == current, f"Source changed {saved['file']}")
    else:
        MANIFEST.write_text(
            json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    if args.archive:
        archive(args.archive, entries)
    observations = sum(len(t["rows"]) for t in index["series"].values())
    print(
        f"{len(entries)} source files, {len(index['series'])} series, {observations} observations, {len(index['findings'])} findings"
    )


if __name__ == "__main__":
    main()
