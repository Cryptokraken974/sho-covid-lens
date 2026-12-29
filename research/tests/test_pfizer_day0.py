"""Synthetic edge cases and fixed-release checks for Pfizer day-zero aggregates."""

import json
from unittest import TestCase

import pandas as pd
from scripts import pfizer_day0 as audit


class Dates(TestCase):
    def test_calendar_boundaries(self):
        day = pd.Timestamp("2020-02-29")
        d = int((day - pd.Timestamp("1960-01-01")).days)
        a = pd.DataFrame(
            {
                "vac": [True, False, True, False, True],
                "VAX101DT": [d] * 5,
                "VAX101TM": [36000] * 5,
                "STCSRDT": [d + 50] * 5,
                "BDCSRDT": [d + 20, d + 1, d + 20, d + 15, d],
                "DTHDT": [d + 4, d + 1, None, None, None],
            },
            index=pd.Index(list("abcde"), name="USUBJID"),
        )
        # Person a has both an earlier onset time and a later same-day record.
        # Person b has only an earlier clock time. Person e cannot contribute
        # a March partial date to February surveillance.
        events = pd.DataFrame(
            {
                "USUBJID": list("aabcdee"),
                "AESTDTC": [
                    "2020-02-29T09:00",
                    "2020-02-29T11:00",
                    "2020-02-29T08:00",
                    "2020-02",
                    "2020-03",
                    "2020-03",
                    "2020-02-28",
                ],
                "AECAT": ["ADVERSE EVENT"] * 7,
                "AESER": ["N", "Y", "N", "Y", "N", "N", "Y"],
            }
        )
        cases = pd.DataFrame(
            {
                "USUBJID": list("aabce"),
                "PARAMCD": ["C19ONST"] * 5,
                "ADT": [d, d + 1, d + 1, d + 21, d],
                "AVALC": ["POS", "POS", "POS", "POS", "IND"],
            }
        )
        t = audit.clocks(a, events, cases, "VAX101DT")
        today = audit.row(t, "d0", "all")
        self.assertEqual(today["cases"], [1, 0])
        self.assertEqual(today["cases_if_unresolved_positive"], [2, 0])
        self.assertEqual(today["ae"], [1, 1])
        self.assertEqual(today["ae_without_earlier_times"], [1, 0])
        self.assertEqual(today["sae"], [1, 0])
        self.assertEqual(today["sae_upper"], [2, 0])
        self.assertEqual(today["ae_upper"], [2, 1])
        blind = audit.row(t, "blind", "all")
        self.assertEqual(blind["cases"], [1, 1])
        self.assertEqual(blind["ae_upper"], [2, 2])
        self.assertEqual(blind["case_days"], [23, 18])
        self.assertEqual(blind["deaths"], [1, 1])
        self.assertIsNone(audit.row(t, "all", "all")["cases"])
        self.assertEqual(audit.row(t, "all", "all")["ae_upper"], [3, 2])


class AggregateControls(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((audit.ROOT / "pfizer_day0.json").read_text())
        cls.rows = {(r["group"], r["window"]): r for r in cls.report["rows"]}

    def test_partitions_and_bounds(self):
        for w in audit.WINDOWS:
            entire = self.rows["all", w]
            for k, v in entire.items():
                if isinstance(v, list):
                    self.assertEqual(
                        v,
                        [
                            a + b
                            for a, b in zip(
                                self.rows["in", w][k],
                                self.rows["out", w][k],
                                strict=True,
                            )
                        ],
                    )
        for row in self.report["rows"]:
            for event in ["ae", "sae"]:
                for a, b, total in zip(
                    row[event], row[event + "_upper"], row["n"], strict=True
                ):
                    self.assertTrue(0 <= a <= b <= total)
            if row["cases"] is not None:
                self.assertTrue(
                    all(
                        c <= d
                        for c, d in zip(row["case_days"], row["days"], strict=True)
                    )
                )

    def test_reconstruct_published_controls(self):
        flow = self.report["flow"]
        self.assertEqual(flow["table12_16plus"]["important_by_day7"], [240, 58])
        self.assertEqual(flow["table12_16plus"]["assignment_or_spacing"], [718, 729])
        self.assertEqual(flow["all_ages"]["important_by_day7"], [240, 60])
        self.assertEqual(flow["all_ages"]["unexplained_exclusion"], [0, 0])
        self.assertEqual(flow["all_ages"]["evaluable_despite_reason"], [0, 0])
        table = self.report["replication"]["table20_16plus"]
        self.assertEqual(table["cases"], [128, 998])
        self.assertEqual(table["at_risk"], [21385, 21315])
        self.assertEqual(round(table["incidence_rate_efficacy_percent"], 1), 87.6)

    def test_day8_and_death_controls(self):
        audit_result = self.report["deviations"]["day8"]
        self.assertEqual(audit_result["n"], [52, 0])
        self.assertEqual(audit_result["dose_day_incorrect_dose"], [52, 0])
        self.assertEqual(audit_result["incorrect_dose_rows"], [54, 0])
        self.assertEqual(self.rows["all", "blind"]["cases"], [132, 1032])
        self.assertEqual(self.rows["all", "blind"]["deaths"], [16, 15])
        self.assertEqual(self.rows["all", "all"]["deaths"], [19, 19])
        self.assertEqual(self.rows["all", "d0"]["ae"], [1751, 477])
