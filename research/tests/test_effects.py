"""Crude estimates, model choice and exclusion boundaries.

Reference numbers below were checked independently with statsmodels 0.14.6
effectsize_2proportions and combine_effects(method_re="dl"). Use log RR or
multiply differences by 1,000 and their variances by 1,000,000. For negative
moment estimates of tau² compare with the common-effect result at tau² = 0.
"""

import json
import unittest

from lens import build
from lens.effects import summarize


def trial(key, a, n, b, m):
    return dict(id=key, treatment_events=a, treatment_n=n, control_events=b, control_n=m)


MIXED = [trial("a", 15, 50, 5, 50), trial("b", 10, 100, 30, 100), trial("c", 30, 300, 30, 300)]


class EffectsTests(unittest.TestCase):
    def assert_fields(self, actual, **expected):
        for key, value in expected.items():
            self.assertAlmostEqual(actual[key], value, places=9, msg=key)

    def test_benchmark_uses_observed_counts_instead_of_published_models(self):
        results = json.loads(build.DATA.read_text(encoding="utf-8"))["results"]
        rows = [r for r in results if r["id"] in {"recovery-final", "orchid-final"}]
        ratios = summarize(rows, "rr", "common")
        self.assertEqual(ratios, summarize(rows, "rr", "random"))
        self.assertEqual(ratios["skipped"], [])
        by_id = {r["id"]: r for r in ratios["effects"]}
        self.assert_fields(
            by_id["recovery-final"],
            estimate=1.077088688685,
            low=0.973098266154,
            high=1.192192077250,
            se=0.051802968021,
            weight=96.388075203237,
        )
        self.assert_fields(
            by_id["orchid-final"],
            estimate=0.979253112033,
            low=0.579572463035,
            high=1.654558693844,
            se=0.267606678301,
            weight=3.611924796763,
        )
        self.assert_fields(
            ratios["pooled"],
            estimate=1.073390381250,
            low=0.971553210899,
            high=1.185902015079,
            se=0.050858822030,
            q=0.122052995666,
            df=1,
            i2=0,
            tau2=0,
        )
        differences = summarize(rows, "rd", "common")
        self.assertEqual(differences, summarize(rows, "rd", "random"))
        self.assert_fields(
            differences["pooled"],
            estimate=15.198994096208,
            low=-8.824018892876,
            high=39.222007085291,
            se=12.256864502906,
            q=0.475211892574,
            df=1,
            i2=0,
            tau2=0,
        )

    def test_ratio_model_changes_precision_and_weights(self):
        common = summarize(MIXED, "rr", "common")
        random = summarize(MIXED, "rr", "random")
        for result in (common, random):
            self.assert_fields(
                result["pooled"], df=2, q=15.188701965867, i2=86.832317834042, tau2=0.759815774367
            )
            self.assertAlmostEqual(sum(e["weight"] for e in result["effects"]), 100)
            self.assert_fields(result["effects"][0], estimate=3, se=0.476095228570)
        self.assert_fields(
            common["pooled"],
            estimate=0.850364381131,
            low=0.594214266056,
            high=1.216934062349,
            se=0.182873242851,
        )
        self.assert_fields(
            random["pooled"],
            estimate=0.958119785956,
            low=0.329870027936,
            high=2.782894614539,
            se=0.544027387216,
        )
        self.assert_fields(common["effects"][0], weight=14.754098360656)
        self.assert_fields(random["effects"][0], weight=30.002135439050)

    def test_difference_model_keeps_per_thousand_scale(self):
        common = summarize(MIXED, "rd", "common")
        random = summarize(MIXED, "rd", "random")
        for result in (common, random):
            self.assert_fields(
                result["pooled"], df=2, q=19.487179487179, i2=89.736842105263, tau2=21312.5
            )
            self.assert_fields(
                result["effects"][0],
                estimate=200,
                low=48.181842574201,
                high=351.818157425799,
                se=77.459666924148,
            )
        self.assert_fields(
            common["pooled"],
            estimate=-15.384615384615,
            low=-57.491396241937,
            high=26.722165472706,
            se=21.483446221183,
        )
        self.assert_fields(
            random["pooled"],
            estimate=-7.323419249303,
            low=-183.774755237354,
            high=169.127916738749,
            se=90.027846113437,
        )

    def test_no_pool_for_empty_or_one_study(self):
        for metric in ("rr", "rd"):
            self.assertEqual(
                summarize([], metric, "common"), {"effects": [], "skipped": [], "pooled": None}
            )
            one = summarize([MIXED[0], trial("absent", None, 2, None, 4)], metric, "random")
            self.assertIsNone(one["pooled"])
            self.assertEqual(len(one["effects"]), 1)
            self.assertEqual(one["effects"][0]["weight"], 100)
            self.assertEqual(one["skipped"][0]["id"], "absent")

    def test_unknown_counts_and_degenerate_arms_are_explicitly_skipped(self):
        rows = [
            trial("one-zero", 0, 100, 10, 100),
            trial("two-zero", 0, 100, 0, 100),
            trial("all", 4, 10, 10, 10),
            trial("bad-n", 4, 0, 3, 10),
            trial("out-of-range", 10, 11, 12, 10),
            trial("negative", -1, 3, 2, 4),
            trial("flag", True, 2, 1, 3),
            trial("string", 3, 4, "1", 2),
            trial("float", 2, 5.0, 2, 5),
            trial("overflow", 1, 2**53, 1, 2),
            {"id": "missing"},
        ]
        for metric in ("rr", "rd"):
            mixed = summarize(rows + MIXED, metric, "random")
            self.assertEqual([r["id"] for r in mixed["skipped"]], [r["id"] for r in rows])
            self.assertTrue(all(r["reason"] for r in mixed["skipped"]))
            self.assertEqual(mixed["pooled"], summarize(MIXED, metric, "random")["pooled"])

    def test_identical_effects_handle_zero_q(self):
        rows = [trial("one", 4, 20, 2, 10), trial("two", 3, 12, 6, 24)]
        for metric, null in [("rr", 1), ("rd", 0)]:
            pooled = summarize(rows, metric, "random")["pooled"]
            self.assert_fields(pooled, q=0, i2=0, tau2=0, estimate=null)

    def test_direction_and_order_invariance(self):
        reversed_arms = [
            trial(
                r["id"],
                r["control_events"],
                r["control_n"],
                r["treatment_events"],
                r["treatment_n"],
            )
            for r in MIXED
        ]
        for metric in ("rr", "rd"):
            for model in ("common", "random"):
                original = summarize(MIXED, metric, model)["pooled"]
                self.assertEqual(original, summarize(MIXED[::-1], metric, model)["pooled"])
                flipped = summarize(reversed_arms, metric, model)["pooled"]
                for key in ("q", "i2", "tau2", "se"):
                    self.assertAlmostEqual(original[key], flipped[key])
                for a, b in [("estimate", "estimate"), ("high", "low"), ("low", "high")]:
                    expected = 1 / original[a] if metric == "rr" else -original[a]
                    self.assertAlmostEqual(expected, flipped[b])

    def test_invalid_models_and_ambiguous_study_ids_fail_closed(self):
        for metric, model in [("rate_ratio", "common"), ("rr", "other")]:
            with self.assertRaises(ValueError):
                summarize(MIXED, metric, model)
        for rows in [[{}], [{"id": " "}], [{"id": 1}], [None], MIXED + [MIXED[0]]]:
            with self.assertRaises(ValueError):
                summarize(rows, "rr", "common")
