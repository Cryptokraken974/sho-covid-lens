"""Offline checks for locating candidate excerpts in pinned protocol PDFs."""

from hashlib import sha256
import os
import tempfile
import unittest
from unittest.mock import patch

from lens import archive, plan_evidence

NCT = "NCT01234567"
PROTOCOL = "Prot_000.pdf"
SAP = "SAP_001.pdf"


class PlanEvidenceTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"LENS_DATA_DIR": directory}))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("Network lookup")))
        with archive.connection() as db:
            db.execute("INSERT INTO versions VALUES (?,2,'test','today','{}','{}')", (NCT,))
        self.review = dict(trial=dict(id=NCT, revision=2), plans=[])

    def pin(self, filename, pages):
        pdf = b"%PDF-1.6\n" + filename.encode()
        digest = sha256(pdf).hexdigest()
        payload = archive.encode(pages)
        text_hash = sha256(payload.encode()).hexdigest()
        with archive.connection() as db:
            db.execute("INSERT INTO objects VALUES (?,?)", (digest, pdf))
            db.execute(
                "INSERT INTO study_plans VALUES (?,?,?,?,?,?,?,?)",
                (NCT, 2, filename, digest, "today", payload, text_hash, "fixture"),
            )
        saved = dict(hash=digest, text_hash=text_hash, pages=len(pages), passages=[])
        self.review["plans"].append(dict(filename=filename, saved=saved))
        return saved

    def test_scans_every_pinned_page_and_separates_roles(self):
        self.pin(
            PROTOCOL,
            [
                "Table of contents\nNurses and assessors will remain blinded .... 4",
                "Double blind trial in patients with mild symptoms.",
                "Patients will remain\n   blinded to treatment assignment.",
                "The outcome assessors will remain unaware of study group.",
                "Patients will remain blinded to treatment assignment.",
            ],
        )
        self.pin(SAP, ["", "Only the interim statistician will be unblinded."])
        checks = [
            dict(topic="masking", code="mask-" + role)
            for role in ["patient", "care", "assessor", "analyst", "investigator"]
        ]
        rows = plan_evidence.match(self.review, checks)
        self.assertEqual(
            rows[0][0],
            dict(
                filename=PROTOCOL,
                page=3,
                text="Patients will remain blinded to treatment assignment.",
            ),
        )
        self.assertEqual([len(row) for row in rows], [1, 0, 1, 1, 0])
        self.assertEqual(rows[2][0]["page"], 4)
        self.assertEqual(rows[3][0]["filename"], SAP)
        plan_evidence.verify(self.review, rows)

    def test_limits_distinct_relevant_excerpts(self):
        self.pin(
            PROTOCOL,
            [
                "The double-blind trial will recruit patients.",
                "Patients are blinded to assignment.",
                "The patients will remain blinded to treatment allocation.",
                "Patients must remain blinded to treatment assignment.",
            ],
        )
        rows = plan_evidence.match(self.review, [dict(topic="masking", code="mask-patient")])
        self.assertEqual([ref["page"] for ref in rows[0]], [3, 4])
        plan_evidence.verify(self.review, rows)

    def test_method_and_allocation_mechanisms(self):
        self.pin(
            PROTOCOL,
            [
                "The placebo is identical in appearance.",
                "Emergency unblinding will require a safety review.",
                "Randomisation will use permuted blocks of varying size.",
                "The allocation list will be concealed using sealed envelopes.",
                "The study pharmacist will assign participants to a treatment group.",
            ],
        )
        checks = [dict(topic="masking", code=code) for code in ("mask-method", "mask-release")]
        checks.extend(
            dict(topic="allocation", code=code)
            for code in ("randomization", "concealment", "implementation")
        )
        rows = plan_evidence.match(self.review, checks)
        self.assertEqual([row[0]["page"] for row in rows], [1, 2, 3, 4, 5])
        plan_evidence.verify(self.review, rows)

    def test_protocol_topics_and_unknown_topics(self):
        self.pin(
            PROTOCOL,
            [
                "The primary outcome is clinical status on day 15.",
                "The secondary endpoint is all-cause mortality through day 30.",
                "Participants will be excluded if the exclusion criteria apply.",
                "Only the intention to treat analysis population will be considered.",
                "History of amendments to the original protocol.",
            ],
        )
        checks = [
            dict(topic="outcome", title="Primary outcome · clinical status"),
            dict(topic="outcome", title="Secondary outcome · mortality"),
            dict(topic="exclusions"),
            dict(topic="population"),
            dict(topic="changes"),
            dict(topic="unknown"),
        ]
        rows = plan_evidence.match(self.review, checks)
        self.assertEqual([row[0]["page"] for row in rows[:-1]], [1, 2, 3, 4, 5])
        self.assertEqual(rows[-1], [])

    def test_late_attachment_does_not_change_a_saved_comparison(self):
        self.pin(PROTOCOL, ["Participants will be blinded."])
        self.review["plans"][0]["saved"] = None
        self.pin(SAP, ["The study investigators will all remain masked."])
        self.review["plans"].pop()
        self.assertEqual(plan_evidence.match(self.review, [dict(topic="masking")]), [[]])
        with self.assertRaises(ValueError):
            plan_evidence.verify(self.review, [[dict(filename=PROTOCOL, page=1, text="blinded.")]])

    def test_long_unpunctuated_page_is_bounded_and_verbatim(self):
        page = "information " * 40 + "outcome assessors will remain blinded " + "data " * 300
        self.pin(PROTOCOL, [page])
        rows = plan_evidence.match(self.review, [dict(topic="masking", code="mask-assessor")])
        self.assertTrue(rows[0])
        for ref in rows[0]:
            self.assertIn("assessors will remain blinded", ref["text"])
            self.assertIn(ref["text"], page)
            self.assertLessEqual(len(ref["text"]), 500)
        plan_evidence.verify(self.review, rows)

    def test_rejects_replaced_pdf_or_text_even_if_archive_is_consistent(self):
        saved = self.pin(PROTOCOL, ["Participants will remain blinded."])
        for field in ("hash", "text_hash", "pages"):
            with self.subTest(field=field), patch.dict(saved, {field: "different"}):
                with self.assertRaises(ValueError):
                    plan_evidence.match(self.review, [dict(topic="masking")])
                with self.assertRaises(ValueError):
                    plan_evidence.verify(self.review, [[]])
        with patch("lens.plans.raw", return_value=b"%PDF changed"):
            with self.assertRaises(ValueError):
                plan_evidence.match(self.review, [dict(topic="masking")])

    def test_rejects_unverifiable_citations(self):
        self.pin(PROTOCOL, ["Participants remain blinded.", "No evidence here."])
        ref = dict(filename=PROTOCOL, page=1, text="Participants remain blinded.")
        plan_evidence.verify(self.review, [[ref]])
        for change in (
            dict(filename=SAP),
            dict(page=0),
            dict(page=True),
            dict(page=2),
            dict(page=3),
            dict(text=""),
            dict(text="Participants  remain blinded."),
            dict(text="This was not said."),
            dict(status="verified"),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                plan_evidence.verify(self.review, [[ref | change]])
        with self.assertRaises(ValueError):
            plan_evidence.verify(self.review, [[ref] * 3])
