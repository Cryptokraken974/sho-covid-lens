"""Offline batch. Run from research with python -m scripts.synthetic_audit INPUTS OUTPUT.

INPUTS holds the reviewed files named <id>.<format>. The manifest contains
only public metadata. Outputs have no inputs, patient identifiers or paths.
"""

import argparse
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np
from lens.number_screen import PIN, audit_file, references, screen, sha
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1] / "data/synthetic"
SOURCES = json.loads((ROOT / "sources.json").read_text())


def clinical(path):
    if path.suffix == ".jmp":
        import jmp_convert

        fields = ["HEIGHTBL", "WEIGHTBL", "BMIBL"]
        frame = jmp_convert.read_jmp(path).to_pandas()[fields]
    else:
        import pyreadstat

        fields = ["AGE"]
        frame, _ = pyreadstat.read_xport(
            str(path),
            encoding="LATIN1",
            disable_datetime_conversion=True,
            usecols=fields,
        )
    import pandas as pd

    selected = {}
    for key in fields:
        selected[1, key] = [
            (i, float(v))
            for i, v in enumerate(pd.to_numeric(frame[key], errors="coerce"), 1)
            if math.isfinite(float(v))
        ]
        if not selected[1, key]:
            raise ValueError("Check field coverage")
    return dict(
        sheets=0, hidden=0, formulas=0, calls=[], text_calls=0, **screen(selected)
    )


def replay(path):
    """External hypothesis, PLOS ONE S1. Reconstruct both classifications and Table 5."""
    if sha(path) != next(s["sha256"] for s in SOURCES if s["id"] == "misc"):
        raise ValueError("Different workbook")

    def read(cached):
        book = load_workbook(path, data_only=cached, read_only=True, keep_links=False)
        try:
            return list(book["Sheet1"].values)
        finally:
            book.close()

    raw, cache = read(False), read(True)
    if len(raw) != 301 or [raw[0][j] for j in (10, 51, 52)] != [
        "CardioVascular",
        "Albumin",
        "AlbX",
    ]:
        raise ValueError("Unexpected columns")
    for i, row in enumerate(raw[1:], 2):
        if row[52] != f"=IF(AZ{i}<3.5,1,2)" or row[10] not in (0, 1):
            raise ValueError("Unexpected classification rule")
    albumin = np.array([r[51] for r in raw[1:]], dtype=float)
    low = albumin < 3.5
    cardio = np.array([r[10] for r in raw[1:]], dtype=bool)
    if not np.array_equal(np.where(low, 1, 2), [r[52] for r in cache[1:]]):
        raise ValueError("Formula cache disagrees")
    groups, blocks = [], []
    u = np.random.RandomState(42).uniform(size=195)
    controls = Counter()
    exact = np.zeros(300, dtype=bool)
    studied = np.zeros(300, dtype=bool)
    for start, end, offset, intercept, slope in [
        (111, 156, 4, 1.0, 2.5),
        (157, 301, 50, 3.6, 1.8),
    ]:
        pick = slice(start - 2, end - 1)
        studied[pick] = True
        y = albumin[pick]
        n = len(y)
        draws = slice(offset, offset + n)
        predicted = np.round(intercept + slope * u[draws], 1)
        errors = np.round(y - predicted, 10)
        exact[pick] = y == predicted

        def compare(seed, draws=draws, y=y, intercept=intercept, slope=slope):
            seq = np.random.RandomState(seed).uniform(size=195)[draws]
            return {
                "seed": seed,
                "r": round(float(np.corrcoef(y, seq)[0, 1]), 8),
                "equal": int((np.round(intercept + slope * seq, 1) == y).sum()),
            }

        for s in sorted({k[1] for k in references()[0]}):
            controls[s] += compare(s)["equal"]
        blocks.append(
            {
                "start": start,
                "end": end,
                "offset": offset,
                "intercept": intercept,
                "slope": slope,
                "n": n,
                "equal": int(exact[pick].sum()),
                "low": int(low[pick].sum()),
                "same_class": int(np.sum((predicted < 3.5) == low[pick])),
                "max_error": float(np.max(abs(errors))),
                "down": int(((predicted > 5.2) & (errors == -0.2)).sum()),
                "above": int((predicted > 5.2).sum()),
                "up": int((errors == 0.5).sum()),
                "comparisons": [compare(s) for s in (40, 41, 42, 43, 44)],
            }
        )
    for label, keep in [
        ("all", np.ones(300, dtype=bool)),
        ("exact", ~exact),
        ("blocks", ~studied),
    ]:
        a, b, c, d = [
            int(x[keep].sum())
            for x in (cardio & low, cardio & ~low, ~cardio & low, ~cardio & ~low)
        ]
        n = a + b + c + d
        odds = a * d / (b * c)
        se = math.sqrt(sum(1 / i for i in [a, b, c, d]))
        chi2 = n * (a * d - b * c) ** 2 / ((a + b) * (c + d) * (a + c) * (b + d))
        groups.append(
            {
                "id": label,
                "n": n,
                "counts": [a, b, c, d],
                "odds": round(odds, 5),
                "ci": [round(odds * math.exp(k * se), 5) for k in (-1.96, 1.96)],
                "pearson_p": math.erfc(math.sqrt(chi2 / 2)),
            }
        )
    if groups[0]["counts"] != [61, 17, 68, 154]:
        raise ValueError("Does not reproduce Table 5")
    return {"blocks": blocks, "groups": groups, "controls": dict(controls)}


