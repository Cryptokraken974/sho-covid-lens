"""Synthetic source tables for the offline overlap and disagreement screen."""

from unittest import TestCase
from unittest.mock import patch

from lens import table_reuse


def table(rows=None, index=1, caption=""):
    if rows is None:
        rows = [
            ["Outcome", "Treated (N=100)", "Control (N=101)"],
            ["Hospitalization", "13", "18"],
            ["Fever", "61", "77"],
            ["Lost to follow up", "12", "9"],
        ]
    return dict(
        locator=f"table-wrap[{index}] #t{index}", caption=caption, label=f"Table {index}", rows=rows
    )


def paper(pmid, *tables, **attrs):
    return dict(id=str(pmid), revision=3, tables=list(tables or [table()]), **attrs)


def first(*items):
    result = table_reuse.scan(items)
    assert not result["limited"] and len(result["findings"]) == 1
    return result["findings"][0]


class TableReuseTests(TestCase):
    def test_exact_cross_publication_matching_and_evidence(self):
        left = paper(300)
        right = paper(500)
        rows = right["tables"][0]["rows"]
        rows[0][2] = "Placebo (N=101)"
        rows[2][1] = "61.00 [a]"
        rows[3][0] = "Readmission"
        rows.insert(1, ["A subgroup"])
        hit = first(left, right)
        self.assertEqual(hit["rule"], "table-reuse")
        self.assertEqual(hit["state"], "review")
        self.assertIn("labels differ", hit["summary"])
        self.assertEqual(len(hit["evidence"]), 12)
        self.assertEqual(
            hit["evidence"][8],
            dict(
                id="500",
                revision=3,
                locator="table-wrap[1] #t1 · R4 C2 · Fever · Treated (N=100)",
                text="61.00 [a]",
            ),
        )
        self.assertEqual(hit["evidence"][2]["text"], "61")
        self.assertIn("Readmission", hit["evidence"][-1]["locator"])

    def test_declared_links_provide_context_without_clearing_differences(self):
        left = paper(300, trials=["NCT06123456"], doi="10.1234/abC")
        attributed = [
            (paper(400, trials=["NCT06123456"]), "NCT06123456"),
            (paper(400, doi="10.1234/abc"), "DOI"),
            (paper(400, related=[dict(id="300", relation="UpdateOf")]), "UpdateOf"),
            (paper(400, table(caption="Reproduced from an earlier analysis.")), "caption"),
        ]
        for right, context in attributed:
            with self.subTest(context=context):
                hit = first(left, right)
                self.assertEqual(hit["state"], "context")
                self.assertIn(context, hit["detail"])
                right["tables"][0]["rows"][1][1] = "17"
                conflict = first(left, right)
                self.assertEqual(conflict["state"], "review")
                self.assertEqual(conflict["rule"], "table-conflict")
                self.assertIn(context, conflict["detail"])
        self.assertEqual(
            first(left, paper(400, table(caption="Not adapted from another paper.")))["state"],
            "review",
        )

    def test_differing_n_requires_aligned_explicit_headers(self):
        left = paper(300, trials=["NCT06123456"])
        right = paper(301, trials=["NCT06123456"])
        rows = right["tables"][0]["rows"]
        rows[0][2] = "Control (N=103)"
        hit = first(left, right)
        self.assertEqual(hit["rule"], "table-conflict")
        self.assertEqual(hit["state"], "review")
        self.assertIn("101 and N = 103", hit["summary"])
        for header in ["Control (N=103) (N=101)", "Control (N=10.4)", "x" * 130 + " (N=10009876)"]:
            rows[0][2] = header
            self.assertEqual(first(left, right)["rule"], "table-reuse")

    def test_five_matches_need_a_comparable_changed_cell(self):
        for row in range(1, 4):
            for col in range(1, 3):
                with self.subTest(row=row, col=col):
                    right = paper(301)
                    rows = right["tables"][0]["rows"]
                    rows[row][col] = "33"
                    self.assertEqual(first(paper(300), right)["rule"], "table-conflict")
                    rows[row][0] = "Another endpoint"
                    self.assertEqual(table_reuse.scan([paper(300), right])["findings"], [])
                    rows[row][0] = table()["rows"][row][0]
                    rows[row][3 - col] = "59"
                    self.assertEqual(table_reuse.scan([paper(300), right])["findings"], [])

    def test_within_one_table_and_within_one_report(self):
        rows = [["Measure", "Active", "Placebo"]] + [
            [f"Measure {i}", str(v), str(v)] for i, v in enumerate([21, 45, 33, 12, 16, 5])
        ]
        source = paper(300, table(rows))
        hit = first(source)
        self.assertEqual(hit["state"], "review")
        self.assertEqual(hit["evidence"][0]["id"], hit["evidence"][-1]["id"])
        self.assertIn("Active", hit["evidence"][0]["locator"])
        self.assertIn("Placebo", hit["evidence"][-1]["locator"])
        self.assertEqual(first(paper(300, table(), table(index=2)))["state"], "context")

    def test_sliding_windows_merge_but_retain_a_conflict(self):
        source = paper(300)
        other = paper(301)
        for doc in [source, other]:
            doc["tables"][0]["rows"] += [["Ventilation", "29", "22"], ["Discharge", "94", "69"]]
        self.assertEqual(first(source, other)["rule"], "table-reuse")
        other["tables"][0]["rows"][-1][1] = "59"
        hit = first(source, other)
        self.assertEqual(hit["rule"], "table-conflict")
        self.assertEqual(hit["evidence"][-2]["text"], "59")

    def test_normalization_retains_cell_structure_and_signs(self):
        row = ["1,301", "22/31 (71.0%)", "−43.01", "5·8%", "63 ± 9.0", "33 (5)"]
        other = ["1301", "22 / 31 (71%)", "-43.01", "5.80%", "63±9", "33 (5)"]
        self.assertEqual(
            first(paper(300, table([row])), paper(301, table([other])))["state"], "review"
        )
        for idx, replacement in [(2, "43.01"), (3, "5.80"), (4, "63 (9)"), (1, "22 / 32 (71%)")]:
            altered = other.copy()
            altered[idx] = replacement
            self.assertEqual(
                table_reuse.scan([paper(300, table([row])), paper(301, table([altered]))])[
                    "findings"
                ],
                [],
            )

    def test_common_and_inadequate_block_values_are_ignored(self):
        for values in [
            ["0", "1", "0", "0", "1", "0"],
            ["1", "2", "3", "7", "4", "8"],
            ["10", "20", "30", "40", "50", "60"],
            ["2001", "2006", "2003", "2000", "2021", "2024"],
            ["15", "26", "34", "56", "78"],
            ["15", "26", "34", "56", "78", ""],
            ["15", "26", "34", "56", "78", "1e90"],
        ]:
            with self.subTest(values=values):
                self.assertEqual(
                    table_reuse.scan([paper(300, table([values])), paper(301, table([values]))]),
                    dict(checked=0, limited=False, findings=[]),
                )
        ids = [["Patient ID"], ["17"], ["28"], ["39"], ["41"], ["50"], ["65"]]
        self.assertEqual(
            table_reuse.scan([paper(300, table(ids)), paper(301, table(ids))])["findings"], []
        )

    def test_counts_only_comparable_pairs_and_unique_versions(self):
        left = paper(300)
        right = paper(301)
        right["tables"][0]["rows"][1][1:] = ["94", "63"]
        unmatched = dict(checked=1, limited=False, findings=[])
        self.assertEqual(table_reuse.scan([left, left, right]), unmatched)
        self.assertEqual(table_reuse.scan([left]), dict(checked=0, limited=False, findings=[]))

    def test_limits_are_reported(self):
        for budget in [
            "_MAX_TABLES",
            "_MAX_CELLS",
            "_MAX_WINDOWS",
            "_MAX_COMPARISONS",
            "_MAX_FINDINGS",
            "_MAX_BUCKET",
        ]:
            with self.subTest(budget=budget), patch.object(table_reuse, budget, 0):
                self.assertTrue(table_reuse.scan([paper(300), paper(301)])["limited"])

    def test_short_timed_control_sequences_are_context_only(self):
        def result_table(index, control, header="Day 12"):
            return table(
                [
                    ["", "Day 3", "", "", "Day 5", "", "", "Day 7", "", "", header],
                    [
                        "",
                        "Recovered n/N",
                        "%",
                        "p",
                        "Recovered n/N",
                        "%",
                        "p",
                        "Recovered n/N",
                        "%",
                        "p",
                        "Recovered n/N",
                    ],
                    [control, "2/24", "8.3", "", "7/24", "29.2", "", "8/24", "33.3", "", "13/24"],
                ],
                index=index,
            )

        a = result_table(1, "Control arm (N=24)")
        b = result_table(2, "Control arm")
        b["rows"][-1][3] = "0.02"
        result = table_reuse.scan([paper(300, a, b)])
        self.assertEqual(result["checked"], 1)
        self.assertEqual(len(result["findings"]), 1)
        match = result["findings"][0]
        self.assertEqual(match["state"], "context")
        self.assertEqual(match["title"], "Repeated control series")
        self.assertEqual(
            [e["text"] for e in match["evidence"]], ["2/24", "7/24", "8/24", "13/24"] * 2
        )
        self.assertIn("Day 7", match["evidence"][2]["locator"])
        self.assertIn("R3 C8", match["evidence"][2]["locator"])
        for alternative in [
            result_table(2, "Control arm", "Day 13"),
            result_table(2, "Control arm", "Day 7"),
            result_table(2, "Treatment arm"),
            result_table(2, "Control arm (N=35)"),
        ]:
            self.assertEqual(table_reuse.scan([paper(300, a, alternative)])["findings"], [])
        self.assertEqual(table_reuse.scan([paper(300, a), paper(301, b)])["findings"], [])
        b["rows"][-1][1] = "1/24"
        self.assertEqual(table_reuse.scan([paper(300, a, b)])["findings"], [])

    def test_format_change_alone_cannot_trigger_disagreement(self):
        a, b = table(), table()
        a["rows"][1][1] = "0.13"
        b["rows"][1][1] = "13%"
        self.assertEqual(table_reuse.scan([paper(300, a), paper(301, b)])["findings"], [])

    def test_later_group_heading_resets_column_size(self):
        a, b = table(), table()
        a["rows"] = [
            ["Outcome", "Treated (N=456)", "Control (N=789)"],
            ["Enrollment", "450", "790"],
            *a["rows"],
        ]
        self.assertEqual(first(paper(300, a), paper(301, b))["rule"], "table-reuse")
