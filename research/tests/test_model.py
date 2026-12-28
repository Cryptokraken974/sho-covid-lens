import json
import sqlite3
import unittest
from contextlib import closing
from copy import deepcopy
from pathlib import Path

from lens.model import HISTORY, load


FIXTURE = Path(__file__).resolve().parents[1] / "data" / "benchmarks.json"


def find(rows, key):
    return next(row for row in rows if row["id"] == key)


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def invalid(self, bundle):
        with self.assertRaises(ValueError):
            with closing(load(bundle)):
                pass

    def test_round_trip_does_not_change_source_or_invent_runs(self):
        self.data["documents"].reverse()  # Successors may arrive first.
        original = deepcopy(self.data)
        with closing(load(self.data)) as db:
            self.assertEqual(self.data, original)
            self.assertFalse(db.in_transaction)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            for case in original["cases"]:
                rows = db.execute("""
                    SELECT document_id, locator, detail FROM case_evidence
                    WHERE case_id = ? ORDER BY position
                """, (case["id"],))
                self.assertEqual([dict(row) for row in rows], case["evidence"])
            for table in HISTORY:
                self.assertIsNone(db.execute(f"SELECT * FROM {table}").fetchone())

    def test_invalid_shapes_and_primitives(self):
        self.invalid(None)
        self.invalid({**self.data, "unrecognized": []})
        self.invalid({**self.data, "cases": {}})
        for collection, changed in [
            ("studies", {"id": "../escape"}),
            ("documents", {"published_on": "2023-02-29"}),
            ("documents", {"url": "javascript:alert(1)"}),
            ("documents", {"url": "https://user:pass@example.org/"}),
            ("documents", {"coverage": "unknown"}),
            ("results", {"control_n": "10"}),
            ("results", {"control_n": True}),
            ("results", {"estimate": float("nan")}),
            ("results", {"notes": "  "}),
            ("cases", {"rule": "TRUTH"}),
            ("cases", {"evidence": []}),
            ("cases", {"extra": 1}),
        ]:
            with self.subTest(field=changed):
                data = deepcopy(self.data)
                data[collection][0].update(changed)
                self.invalid(data)
        del self.data["results"][0]["cutoff"]
        self.invalid(self.data)

    def test_result_bounds_and_paired_fields(self):
        for changed in [
            {"treatment_n": 0},
            {"treatment_events": -1},
            {"control_events": 4000},
            {"control_events": None},
            {"treatment_pct": 101},
            {"control_pct": 25.11},
            {"control_pct": None},
            {"randomized_control_n": 3155, "randomized_treatment_n": None},
            {"randomized_control_n": 3154, "randomized_treatment_n": 1561},
            {"estimate": None},
            {"estimate": 3},
            {"low": -1},
            {"high": None},
            {"interval": None},
            {"cutoff": "2100-01-01"},
        ]:
            with self.subTest(field=changed):
                data = deepcopy(self.data)
                find(data["results"], "recovery-final").update(changed)
                self.invalid(data)

    def test_reported_discrepancy_survives_for_auditing(self):
        find(self.data["results"], "recovery-final")["treatment_pct"] = 30.0
        with closing(load(self.data)) as db:
            row = db.execute("SELECT treatment_pct FROM results WHERE id='recovery-final'").fetchone()
            self.assertEqual(row[0], 30.0)

    def test_references_require_the_right_comparison(self):
        wrong_document = find(self.data["results"], "orchid-final")["document_id"]
        data = deepcopy(self.data)
        find(data["cases"], "recovery")["evidence"][0]["document_id"] = wrong_document
        self.invalid(data)
        find(self.data["results"], "recovery-final")["document_id"] = wrong_document
        self.invalid(self.data)

    def test_lineage_and_timeline(self):
        data = deepcopy(self.data)
        find(data["cases"], "recovery")["evidence"].reverse()
        self.invalid(data)
        for scenario in ("missing", "later", "cycle"):
            with self.subTest(scenario=scenario):
                data = deepcopy(self.data)
                current = next(d for d in data["documents"] if d["supersedes_id"])
                earlier = find(data["documents"], current["supersedes_id"])
                if scenario == "missing":
                    current["supersedes_id"] = "missing"
                elif scenario == "later":
                    earlier["published_on"] = "2100-01-01"
                else:
                    earlier["published_on"] = current["published_on"]
                    earlier["supersedes_id"] = current["id"]
                    current["status"] = "superseded"
                self.invalid(data)

    def test_history_can_be_extended_but_cannot_be_overwritten(self):
        report = find(self.data["results"], "orchid-final")
        with closing(load(self.data)) as db:
            db.execute("""
                INSERT INTO source_snapshots (id, document_id, sha256, access)
                VALUES ('s', ?, ?, 'open')
            """, (report["document_id"], "a" * 64))
            db.execute("""
                INSERT INTO audit_runs (id, engine, engine_version, ruleset_version, input_sha256)
                VALUES ('run', 'test', '1', '1', ?)
            """, ("b" * 64,))
            db.execute("""
                INSERT INTO findings VALUES ('f', 'run', ?, ?, 's', ?, 'DENOMINATOR', 'review', 'Test')
            """, (report["comparison_id"], report["document_id"], report["locator"]))
            db.execute("""
                INSERT INTO reviewer_decisions (id, finding_id, reviewer, decision, rationale, supersedes_id)
                VALUES ('first', 'f', 'reviewer', 'defer', 'Check source', NULL),
                       ('second', 'f', 'reviewer', 'confirm', 'Source checked', 'first')
            """)
            for table in HISTORY:
                for sql in (f"DELETE FROM {table}", f"UPDATE {table} SET id = id",
                            f"INSERT OR REPLACE INTO {table} SELECT * FROM {table}"):
                    with self.subTest(sql=sql), self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
                        db.execute(sql)
