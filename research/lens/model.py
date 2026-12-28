"""Validate a benchmark bundle and load an isolated relational projection."""

import math
import re
import sqlite3
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit


TABLES = ("studies", "claims", "comparisons", "documents", "links", "results", "cases")
HISTORY = ("source_snapshots", "audit_runs", "findings", "reviewer_decisions")


def _validate(key, value, kind, required):
    # SQLite affinity permits stringified counts, booleans and non-finite reals.
    # Reject these before binding parameters, while the JSON types are intact.
    if value is None and not required:
        return
    if kind == "INTEGER":
        if type(value) is not int or not -(2**63) <= value < 2**63:
            raise ValueError(f"{key} must be a signed 64-bit integer")
    elif kind == "REAL":
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"{key} must be a finite number")
        if key.endswith("_pct") and round(value, 1) != value:
            raise ValueError(f"{key} must have at most one decimal place")
    elif not isinstance(value, str) or not value.strip() or "\0" in value:
        raise ValueError(f"{key} must be nonempty text")
    elif key in ("id", "study_id", "claim_id", "document_id", "comparison_id", "supersedes_id", "notice_for_id"):
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value):
            raise ValueError(f"invalid {key}")
    elif key in ("published_on", "cutoff"):
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError(f"{key} must use YYYY-MM-DD")
    elif key == "url":
        url = urlsplit(value)
        if (url.scheme != "https" or not url.hostname or url.username is not None
                or url.port == 0 or re.search(r"[\s\x00-\x1f\\]", value)):
            raise ValueError("document URL must be an absolute HTTPS URL without credentials")


def _insert(db, table, rows):
    # Table/column names come only from the fixed schema, never from input keys.
    columns = {row["name"]: row for row in db.execute(f"PRAGMA table_info({table})")}
    params = ", ".join(f":{column}" for column in columns)
    sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({params})"
    for i, row in enumerate(rows):
        try:
            if not isinstance(row, dict):
                raise ValueError("expected an object")
            if row.keys() != columns.keys():
                fields = sorted(row.keys() ^ columns.keys(), key=str)
                raise ValueError(f"missing or unexpected fields {fields}")
            for key, spec in columns.items():
                _validate(key, row[key], spec["type"], spec["notnull"])
            db.execute(sql, row)
        except (ValueError, sqlite3.IntegrityError, OverflowError) as error:
            raise ValueError(f"{table}[{i}] {error}") from error


def _flatten(cases):
    records, sources = [], []
    for i, case in enumerate(cases):
        if not isinstance(case, dict):
            raise ValueError(f"cases[{i}] must be an object")
        record = case.copy()
        evidence = record.pop("evidence", None)
        if not isinstance(evidence, list) or not evidence:
            raise ValueError(f"cases[{i}] requires evidence")
        records.append(record)
        for j, source in enumerate(evidence):
            if not isinstance(source, dict) or source.keys() != {"document_id", "locator", "detail"}:
                raise ValueError(f"invalid cases[{i}].evidence[{j}]")
            sources.append(dict(source, case_id=record.get("id"), position=j,
                                comparison_id=record.get("comparison_id")))
    return records, sources


def _validate_history(db):
    documents = {row["id"]: row for row in db.execute("SELECT * FROM documents")}
    for row in db.execute("""
        SELECT l.comparison_id, l.document_id, l.role, d.notice_for_id FROM links l
        JOIN documents d ON d.id = l.document_id
        WHERE (l.role = 'notice') <> (d.notice_for_id IS NOT NULL)
           OR (l.role = 'notice' AND NOT EXISTS (
                SELECT 1 FROM links target JOIN documents report ON target.document_id = report.id
                WHERE target.comparison_id = l.comparison_id AND target.role = 'report'
                  AND target.document_id = d.notice_for_id AND report.published_on <= d.published_on
           ))
    """):
        raise ValueError(f"invalid notice target for {row['document_id']}")
    visited = set()
    for document_id in documents:
        chain = set()
        current = document_id
        while current not in visited:
            if current in chain:
                raise ValueError(f"cyclic document history at {current}")
            chain.add(current)
            newer = documents[current]
            current = newer["supersedes_id"]
            if current is None:
                break
            older = documents.get(current)
            if not older or older["status"] != "superseded" or older["published_on"] > newer["published_on"]:
                raise ValueError(f"invalid predecessor {current} for {newer['id']}")
        visited.update(chain)
    unrelated = db.execute("""
        SELECT d.id FROM documents d WHERE d.supersedes_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM links a JOIN links b ON a.comparison_id = b.comparison_id
            WHERE a.document_id = d.id AND b.document_id = d.supersedes_id
        )
    """).fetchone()
    if unrelated:
        raise ValueError(f"no shared comparison for predecessor of {unrelated['id']}")
    for row in db.execute("""
        SELECT r.id FROM results r JOIN documents d ON r.document_id = d.id
        WHERE r.cutoff > d.published_on
    """):
        raise ValueError(f"cutoff follows publication for {row['id']}")
    previous = ""
    for row in db.execute("""
        SELECT case_id, position, document_id FROM case_evidence ORDER BY case_id, position
    """):
        published = documents[row["document_id"]]["published_on"]
        if row["position"] and published < previous:
            raise ValueError(f"evidence out of order for {row['case_id']}")
        previous = published


def _history_guards(db):
    """Keep SQLite-specific trigger syntax separate from the relational schema."""
    for table in HISTORY:
        for action in ("UPDATE", "DELETE"):
            db.execute(f"""
                CREATE TRIGGER protect_{table}_{action} BEFORE {action} ON {table}
                BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END
            """)
    for table, field in (("source_snapshots", "sha256"), ("audit_runs", "input_sha256")):
        db.execute(f"""
            CREATE TRIGGER check_{table}_{field} BEFORE INSERT ON {table}
            WHEN NEW.{field} GLOB '*[^0-9a-f]*'
            BEGIN SELECT RAISE(ABORT, '{field} requires lowercase hexadecimal'); END
        """)


def load(data: dict) -> sqlite3.Connection:
    """Return a validated in-memory database. The caller owns the connection."""
    if not isinstance(data, dict) or data.keys() != set(TABLES):
        raise ValueError(f"expected exactly these collections: {', '.join(TABLES)}")
    for table in TABLES:
        if not isinstance(data[table], list):
            raise ValueError(f"{table} must be an array")
    records, sources = _flatten(data["cases"])
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA recursive_triggers = ON")  # Include INSERT OR REPLACE deletions.
        db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
        with db:
            _history_guards(db)
            for table in TABLES:
                _insert(db, table, records if table == "cases" else data[table])
            _insert(db, "case_evidence", sources)
            _validate_history(db)
    except Exception:
        db.close()
        raise
    return db
