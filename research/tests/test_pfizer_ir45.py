"""Verify dose boundaries, table extraction and public Pfizer audit results."""

import json
from unittest import TestCase

import pandas as pd

from scripts import pfizer_ir45 as ir


class PfizerIR45(TestCase):
    def test_overlap_resets_at_the_most_recent_dose(self):
        rows = pd.DataFrame(
            {
                "when": [0, 1, 18, 19, 28, 29, 46, 47, 50],
                "VAX101DT": 1,
                "VAX102DT": 19,
                "BDCSRDT": 48,
            }
        )
        got = ir.intervals(rows)
        self.assertEqual(got.day.tolist(), [-1, 0, 17, 0, 9, 10, 27, 28, 31])
        self.assertEqual(
            got.eligible.tolist(),
            [False, True, True, True, True, True, True, False, False],
        )
        self.assertEqual(got.dose.tolist(), [1, 1, 1, 2, 2, 2, 2, 2, 2])
        rows["VAX102DT"] = float("nan")
        self.assertEqual(int(ir.intervals(rows).eligible.sum()), 4)
        rows["BDCSRDT"] = 12
        self.assertEqual(int(ir.intervals(rows).eligible.sum()), 1)

    def test_pt_rows_include_repeated_reports_only_under_exact_labels(self):
        frame = pd.DataFrame(
            {
                "AEDECOD": [
                    "Chest pain",
                    "Chest pain",
                    "Acute myocardial infarction",
                    "Non-cardiac chest pain",
                ],
                "dose": [1, 2, 2, 1],
                "vac": [True, True, False, False],
                ir.KEY: ["a", "a", "b", "c"],
            }
        )
        grouped = ir.by_term(frame)
        self.assertEqual(
            grouped[0], {"term": "Chest pain", "dose1": [1, 0], "dose2": [1, 0]}
        )
        self.assertEqual(grouped[2]["dose2"], [0, 0])

    def test_both_printed_formats(self):
        p = "Chest pain 7 (0.1) (0.0, 0.1) 3 (0.0) (0.0, 0.1)"
        r = "Chest pain 7 0.1 (0.0, 0.1) 3 0.0 (0.0, 0.1)"
        for row in [p, r]:
            self.assertEqual(ir.printed_counts(row, "Chest pain"), [7, 3])
        with self.assertRaises(ValueError):
            ir.printed_counts(p + "\n" + r, "Chest pain")

    def test_sponsor_record_alignment(self):
        report = json.loads((ir.ROOT / "pfizer_ir45.json").read_text())
        self.assertEqual(report["dose1"], [11, 9])
        self.assertEqual(report["dose2"], [7, 7])
        self.assertEqual(report["people"], [17, 16])
        self.assertEqual(report["events"], [18, 16])
        self.assertEqual(report["dose1_calendar"], [15, 10])
        self.assertEqual(report["overlap_after_dose2"], [4, 1])
        self.assertEqual(report["adae_matches"], 34)
        for dose in ["dose1", "dose2"]:
            self.assertEqual(report["listing"][dose], report[dose])
        self.assertEqual(report["listing"]["missing"], 0)
        self.assertEqual(report["listing"]["ambiguous"], 0)
        self.assertEqual(report["correspondence"]["three_terms"], 0)
        self.assertEqual(report["correspondence"]["pdfs"], 169)
        self.assertEqual(report["s38"]["table_t_related_serious"]["2"], 5)
        self.assertEqual(report["s38"]["table_u_deaths"]["2"], 32)
        self.assertEqual(report["tables"]["month1"]["printed_cells_matched"], 8)
        self.assertEqual(report["tables"]["blind"]["printed_cells_matched"], 8)
        self.assertEqual(
            report["tables"]["month1"]["people_by_term"]["Chest discomfort"], [5, 4]
        )
        for token in ["SUBJID", "AESEQ", "/private/", "/Users/", "C4591001-"]:
            self.assertNotIn(token, json.dumps(report))
