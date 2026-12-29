"""Offline screening. No observed values, sheet names or file paths in results."""

import csv
import hashlib
import json
import math
import re
import subprocess
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

VENDOR = Path(__file__).resolve().parents[1] / "vendor/pubbug"
PIN = "2a920174cba985c53de864f0df99a054b84fbd58"
FILES = {
    "sequences.mjs": "10667ea411a2c65803cf3646cb3b169b69eb0793103cc2ccd4ceec1b791fa2c2",
    "forensics/generator.mts": "70d2b3d274316d281258cf7b5b52f25d7aeabf882976e8a75677f6d34a939c55",
    "forensics/matlab.mts": "e706511a63aac831b3cfac2b74ceaa9435368b0dc83660d7cc9d77ee88a1d513",
}
WINDOW = 32
LIMIT = 2_000_000
CALL = re.compile(r"\b(RAND|RANDBETWEEN|RANDARRAY)\s*\(", re.IGNORECASE)
STRINGS = re.compile(r""""(?:""|[^"])*"|'(?:''|[^'])*'|\[[^\]]*\]""")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@lru_cache(maxsize=1)
def references():
    """Only public, fixed statistical reference draws go through Node."""
    if any(sha(VENDOR / name) != want for name, want in FILES.items()):
        raise ValueError("Check the PubBug source pin")
    rows = json.loads(
        subprocess.check_output(
            ["node", "--experimental-strip-types", "sequences.mjs"],
            cwd=VENDOR,
            stdin=subprocess.DEVNULL,
            timeout=30,
        )
    )
    seeds = sorted({seed for _, seed, _ in rows})
    for seed in seeds:
        for method in ("random", "standard_normal"):
            rng = np.random.Generator(np.random.PCG64(seed))
            rows.append(("pcg_" + method, seed, getattr(rng, method)(274)))
    keys, values = [], []
    for family, seed, draws in rows:
        # Legacy NumPy uniform and MATLAB twister uniform share a reference.
        for offset in range(25 if family in ("numpy_rand", "matlab_randn") else 5):
            keys.append((family, seed, offset))
            values.append(draws[offset : offset + 250])
    if len(set(keys)) != 10080 or len(keys) != 10080:
        raise ValueError("Unexpected library size")
    return keys, np.array(values, dtype=float)


def normalized(a):
    d = a - a.mean(axis=1, keepdims=True)
    norms = np.linalg.norm(d, axis=1, keepdims=True)
    return d / np.where(norms > 0, norms, 1)


def match_details(x, y, key):
    """Report a fit separately from equality, even for near-perfect correlations."""
    family, seed, offset = key
    dx = x - x.mean()
    slope = float(dx @ (y - y.mean()) / (dx @ dx))
    intercept = float(y.mean() - slope * x.mean())
    direct = float(np.max(np.abs(x - y)))
    residual = float(np.max(np.abs(y - (slope * x + intercept))))
    return {
        "family": family,
        "seed": seed,
        "offset": offset,
        "n": len(x),
        "r": float(np.corrcoef(x, y)[0, 1]),
        "slope": slope,
        "intercept": intercept,
        "max_error": direct,
        "max_residual": residual,
        "kind": "direct"
        if direct <= 1e-12
        else "rescaled"
        if residual <= 1e-12 * float(np.ptp(y))
        else "similar",
    }


