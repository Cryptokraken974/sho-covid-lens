"""Check statement provenance and reproduce all public exports without a network."""

import csv
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SETS = ("east", "west", "frde", "ukau", "usmedia", "europe")
REQUIRED = {
    "id",
    "country",
    "date",
    "who",
    "role",
    "kind",
    "topic",
    "quote",
    "claim",
    "source",
    "where",
    "then",
    "later",
    "evidence",
    "verdict",
    "why",
    "comparison",
}
OPTIONAL = {"more", "update", "updateUrl"}
TOPICS = {
    "Infection",
    "Symptoms",
    "Transmission",
    "Severe disease",
    "Safety",
    "Death",
    "Persistence",
}
KINDS = {"Government", "Public health", "Clinician", "Media", "Manufacturer"}
VERDICTS = {"Contradicted", "Overstated", "Qualified", "Unresolved", "Revised"}


def records(name):
    return json.loads((ROOT / f"data/claims/{name}.json").read_text(encoding="utf-8"))


def csv_rows(file):
    with file.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


class ClaimsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.statements = [row for key in SETS for row in records(key)]
        cls.by_id = {row["id"]: row for row in cls.statements}
        cls.benchmarks = records("benchmarks")

    def check_url(self, url):
        self.assertNotRegex(url, r"\s")
        parsed = urlsplit(url)
        self.assertEqual(parsed.scheme, "https")
        self.assertTrue(parsed.hostname)
        self.assertIsNone(parsed.username)

    def test_statement_citations(self):
        for row in self.statements:
            with self.subTest(id=row["id"]):
                self.assertEqual(set(row) - OPTIONAL, REQUIRED)
                for key, value in row.items():
                    self.assertIsInstance(value, str, key)
                    if key != "quote" and key not in OPTIONAL:
                        self.assertTrue(value.strip(), key)
                self.assertEqual(
                    date.fromisoformat(row["date"]).isoformat(), row["date"]
                )
                self.assertIn(row["kind"], KINDS)
                self.assertIn(row["topic"], TOPICS)
                self.assertIn(row["verdict"], VERDICTS)
                self.check_url(row["source"])
                self.check_url(row["evidence"])
                if row.get("more"):
                    self.check_url(row["more"])

    def test_updates_are_attributed(self):
        for row in self.statements:
            with self.subTest(id=row["id"]):
                update = row.get("update", "").strip()
                self.assertEqual(bool(update), bool(row.get("updateUrl")))
                if update:
                    self.check_url(row["updateUrl"])
                if row["verdict"] == "Revised":
                    self.assertTrue(update)

    def test_unique_ids_and_coverage(self):
        self.assertEqual(len(self.statements), len(self.by_id))
        self.assertEqual(len(self.benchmarks), len({r["id"] for r in self.benchmarks}))
        self.assertTrue(
            {
                "Australia",
                "European Union",
                "France",
                "Germany",
                "Japan",
                "South Korea",
                "United Kingdom",
                "United States",
            }.issubset({r["country"] for r in self.statements})
        )
        self.assertEqual({r["topic"] for r in self.statements}, TOPICS)
        self.assertEqual({r["kind"] for r in self.statements}, KINDS)

    def test_benchmarks(self):
        ids = {row["id"] for row in self.benchmarks}
        self.assertEqual(len(ids), len(self.benchmarks))
        self.assertEqual({row["comparison"] for row in self.statements}, ids)
        for row in self.benchmarks:
            with self.subTest(id=row["id"]):
                self.assertEqual(
                    set(row),
                    {
                        "id",
                        "title",
                        "topic",
                        "metric",
                        "detail",
                        "source",
                        "route",
                        "calculation",
                    },
                )
                for key, value in row.items():
                    self.assertIsInstance(value, str, key)
                    self.assertTrue(value.strip(), key)
                self.check_url(row["source"])

    def test_endpoints_and_later_revisions(self):
        biden = self.by_id["us-biden-infection"]
        self.assertEqual(biden["who"], "Joe Biden")
        self.assertEqual(biden["date"], "2021-07-21")
        self.assertEqual(biden["topic"], "Infection")
        self.assertEqual(self.by_id["us-biden-death"]["topic"], "Death")
        self.assertEqual(self.by_id["us-pfizer-95"]["topic"], "Symptoms")
        self.assertEqual(self.by_id["jp-kono-duration"]["topic"], "Persistence")
        interim = self.by_id["uk-az-interim"]
        self.assertIn("79%", interim["quote"])
        self.assertIn("76%", interim["update"])
        self.assertNotEqual(interim["source"], interim["updateUrl"])

    def test_qualifications_and_editorial_context(self):
        # The Korean briefing explicitly qualified its estimate as "so far".
        official = self.by_id["kr-jeong-early-deaths"]
        self.assertIn("현재까지는", official["quote"])
        self.assertEqual(official["verdict"], "Qualified")
        broadcast = self.by_id["jp-nhk-bereaved"]
        self.assertEqual(broadcast["quote"], "")
        self.assertEqual(broadcast["kind"], "Media")
        self.assertEqual(broadcast["verdict"], "Revised")

    def test_archive_replay(self):
        expected = {
            "docs/CLAIMS.md",
            "scripts/ade_archive.py",
            "scripts/claims_archive.py",
            "tests/test_claims.py",
            *[f"data/claims/{name}.json" for name in (*SETS, "benchmarks")],
        }

        def export(root, directory):
            subprocess.run(
                [sys.executable, root / "scripts/claims_archive.py", directory],
                cwd=root,
                check=True,
            )

        with tempfile.TemporaryDirectory() as location:
            work = Path(location)
            first, copy, second = work / "first", work / "copy", work / "second"
            export(ROOT, first)
            with ZipFile(first / "Sources-and-analysis.zip") as archive:
                self.assertCountEqual(archive.namelist(), expected | {"SHA256SUMS"})
                manifest = "".join(
                    f"{hashlib.sha256((ROOT / name).read_bytes()).hexdigest()}  {name}\n"
                    for name in sorted(expected)
                )
                self.assertEqual(archive.read("SHA256SUMS"), manifest.encode())
                archive.extractall(copy)
            export(copy, second)
            for path in first.iterdir():
                self.assertEqual(
                    path.read_bytes(), (second / path.name).read_bytes(), path.name
                )
            actual = csv_rows(first / "Statements.csv")
            expected_rows = sorted(
                self.statements, key=lambda row: (row["date"], row["id"])
            )
            self.assertEqual(
                actual,
                [{**dict.fromkeys(OPTIONAL, ""), **row} for row in expected_rows],
            )
            self.assertEqual(csv_rows(first / "Benchmarks.csv"), self.benchmarks)
            links = Counter(
                (r["id"], field, r[field])
                for r in self.statements
                for field in ("source", "evidence", "more", "updateUrl")
                if r.get(field)
            )
            links.update((r["id"], "benchmark", r["source"]) for r in self.benchmarks)
            self.assertEqual(
                Counter(
                    (r["id"], r["type"], r["url"])
                    for r in csv_rows(first / "Sources.csv")
                ),
                links,
            )
