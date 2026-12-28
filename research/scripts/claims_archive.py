"""Export the public statements, supporting links and comparison figures offline."""

import json
import sys
from pathlib import Path

from ade_archive import ROOT, table, write

SETS = ("east", "west", "frde", "ukau", "usmedia", "europe")
CONTENTS = [
    "docs/CLAIMS.md",
    "scripts/ade_archive.py",
    "scripts/claims_archive.py",
    "tests/test_claims.py",
    *[f"data/claims/{key}.json" for key in (*SETS, "benchmarks")],
]
COLUMNS = (
    "id",
    "country",
    "date",
    "who",
    "role",
    "kind",
    "topic",
    "verdict",
    "quote",
    "claim",
    "source",
    "where",
    "then",
    "later",
    "evidence",
    "more",
    "why",
    "comparison",
    "update",
    "updateUrl",
)
OPTIONAL = {"more", "update", "updateUrl"}


def records(name):
    return json.loads(
        (ROOT / "data/claims" / f"{name}.json").read_text(encoding="utf-8")
    )


def statement(row):
    # Explicit columns retain updates even if the first record has no correction.
    if extra := set(row).difference(COLUMNS):
        raise ValueError(f"Unmapped statement fields in {row['id']}: {sorted(extra)}")
    if bool(row.get("update")) != bool(row.get("updateUrl")):
        raise ValueError(f"Incomplete update for {row['id']}")
    return {k: row.get(k, "") if k in OPTIONAL else row[k] for k in COLUMNS}


def references(statements, benchmarks):
    # Keep repeated URLs. A source may serve different purposes across statements.
    for row in statements:
        for field in ("source", "evidence", "more", "updateUrl"):
            if row[field]:
                yield {
                    "id": row["id"],
                    "type": field,
                    "topic": row["topic"],
                    "label": row["who"],
                    "url": row[field],
                }
    for row in benchmarks:
        yield {
            "id": row["id"],
            "type": "benchmark",
            "topic": row["topic"],
            "label": row["title"],
            "url": row["source"],
        }


def package(folder):
    statements = sorted(
        (statement(row) for name in SETS for row in records(name)),
        key=lambda r: (r["date"], r["id"]),
    )
    benchmarks = records("benchmarks")
    if len({r["id"] for r in statements}) != len(statements):
        raise ValueError("Duplicate statement IDs")
    folder.mkdir(parents=True, exist_ok=True)
    table(folder / "Statements.csv", statements)
    table(folder / "Sources.csv", list(references(statements, benchmarks)))
    table(folder / "Benchmarks.csv", benchmarks)
    (folder / "CLAIMS.md").write_bytes((ROOT / "docs/CLAIMS.md").read_bytes())
    write(folder / "Sources-and-analysis.zip", CONTENTS)


if __name__ == "__main__":
    package(Path(sys.argv[1]))
