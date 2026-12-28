"""Verify manual registration imports in a disposable archive, without network requests."""

from hashlib import sha256
import json
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from lens import archive, history


NCT = "NCT12345678"
OTHER = "NCT23456789"


def example(day="2020-03-16", submitted="2020-03-11", measure="Primary outcome"):
    return {
        "protocolSection": {
            "identificationModule": {"nctId": NCT, "officialTitle": "Study"},
            "statusModule": {
                "studyFirstPostDateStruct": {"date": "2020-03-16", "type": "ACTUAL"},
                "lastUpdatePostDateStruct": {"date": day, "type": "ACTUAL"},
                "lastUpdateSubmitDate": submitted,
            },
            "outcomesModule": {"primaryOutcomes": [{"measure": measure, "timeFrame": "28 days"}]},
            "designModule": {"designInfo": {"maskingInfo": {"masking": "NONE"}}},
            "contactsLocationsModule": {"centralContacts": [{"name": "Sample person"}]},
        },
        "resultsSection": {"excluded": "Result module"},
    }


def encode(study):
    return json.dumps(study, indent=2).encode("utf-8")


class RegistrationImportTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"LENS_DATA_DIR": directory}))
        self.enterContext(
            patch("socket.getaddrinfo", side_effect=AssertionError("No online lookup"))
        )

    def test_explicit_download_preserves_exact_bytes_and_projection_excludes_contacts(self):
        self.assertEqual(history.status(NCT), {"id": NCT, "versions": []})
        record = example("2021-06-02", "2021-05-29")
        raw = encode(record)
        digest = sha256(raw).hexdigest()
        summary = history.import_snapshot(NCT, raw)
        self.assertEqual(summary["id"], NCT)
        self.assertEqual(summary["sha256"], digest)
        self.assertEqual(summary["posted"], "2021-06-02")
        self.assertEqual(summary["submitted"], "2021-05-29")
        self.assertEqual(summary["first_posted"], "2020-03-16")
        self.assertEqual(summary["url"], f"https://clinicaltrials.gov/study/{NCT}?tab=history")
        self.assertEqual(history.raw(NCT, digest), raw)
        result = history.load(NCT, digest)
        self.assertEqual(result["summary"], summary)
        self.assertNotIn("Sample person", str(result))
        self.assertNotIn("Result module", str(result))
        self.assertEqual(
            result["protocolSection"]["outcomesModule"], record["protocolSection"]["outcomesModule"]
        )
        self.assertEqual(history.status(NCT)["versions"], [summary])
        self.assertEqual(archive.listing(), [])

    def test_chronological_listing_preserves_variants_and_repeated_imports(self):
        newer = encode(example("2021-08-03", "2021-07-14"))
        first = history.import_snapshot(NCT, newer)
        self.assertEqual(first, history.import_snapshot(NCT, newer))
        other = history.import_snapshot(NCT, encode(example("2021-08-03", "2021-07-14", "Variant")))
        older = history.import_snapshot(NCT, encode(example()))
        self.assertEqual(
            history.status(NCT)["versions"],
            [older] + sorted([first, other], key=lambda s: s["sha256"]),
        )
        self.assertEqual(history.status(OTHER)["versions"], [])
        with self.assertRaises(ValueError):
            history.load(OTHER, first["sha256"])

    def test_missing_optional_dates_and_single_study_wrappers(self):
        record = example()
        status = record["protocolSection"]["statusModule"]
        del status["studyFirstPostDateStruct"], status["lastUpdateSubmitDate"]
        for wrapped in ([record], {"studies": [record]}):
            raw = encode(wrapped)
            meta = history.import_snapshot(NCT, raw)
            self.assertEqual((meta["first_posted"], meta["submitted"]), ("", ""))
            self.assertEqual(history.raw(NCT, meta["sha256"]), raw)

    def test_missing_last_update_never_becomes_a_first_posting(self):
        record = example()
        status = record["protocolSection"]["statusModule"]
        del status["lastUpdatePostDateStruct"]
        with self.assertRaisesRegex(ValueError, "first posting"):
            history.import_snapshot(NCT, encode(record))
        status["lastUpdatePostDateStruct"] = {"date": "2020-05-01", "type": "ESTIMATED"}
        with self.assertRaisesRegex(ValueError, "estimated"):
            history.import_snapshot(NCT, encode(record))

    def test_invalid_calendar_chronology_and_future_dates(self):
        for day in (
            "2020",
            "2020-08",
            "2020-02-31",
            "2020-12-34",
            "20200319",
            "2020-03-15",
            "9999-12-31",
            12,
            None,
        ):
            with self.subTest(day=day), self.assertRaises(ValueError):
                history.import_snapshot(NCT, encode(example(day)))
        with self.assertRaises(ValueError):
            history.import_snapshot(NCT, encode(example(submitted="2020-03-30")))
        self.assertFalse(history.status(NCT)["versions"])

    def test_boundaries_and_study_identity(self):
        single = encode(example())
        for data in (
            b"",
            b"\xff",
            b"{",
            b'{"studies":null}',
            b'{"id":1,"id":2}',
            b'{"value":NaN}',
            b'{"number":1e9999}',
            b'{"x":"\\ud800"}',
            b" " * (history.MAX_SIZE + 1),
            encode([example(), example()]),
            encode({"studies": [example()], "protocolSection": {}}),
            {"study": 1},
        ):
            with self.assertRaises(ValueError):
                history.import_snapshot(NCT, data)
        for key in (OTHER, "NCT112", "NCT１２３４５６７８", None, NCT + "?raw"):
            with self.assertRaises(ValueError):
                history.import_snapshot(key, single)
        for bad in ("not-a-digest", None, "..", "F" * 64):
            with self.assertRaises(ValueError):
                history.raw(NCT, bad)
        self.assertFalse(history.status(NCT)["versions"])

    def test_invalid_analysis_fields_do_not_enter_history(self):
        for key, value in (
            ("outcomesModule", {"primaryOutcomes": [None]}),
            ("outcomesModule", {"primaryOutcomes": [{"timeFrame": ["bad"]}]}),
            ("outcomesModule", {"primaryOutcomes": [{"measure": 14}]}),
            ("eligibilityModule", {"eligibilityCriteria": True}),
            ("designModule", {"enrollmentInfo": {"count": -5}}),
            ("designModule", {"designInfo": {"maskingInfo": {"whoMasked": "SUBJECT"}}}),
            ("armsInterventionsModule", {"armGroups": [{"type": 3}]}),
        ):
            record = example()
            record["protocolSection"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                history.import_snapshot(NCT, encode(record))
        self.assertFalse(history.status(NCT)["versions"])

    def test_protection_and_detection_of_damaged_content(self):
        digest = history.import_snapshot(NCT, encode(example()))["sha256"]
        with archive.connection() as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM registration_imports")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE registration_imports SET posted='2001-01-01'")
            db.execute(
                "INSERT INTO registration_imports VALUES (?,?,?,?,?,?,?)",
                (OTHER, digest, "2020-03-16", "", "", "2021-01-02", b"damaged"),
            )
        for read in (history.load, history.raw):
            with self.assertRaisesRegex(ValueError, "integrity"):
                read(OTHER, digest)