def audit(src, folder):
    name = src["id"]
    path = (folder / (name + "." + src["format"])).resolve(strict=True)
    if src["group"] == "Clinical" and path.stat().st_mode & 0o077:
        raise ValueError("Keep clinical inputs private")
    if sha(path) != src["sha256"]:
        raise ValueError("Check release for " + name)
    if src["format"] in ("xpt", "jmp"):
        info = clinical(path)
    else:
        info = audit_file(path, only={(1, "C")} if name == "ihu" else None)
    if sha(path) != src["sha256"]:
        raise ValueError("Input changed during analysis")
    return info


def build(folder):
    sources = {}
    for src in SOURCES:
        name = src["id"]
        result = audit(src, folder)
        # Any new lead requires a separate private review before it is published.
        if (
            (result["hits"] and name != "misc")
            or result["calls"]
            or result["text_calls"]
        ):
            raise ValueError("Review new signal before publication in " + name)
        keys = (
            "columns",
            "short",
            "repetitive",
            "values",
            "sheets",
            "hidden",
            "formulas",
            "prefixes",
            "windows",
            "checks",
        )
        sources[name] = {k: result[k] for k in keys}
        sources[name]["sha256"] = src["sha256"]
        sources[name]["random_formulas"] = len(result["calls"])
        sources[name]["flags"] = len(result["hits"])
        if name == "misc":
            hits = result["hits"]
            if [
                (
                    h["sheet"],
                    h["column"],
                    h["start"],
                    h["offset"],
                    h["family"],
                    h["seed"],
                )
                for h in hits
            ] != [(1, "AZ", n, n - 107, "numpy_rand", 42) for n in range(111, 126)]:
                raise ValueError("Review changed signal")
            sources[name]["signal"] = {
                "start": 111,
                "end": 156,
                "field": "AZ",
                "seed": 42,
                "peak": round(max(h["r"] for h in hits), 7),
                "family": "numpy_rand",
            }
    keys, _ = references()
    return {
        "pin": PIN,
        "seeds": sorted({k[1] for k in keys}),
        "families": dict(Counter(k[0] for k in keys)),
        "sources": sources,
        "case": replay(folder / "misc.xlsx"),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(
        json.dumps(build(args.inputs), indent=2, allow_nan=False) + "\n"
    )
