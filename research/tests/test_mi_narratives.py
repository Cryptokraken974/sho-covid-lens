"""Synthetic documents test case boundaries, attribution and safe aggregates."""

import unittest
from datetime import datetime

from scripts import mi_narratives as m


class SponsorReports(unittest.TestCase):
    def setUp(self):
        self.code = "US" + "0" * 7
        self.ref = "MOD-" + "0" * 4 + "-0"
        self.term = "Myocardial infarction"
        self.assessment = "The investigator assessed myocardial infarction as not related to study drug."
        self.sender = " Case Comment/Sender's Comment: The event was considered unrelated to treatment in agreement with the investigator."

    def test_isolate_case(self):
        unrelated = "US" + "9" * 7
        parts = [
            f"Participant Number: {self.code} Narrative Overview",
            "follow-up",
            f"Participant Number: {unrelated} Narrative Overview ECG",
        ]
        text, pages = m.selected_narratives(parts, [self.code])[self.code]
        self.assertIn("follow-up", text)
        self.assertNotIn("ECG", text)
        self.assertEqual(pages, [1, 2])
        with self.assertRaises(ValueError):
            m.selected_narratives(parts * 2, [self.code])

    def test_timing(self):
        start = datetime(1980, 1, 2)
        for day, want in [(1, False), (2, True), (9, True), (10, False)]:
            text = f"ECG {day} Jan 1980 (Study Day"
            self.assertEqual(m.dated_procedure(text, m.PROCEDURES["ecg"], start), want)
        self.assertFalse(m.dated_procedure("previous ECG", m.PROCEDURES["ecg"], start))

    def test_cioms_boundaries(self):
        entry = f"{self.ref} {self.term}"
        self.assertEqual(m.cioms_reference(entry, self.term), self.ref)
        with self.assertRaises(ValueError):
            m.cioms_reference(entry + " " + entry, self.term)
        sample = [
            "scanned",
            f"Page 2 of 2 {self.ref} {self.assessment}",
            "Another report with troponin",
        ]
        self.assertFalse(m.linked_cioms(sample, [self.ref])[self.ref]["cioms_troponin"])
        sample[1] = sample[1].replace("2 of 2", "2 of 3")
        with self.assertRaises(ValueError):
            m.linked_cioms(sample, [self.ref])

    def test_sender_reason_must_be_explicit(self):
        a = "History of cardiac disease. " + self.assessment
        self.assertFalse(m.cioms_evidence(a)["sender_unrelated"])
        self.assertFalse(m.cioms_evidence(a + self.sender)["sender_context"])
        self.assertTrue(
            m.cioms_evidence(a + self.sender + " That history remains a confounder.")[
                "sender_context"
            ]
        )
        with self.assertRaises(ValueError):
            m.cioms_evidence(a + " Pending adjudication")

    def test_form_only_counts_mentions_in_adverse_event_sections(self):
        forms = [self.code, "Form: Adverse Events STEMI", "Other form: Troponin"]
        code, f = m.form_evidence(forms)
        self.assertEqual(code, self.code)
        self.assertFalse(f["ecrf_troponin"])
        forms[1] += " Troponin"
        self.assertTrue(m.form_evidence(forms)[1]["ecrf_troponin"])

    def test_repeated_rows_are_not_patients(self):
        line = "mRNA- F 77 Chest pain 1 11\n"
        records = m.response_rows(line * 2 + "Placebo M 77 Myocardial 2 28")
        self.assertEqual(records[(m.ARMS[0], "Chest pain", 1, 11)], 2)
        self.assertEqual(records[(m.ARMS[1], self.term, 2, 28)], 1)
        self.assertEqual(sum(records.values()), 3)

    def test_no_sensitive_keys_in_counts(self):
        row = {key: False for key in m.narrative_counts({})}
        row.update(
            verified=True,
            assessment="NOT RELATED",
            reason=None,
            notes="sensitive",
            pages=[1, 4],
        )
        summary = m.narrative_counts({self.code: row})
        self.assertEqual(summary["matched"], 1)
        self.assertEqual(summary["explicit_reason"], 0)
        self.assertTrue(all(type(v) is int for v in summary.values()))
        self.assertNotIn(self.code, summary)
        self.assertNotIn("pages", summary)
        self.assertNotIn("notes", summary)
