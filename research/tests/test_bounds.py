"""Small synthetic fixtures for the limits of table consistency checks."""

import unittest

from lens.bounds import checks


def check(header, cell):
    table = {"rows": [["Outcome", header], ["Example", cell]]}
    return next(checks(table))


class BoundsTests(unittest.TestCase):
    def test_p_value_addresses_and_footnotes(self):
        rows = [
            ["", "Day 1", "", "Day 2", ""],
            ["Group", "n", "P-value [†]", "n", "Adjusted P value"],
            ["Control", "18", "<0·0001 [*]", "13", "P = .85^(a)"],
            ["Treatment", "20", "", "20", ""],
        ]
        first, second = checks({"rows": rows})
        self.assertEqual((first["row"], first["column"], first["context"]), (3, 3, [[2, 3]]))
        self.assertEqual(first["row_label"], "Control")
        self.assertEqual(first["column_label"], "P-value [†]")
        self.assertEqual(first["rule"], "p_value")
        self.assertEqual(first["reported"], "<0.0001")
        self.assertEqual(first["state"], "matched")
        self.assertEqual(second["reported"], "P = .85")
        self.assertEqual(second["context"], [[2, 5]])

    def test_p_value_boundaries(self):
        states = {
            "matched": ["1.00", "<.001", "0.5", "≥ 1", "<=1", ">0", "p=1e-10"],
            "review": ["−0.01", "1.01", "P > 1", "<0.000", ">=1.1", "≤ -0.01"],
            "unassessed": ["0", "0.000", "≤0", ">-0.1", "<2", "NS", "0,05", "1.9 × 10^(-4)"],
        }
        for state, values in states.items():
            for value in values:
                with self.subTest(value=value):
                    result = check("P value", value)
                    self.assertEqual(state, result["state"])
                    self.assertTrue(result["reason"])
        self.assertIn("rounding", check("P", "0")["reason"])

    def test_confidence_intervals_keep_precision_and_order(self):
        result = check("Rate or Risk Ratio (95% CI)", "1.09 (0.97–1.23) [*]")
        self.assertEqual(result["rule"], "interval")
        self.assertEqual(result["computed"], "0.97 ≤ 1.09 ≤ 1.23")
        self.assertEqual(result["state"], "matched")
        for value in ("−1.0 [−2.0 to −1.0]", "0.2 (0.2,0.3)", "0 (−1-1)", "5 [5, 6]"):
            with self.subTest(value=value):
                self.assertEqual(
                    check("Difference (95% confidence interval)", value)["state"], "matched"
                )
        low = check("OR (95% CI)", "0.49 (0.50–1.00)")
        self.assertEqual(low["state"], "review")
        self.assertEqual(low["computed"], "0.50 > 0.49 ≤ 1.00")
        high = check("OR (95% CI)", "5.2 (1–3)")
        self.assertEqual(high["state"], "review")
        self.assertEqual(high["computed"], "1 ≤ 5.2 > 3")
        reversed_limits = check("Estimate [95% CI]", "5 (7–1)")
        self.assertEqual(reversed_limits["state"], "review")
        self.assertIn("order", reversed_limits["reason"])

    def test_ambiguity_and_missing_values(self):
        for value in ("1–2", "1.3 (1,000)", "1 (1–2]", "2 (1–3) or 3 (2–4)", "0" * 1000):
            with self.subTest(value=value):
                result = check("95% CI", value)
                self.assertEqual(result["state"], "unassessed")
                self.assertIsNone(result["computed"])
        missing = check("P Value", "—")
        self.assertEqual(missing["state"], "unassessed")
        self.assertIsNone(missing["reported"])
        self.assertEqual(list(checks({"rows": [["", "P"], ["Label"], ["A", ""]]})), [])

    def test_never_infer_rule_from_numbers_or_text_mentions(self):
        rows = [
            ["Outcome", "Median (IQR)", "Mean (SD)", "P score"],
            ["A", "0.4 (0.1–0.9)", "8 (1)", ".2"],
            ["B", "1.0 (95% CI 0.2–2.0)", "2 (4)", ".7"],
            ["C", "1.0 (0.2–2.0)", "2 (4)", ".7"],
        ]
        self.assertEqual(list(checks({"rows": rows})), [])
        horizontal = [["Group", "A", "B"], ["P value", ".05", ".2"], ["12", "23", "42"]]
        self.assertEqual(list(checks({"rows": horizontal})), [])
