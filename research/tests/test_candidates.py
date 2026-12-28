"""Small synthetic grids for count/percentage evidence extraction."""

import unittest

from lens.candidates import candidates


def scan(*rows, caption=""):
    return list(candidates({"rows": rows, "caption": caption}))


class CandidateTests(unittest.TestCase):
    def test_denominator_in_the_cell_precedes_the_group_size(self):
        (item,) = scan(
            ["Measure", "Group (N=200)"],
            ["Follow-up", "37/100 (37.00%) [†]"],
        )
        self.assertEqual(
            item,
            {
                "row": 2,
                "column": 2,
                "row_label": "Follow-up",
                "column_label": "Group (N=200)",
                "numerator": 37,
                "denominator": 100,
                "reported": "37.00",
                "basis": "inline",
                "context": [],
                "reason": "",
            },
        )

    def test_section_markers_and_exact_column_alignment(self):
        items = scan(
            ["Characteristic", "Group A (N=100)", "Group B (N = 50)"],
            ["Sex — no. (%)", "", ""],
            ["Female", "44 (44.0)", "22 (44.0)"],
            ["Male", "", "28 (56.0)"],
        )
        self.assertEqual(
            [(i["row"], i["column"], i["denominator"]) for i in items],
            [(3, 2, 100), (3, 3, 50), (4, 3, 50)],
        )
        for item in items:
            self.assertEqual(item["basis"], "column")
            self.assertEqual(item["context"], [[2, 1], [1, item["column"]]])
            self.assertEqual(item["reason"], "")

    def test_merged_percentage_header_and_other_statistics(self):
        a, b = scan(
            ["Outcome", "A (N=40)", "B (N=50)", "95% CI"],
            ["", "no./total no. (%)", "", ""],
            ["Primary", "12/30 (40)", "25/50 (50)", "1.3 (1.1–1.5)"],
        )
        self.assertEqual(a["denominator"], 30)
        self.assertEqual(b["context"], [[2, 2]])
        self.assertEqual(b["reported"], "50")
        self.assertFalse(a["reason"] or b["reason"])

    def test_locales_and_spans(self):
        (item,) = scan(
            ["", "", "Group (n=20\u202f000)"],
            ["", "Symptom", "1,200 (6·00%)"],
        )
        self.assertEqual(item["row_label"], "Symptom")
        self.assertEqual(item["context"], [[1, 3]])
        self.assertEqual(
            (item["numerator"], item["denominator"], item["reported"]), (1200, 20000, "6.00")
        )
        self.assertEqual(item["reason"], "")

    def test_percentage_units_do_not_jump_columns_or_sections(self):
        items = scan(
            ["", "Proportion", "Other"],
            ["", "n (%)", "Measurements"],
            ["Arm (N=40)", "11 (27.5)", "12 (4)"],
        )
        self.assertEqual(items[0]["reason"], "")
        self.assertEqual(items[0]["basis"], "row")
        self.assertEqual(items[0]["context"], [[2, 2], [3, 1]])
        self.assertTrue(items[1]["reason"])
        a, b = scan(
            ["Variable", "A (N=80)"],
            ["Attribute — no. (%)", ""],
            ["First", "12 (15)"],
            ["Other measures", ""],
            ["Second", "12 (15)"],
        )
        self.assertFalse(a["reason"])
        self.assertTrue(b["reason"])

    def test_adjacent_percentages_and_p_values(self):
        items = scan(
            ["", "Day 1", "", "", "Day 2", "", ""],
            ["", "Count/total", "%", "P", "Count/total", "%", "P"],
            ["Arm A (N=50)", "4/40", "10.0", "0.01", "5/25", "20.0", "0.5"],
        )
        self.assertEqual(
            [(i["column"], i["numerator"], i["denominator"], i["reported"]) for i in items],
            [(3, 4, 40, "10.0"), (6, 5, 25, "20.0")],
        )
        self.assertEqual(items[1]["basis"], "adjacent")
        self.assertIn("Day 2", items[1]["column_label"])
        self.assertEqual(items[1]["context"], [[3, 5], [2, 6]])
        self.assertFalse(any(i["reason"] for i in items))
        (orphan,) = scan(["", "Count/total", "P value"], ["Arm A", "0/40", "0.02"])
        self.assertIsNone(orphan["reported"])
        self.assertTrue(orphan["reason"])

    def test_only_header_or_row_denominators(self):
        for text in (
            "Group",
            "n=1.5",
            "n=3–6",
            "N=25/50",
            "N=10 00",
            "N=25 or N=30",
            "N=10,000,000,000,000",
        ):
            with self.subTest(text=text):
                (item,) = scan(["", text], ["Measure", "5 (20%)"])
                self.assertEqual(item["basis"], "unknown")
                self.assertIsNone(item["denominator"])
                self.assertTrue(item["reason"])
        (item,) = scan(["", "Group (N=100)"], ["Subset (N=50)", "5 (10%)"])
        self.assertIsNone(item["denominator"])
        self.assertEqual(set(map(tuple, item["context"])), {(1, 2), (2, 1)})

    def test_other_measures_and_models(self):
        self.assertEqual(
            scan(
                ["Variable", "Group (N=25)"],
                ["Mean (SD)", "40 (16)"],
                ["Median (IQR)", "4 (1–7)"],
                ["Reported quantity", "5.5 (22.0)"],
                ["p value", "<0·05"],
            ),
            [],
        )
        for label in ("Adjusted rate", "Weighted estimate", "Kaplan–Meier survival", "Mean ± SD"):
            with self.subTest(label=label):
                (item,) = scan([label, "5/20 (25%)"])
                self.assertTrue(item["reason"])
        (item,) = scan(["Cases", "5/20 (25%)"], caption="Percentages are age-adjusted.")
        self.assertTrue(item["reason"])
        (item,) = scan(["Cases", "5/20 (25%)"], caption="Unadjusted count and percentage.")
        self.assertFalse(item["reason"])

    def test_unsafe_inputs_are_not_reinterpreted_as_other_values(self):
        for value in (
            "1" * 10000 + "/2 (50%)",
            "7 / 100 (7.1234567%)",
            "0.2/3 (6.7%)",
            "1,2/4 (30%)",
            "2/4 (50,1%)",
            "2/4 (50%) and 1/5 (20%)",
            "2/4 (50%)" + " " * 2048 + "1/5 (20%)",
        ):
            with self.subTest(value=value[:32]):
                self.assertEqual(scan(["Measure", value]), [])

    def test_missing_units_and_denominators_are_not_invented(self):
        items = scan(["A", "3/10 (30.0)"], ["B", "5 (50%)"], ["C", "2/10"])
        self.assertEqual(len(items), 3)
        self.assertTrue(all(i["reason"] for i in items))
        self.assertIsNone(items[1]["denominator"])
        self.assertIsNone(items[2]["reported"])

    def test_subgroups_and_repeated_headers_do_not_inherit_the_wrong_base(self):
        a, b, c = scan(
            ["", "Group (N=60)"],
            ["Initial", "6 (10%)"],
            ["Respondents (N=30)", ""],
            ["Follow-up", "3 (10%)"],
            ["", "Another group (N=80)"],
            ["Initial", "8 (10%)"],
        )
        self.assertEqual(a["denominator"], 60)
        self.assertIsNone(b["denominator"])
        self.assertTrue(b["reason"])
        self.assertIn([3, 1], b["context"])
        self.assertEqual(c["denominator"], 80)
        self.assertEqual(c["context"], [[5, 2]])

    def test_another_arm_is_not_a_fraction_percentage(self):
        (item,) = scan(["", "First arm", "Second arm"], ["Cases", "1/20", "25%"])
        self.assertTrue(item["reason"])
        self.assertIsNone(item["reported"])
        (item,) = scan(["Cases", "1/20", "5%"])
        self.assertEqual(item["reported"], "5")
        self.assertEqual(item["context"], [[1, 2]])
        self.assertFalse(item["reason"])

    def test_shared_column_convention_and_model_cautions(self):
        (item,) = scan(["Characteristics, n (%)", "Group (N=20)"], ["Cases", "6 (30)"])
        self.assertFalse(item["reason"])
        self.assertIn([1, 1], item["context"])
        for header in (
            [["Weighted outcomes", "Group (N=20)"]],
            [["Adjusted estimates", ""], ["Outcome", "Group (N=20)"]],
        ):
            (item,) = scan(*header, ["Cases", "6 (30%)"])
            self.assertTrue(item["reason"])

    def test_first_value_is_not_a_label_for_the_second(self):
        a, b = scan(["1/5 (20%)", "2/5 (40%)"])
        self.assertEqual(a["row_label"], b["row_label"])
        self.assertEqual(b["row_label"], "Row 1")

    def test_save_numerical_anomalies_for_the_replay_step(self):
        items = scan(["A", "5/2 (250%)"], ["B", "0/0 (0%)"], ["C", "1/100 (20%)"])
        self.assertEqual([i["denominator"] for i in items], [2, 0, 100])
        self.assertFalse(any(i["reason"] for i in items))
