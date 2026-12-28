"""Offline registration, PDF collection, page evidence and integrity boundaries."""

from hashlib import sha256
import json
import os
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from lens import archive, corpus, plans

NCT = "NCT01234567"
NAME = "Prot_SAP_000.pdf"
PDF = b"%PDF-1.6\nsynthetic document\n%%EOF"
PLAN = {
    "filename": NAME,
    "label": "Protocol and analysis plan",
    "date": "2020-05-01",
    "uploadDate": "2021-06-02T09:00",
    "hasProtocol": True,
    "hasSap": True,
    "size": len(PDF),
}
PAGES = [
    "Table of contents\nPrimary outcome .......... 3",
    "",
    "The primary  outcome\n  is clinical status. Masking applies to assessors.",
    "Exclusion criteria follow. The intention-to-treat population includes everyone randomized.",
    "Amendment history",
]


def register(*docs):
    study = {
        "protocolSection": {
            "identificationModule": {"nctId": NCT, "briefTitle": "Synthetic trial"}
        },
        "documentSection": {"largeDocumentModule": {"largeDocs": docs}},
    }
    with patch("lens.registry.fetch", return_value=json.dumps(study).encode()):
        return corpus.acquire(NCT)["item"]["revision"]


def poppler(args, **kw):
    if "-v" in args:
        return subprocess.CompletedProcess(args, 0, stderr=b"pdftotext sample\nCopyright line")
    if kw["input"] != PDF:
        raise AssertionError("Unexpected input to extractor.")
    # Poppler emits a form-feed after each page, including empty interior pages.
    kw["stdout"].write(("\f".join(PAGES) + "\f").encode())
    return subprocess.CompletedProcess(args, 0)