def screen(columns, rolling=True):
    """Columns map (sheet number, field) to ordered (row number, numeric value) pairs.

    Run the PubBug prefix and a moving contiguous 32-row test. Do not bridge
    blanks, formulas or text for the moving test. Keep at most one best family
    per window. Reviewers must group overlapping hits for the same draws.
    """
    keys, bank = references()
    sizes = defaultdict(list)
    result = {
        "columns": len(columns),
        "values": sum(map(len, columns.values())),
        "short": 0,
        "repetitive": 0,
        "prefixes": 0,
        "windows": 0,
        "hits": [],
    }
    chunks = []
    for addr, items in columns.items():
        if len(items) < 8:
            result["short"] += 1
            continue
        rows = np.fromiter((i for i, _ in items), dtype=int)
        values = np.fromiter((v for _, v in items), dtype=float)
        n = min(len(items), 250)
        if len(set(values[:60])) >= 6:
            sizes[n].append((addr, rows[:n], values[:n]))
        else:
            result["repetitive"] += 1
        if rolling and n >= WINDOW:
            chunks.append((addr, rows, values))

    def compare(batch, mode, base):
        y = np.array([entry[2] for entry in batch], dtype=float)
        n = y.shape[1]
        scores = normalized(y) @ base.T
        best = scores.argmax(axis=1)
        result[mode] += len(y)
        for i in np.flatnonzero(
            scores[np.arange(len(y)), best] >= (0.999 if n >= 12 else 0.9999)
        ):
            (sheet, col), rows, obs = batch[i]
            k = best[i]
            detail = match_details(bank[k, :n], obs, keys[k])
            result["hits"].append(
                dict(
                    sheet=sheet,
                    column=col,
                    start=int(rows[0]),
                    end=int(rows[-1]),
                    test=mode,
                    **detail,
                )
            )

    for n, entries in sizes.items():
        base = normalized(bank[:, :n])
        for i in range(0, len(entries), 256):
            compare(entries[i : i + 256], "prefixes", base)
    if chunks:
        base = normalized(bank[:, :WINDOW])
        batch = []
        for addr, rows, values in chunks:
            # One row per index. Only select consecutive physical records.
            starts = np.flatnonzero(
                rows[WINDOW - 1 :] - rows[: 1 - WINDOW] == WINDOW - 1
            )
            for i in starts:
                segment = values[i : i + WINDOW]
                if len(set(segment)) < 6:
                    continue
                batch.append((addr, rows[i : i + WINDOW], segment))
                if len(batch) == 256:
                    compare(batch, "windows", base)
                    batch.clear()
        if batch:
            compare(batch, "windows", base)
    result["checks"] = (result["prefixes"] + result["windows"]) * len(keys)
    return result


def read_book(path, only=None):
    """No macro execution, recalc, external links, cached formula results or text coercion."""
    if path.stat().st_size > 64 * 1024**2:
        raise ValueError("Source exceeds 64 MiB limit")
    columns = defaultdict(list)
    stats = {"sheets": 0, "hidden": 0, "formulas": 0, "calls": [], "text_calls": 0}
    count = 0

    def add(sheet, letter, row, value):
        if math.isfinite(value) and abs(value) < 1e100:
            columns[sheet, letter].append((row, float(value)))
        else:
            raise ValueError("Nonfinite or out-of-range value")

    if path.suffix.lower() in (".csv", ".tsv"):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for i, row in enumerate(
                csv.reader(
                    stream, delimiter="\t" if path.suffix.lower() == ".tsv" else ","
                ),
                1,
            ):
                count += len(row)
                if count > LIMIT or len(row) > 16384:
                    raise ValueError("Oversized table")
                for j, field in enumerate(row, 1):
                    field = field.strip()
                    if field.startswith("=") and CALL.search(STRINGS.sub("", field)):
                        stats["text_calls"] += 1
                    if re.fullmatch(
                        r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", field
                    ):
                        add(1, get_column_letter(j), i, float(field))
    elif path.suffix.lower() == ".xlsx":
        with ZipFile(path) as book:
            files = book.infolist()
            if len(files) > 4096 or sum(x.file_size for x in files) > 160 * 1024**2:
                raise ValueError("Oversized workbook")
            if any("vbaproject" in f.filename.lower() for f in files):
                raise ValueError("Macro-enabled workbook excluded")
        book = load_workbook(path, read_only=True, keep_links=False, data_only=False)
        try:
            for s, ws in enumerate(book.worksheets, 1):
                stats["sheets"] += 1
                stats["hidden"] += int(ws.sheet_state != "visible")
                ws.reset_dimensions()
                for row in ws.iter_rows():
                    count += max(1, len(row))
                    if count > 10 * LIMIT:
                        raise ValueError("Oversized worksheet")
                    for cell in row:
                        if cell.data_type == "f":
                            stats["formulas"] += 1
                            text = getattr(cell.value, "text", cell.value)
                            if isinstance(text, str) and (
                                call := CALL.search(STRINGS.sub("", text))
                            ):
                                stats["calls"].append(
                                    {
                                        "sheet": s,
                                        "cell": cell.coordinate,
                                        "function": call[1].upper(),
                                    }
                                )
                        elif (
                            cell.data_type == "n"
                            and type(cell.value) in (float, int)
                            and (only is None or (s, cell.column_letter) in only)
                        ):
                            add(s, cell.column_letter, cell.row, cell.value)
        finally:
            book.close()
    else:
        raise ValueError("Expected XLSX, CSV or TSV")
    return columns, stats


def audit_file(path, rolling=True, only=None):
    columns, stats = read_book(path, only)
    return dict(sha256=sha(path), **stats, **screen(columns, rolling))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Screen one local workbook or delimited source. Keep results private."
    )
    parser.add_argument("file", type=Path)
    parser.add_argument("--prefix-only", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            audit_file(args.file, not args.prefix_only), allow_nan=False, indent=2
        )
    )
