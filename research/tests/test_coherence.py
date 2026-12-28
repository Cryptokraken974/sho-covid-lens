"""Known arithmetic contradictions and benign differences in printed precision."""

import unittest
from decimal import Decimal as D
from lens import coherence


def table(name, mean="50.0", sd="10.0", count="39", n=100):
    return dict(
        label=name,
        caption="Data are mean (SD) or n (%).",
        rows=[
            ["Measure", "A (N=100)", f"B (N={n})"],
            ["Age", f"{mean} ({sd})", "50·0 (10·0)"],
            ["History", "23 (23%)", f"{count} ({count}%)"],
        ],
    )


def check(*tables):
    return coherence.scan([dict(id="13", revision=1, tables=tables)])


class CoherenceTests(unittest.TestCase):
    def test_rounding_envelopes(self):
        for m in ("49.9", "50.0", "50.1"):
            with self.subTest(mean=m):
                report = check(table("1"), table("2", m))
                self.assertEqual(report["checked"], 3)
                self.assertEqual(report["findings"], [])

    def test_pooled_variance_includes_spread_between_means(self):
        means, sd = coherence.pooled([(2, (D(k), D(k)), (D(0), D(0))) for k in (0, 10)])
        self.assertEqual(means, (D(5), D(5)))
        self.assertEqual(sd[0], D(5))
        self.assertAlmostEqual(float(sd[1]), 5.773502691896258)

    def test_disjoint_intervals_and_unequal_sums(self):
        for change, expected in (
            (dict(mean="51.0"), "partition-mean"),
            (dict(sd="12.0"), "partition-sd"),
            (dict(count="50"), "partition-count"),
        ):
            with self.subTest(change=change):
                report = check(table("First"), table("Second", **change))
                self.assertEqual([x["rule"] for x in report["findings"]], [expected])
                f = report["findings"][0]
                self.assertEqual(f["state"], "review")
                self.assertIn("A (N=100)", [e["text"] for e in f["evidence"]])
                self.assertTrue(any("Second" in e["locator"] for e in f["evidence"]))

    def test_distinct_samples_single_label_and_estimates_skipped(self):
        other = table("2", count="45")
        self.assertEqual(check(table("1", n=90), other)["checked"], 0)
        first = table("1")
        first["rows"][1][0] = "Other ages"
        self.assertEqual(check(first, other)["checked"], 0)
        other["caption"] = "Adjusted mean (SD)"
        self.assertEqual(check(table("1"), other)["checked"], 0)

    def test_mean_of_integer_observations(self):
        t = dict(
            label="A",
            caption="Mean ± SD",
            rows=[["Item", "Active (n=7)"], ["Number of visits", "3.13 ± 1.07"]],
        )
        self.assertEqual(check(t)["findings"][0]["rule"], "integer-mean")
        t["rows"][1][1] = "3.14 ± 1.07"
        self.assertEqual(check(t)["findings"], [])
        t["rows"][1] = ["Age", "3.13 ± 1.07"]
        self.assertEqual(check(t)["checked"], 0)
        self.assertTrue(coherence.possible_total(4, "0.2"))
        self.assertTrue(coherence.possible_total(4, "0.3"))

    def test_skipped_layout_is_visible(self):
        self.assertTrue(
            check(*[dict(label="A", caption="", rows=[]) for _ in range(61)])["limited"]
        )