class PlanTests(unittest.TestCase):
    def test_explicit_version_table_preserves_page_dates_and_footnotes(self):
        table = (
            "Protocol Version, Date       Primary Endpoint\n"
            " Protocol Version 1.0, March 20, 2020     Score at day 7*\n"
            " Protocol Version 1.1; April 2, 2020      Score at day 14\n\n* Footnote"
        )
        self.assertEqual(
            list(plans._endpoint_versions(["", table])),
            [
                dict(page=2, version="1.0", date="2020-03-20", endpoint="Score at day 7*"),
                dict(page=2, version="1.1", date="2020-04-02", endpoint="Score at day 14"),
            ],
        )

    def test_skip_ambiguous_endpoint_tables(self):
        table = (
            "Protocol Version, Date       Primary Endpoint\n"
            "Protocol Version 1, March 20, 2020     One\n"
            "Protocol Version 2, April 2, 2020      Two\n"
        )
        for invalid in (
            table.replace("Primary", "Secondary"),
            table.replace("April 2", "April 31"),
            table.replace("Version 2", "Version 1"),
            table.replace("Two", "Two\n     wrapped line"),
            table.split("Protocol Version 2")[0],
        ):
            with self.subTest(table=invalid):
                self.assertEqual(list(plans._endpoint_versions([invalid])), [])

    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"LENS_DATA_DIR": directory}))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("Network lookup")))
        self.fetch = self.enterContext(patch("lens.plans.transport.fetch", return_value=PDF))
        self.which = self.enterContext(
            patch("lens.plans.shutil.which", return_value="/mock/pdftotext")
        )
        self.run = self.enterContext(patch("lens.plans.subprocess.run", side_effect=poppler))

    def test_only_listed_plans_can_be_fetched(self):
        register(
            PLAN,
            {"filename": "SAP_001.pdf", "hasSap": True},
            {"filename": "Prot_002.pdf", "hasProtocol": True},
            {"filename": "ICF_003.pdf", "hasIcf": True},
            {"filename": "../Prot_001.pdf", "hasProtocol": True},
            {"filename": "Prot_003.pdf", "hasProtocol": False},
        )
        docs = plans.documents(NCT, 1)
        self.assertEqual(set(docs), {NAME, "SAP_001.pdf", "Prot_002.pdf"})
        self.assertEqual(docs[NAME]["date"], PLAN["date"])
        self.assertEqual(docs[NAME]["uploaded"], PLAN["uploadDate"])
        for name in (
            "Prot_004.pdf",
            "ICF_003.pdf",
            "../Prot_001.pdf",
            "https://example.org/" + NAME,
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                plans.collect(NCT, 1, name)
        with self.assertRaises(ValueError):
            plans.documents("117", 1)
        bad_study = {"protocolSection": {"identificationModule": {"nctId": "NCT12345678"}}}
        with (
            patch("lens.plans.archive.raw_object", return_value=json.dumps(bad_study).encode()),
            self.assertRaises(ValueError),
        ):
            plans.documents(NCT, 1)
        self.fetch.assert_not_called()

    def test_duplicate_and_oversize_are_rejected_before_fetch(self):
        register(PLAN, PLAN)
        with self.assertRaises(ValueError):
            plans.collect(NCT, 1, NAME)
        register(dict(PLAN, size=plans.transport.LIMIT + 1))
        with self.assertRaises(ValueError):
            plans.collect(NCT, 2, NAME)
        self.fetch.assert_not_called()

    def test_version_pins_page_mapping_and_idempotent_storage(self):
        register(PLAN)
        self.assertIsNone(plans.listing(NCT, 1)[0]["saved"])
        with self.assertRaises(ValueError):
            plans.read(NCT, 1, NAME)
        plans.collect(NCT, 1, NAME)
        initial = plans.listing(NCT, 1)[0]["saved"]
        plans.collect(NCT, 1, NAME)
        self.assertEqual(initial, plans.listing(NCT, 1)[0]["saved"])
        self.fetch.assert_called_once_with(
            "https://cdn.clinicaltrials.gov/large-docs/67/" + NCT + "/" + NAME
        )
        self.assertEqual(self.run.call_count, 2)
        self.assertEqual(initial["extractor"], "pdftotext sample")
        self.assertEqual(initial["hash"], sha256(PDF).hexdigest())
        self.assertEqual(initial["text_hash"], sha256(archive.encode(PAGES).encode()).hexdigest())
        self.assertEqual(initial["pages"], 5)
        self.assertEqual(initial["readable"], 4)
        self.assertEqual(plans.read(NCT, 1, NAME)["pages"], PAGES)
        self.assertEqual(plans.raw(NCT, 1, NAME), PDF)
        first = {}
        for hit in initial["passages"]:
            first.setdefault(hit["topic"], hit["page"])
            self.assertIn(hit["text"], " ".join(PAGES[hit["page"] - 1].split()))
        self.assertEqual(
            first, {"outcome": 3, "masking": 3, "exclusions": 4, "population": 4, "changes": 5}
        )
        # Same filename in a new revision still requires an independent capture.
        register(dict(PLAN, date="2020-06-01"))
        self.assertIsNone(plans.listing(NCT, 2)[0]["saved"])
        with self.assertRaises(ValueError):
            plans.raw(NCT, 2, NAME)
        self.assertEqual(plans.read(NCT, 1, NAME)["pages"], PAGES)
        with archive.connection() as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM study_plans")

    def test_invalid_pdf_or_size_never_reaches_poppler(self):
        register(PLAN)
        for malformed in (b"!" * len(PDF), PDF + b"extra"):
            with self.subTest(prefix=malformed[:6]), self.assertRaises(ValueError):
                self.fetch.return_value = malformed
                plans.collect(NCT, 1, NAME)
        self.run.assert_not_called()
        self.assertIsNone(plans.listing(NCT, 1)[0]["saved"])

    def test_poppler_missing_or_failed_leaves_no_capture(self):
        register(PLAN)
        self.which.return_value = None
        with self.assertRaisesRegex(ValueError, "Poppler"):
            plans.collect(NCT, 1, NAME)
        self.which.return_value = "/mock/pdftotext"
        self.run.side_effect = subprocess.TimeoutExpired("pdftotext", 25)
        with self.assertRaisesRegex(ValueError, "Poppler"):
            plans.collect(NCT, 1, NAME)
        self.assertIsNone(plans.listing(NCT, 1)[0]["saved"])

    def test_damaged_text_and_pdf_are_rejected_independently(self):
        register(PLAN)
        # Simulate previously damaged storage in this test's disposable database.
        digest = sha256(PDF).hexdigest()
        with archive.connection() as db:
            db.execute("INSERT INTO objects VALUES (?,?)", (digest, b"damaged"))
            db.execute(
                "INSERT INTO study_plans VALUES (?,?,?,?,?,?,?,?)",
                (NCT, 1, NAME, digest, "2020-01-01", "[]", "0" * 64, "mock"),
            )
        with self.assertRaises(ValueError):
            plans.raw(NCT, 1, NAME)
        with self.assertRaisesRegex(ValueError, "integrity"):
            plans.read(NCT, 1, NAME)
        with self.assertRaisesRegex(ValueError, "integrity"):
            plans.listing(NCT, 1)

    def test_passage_limit_per_topic_and_blank_pages(self):
        self.assertEqual(list(plans._passages(["", "  "])), [])
        hits = list(plans._passages(["Primary outcome"] * 5))
        self.assertEqual([hit["page"] for hit in hits], [1, 2, 3])
