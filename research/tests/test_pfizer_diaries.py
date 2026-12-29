"""Public aggregate checks for the diary calculator and the independent AE source."""

import json
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1] / "data" / "trial-integrity"


def read(key):
    return json.loads((ROOT / (key + ".json")).read_text())


A = read("pfizer_diaries")
R = {(r["dose"], r["age"], r["sex"]): r for r in A["rows"]}
ALL = R[0, "All", "All"]


def total(*vectors):
    return list(map(sum, zip(*vectors, strict=True)))


class PfizerDiaryCounts(TestCase):
    def test_population(self):
        earlier = read("pfizer_assessments")["diary"]
        cross = earlier["crosscheck"]
        self.assertEqual(len(R), 54)
        self.assertEqual(sum(ALL["n"]), earlier["doses"])
        self.assertEqual(ALL["negative"], cross["seven_ce_negative_by_arm"])
        self.assertEqual(ALL["empty"], cross["seven_by_arm"])
        self.assertEqual(ALL["people"], [328, 321])
        self.assertEqual(R[1, "All", "All"]["negative"], [51, 52])
        self.assertEqual(R[2, "All", "All"]["negative"], [293, 290])
        self.assertEqual(A["summary"]["people"], sum(earlier["people"]))
        self.assertEqual(sum(ALL["n"]) - sum(ALL["known"]) - sum(ALL["empty"]), 3)

    def test_hospital_survey(self):
        korea = A["korea"]
        self.assertEqual(
            [sum(vals) for vals in korea["fever_grade_counts"]],
            korea["reports"]["Pyrexia"],
        )
        for counts in korea["reports"].values():
            for n, d in zip(counts, korea["responses"], strict=True):
                self.assertTrue(0 <= n <= d)

    def test_derivation(self):
        f = read("pfizer_derivation")
        for group in ("negative", "not_done"):
            self.assertEqual(sum(ALL[group]), f[group]["doses"])
            self.assertEqual(f[group]["in_fda_tables"], 0)
            self.assertEqual(
                sum(A["detail"][group]["medication_no"]),
                f[group]["adfacevd_medication_no"],
            )
        self.assertEqual(f["negative"]["participants"], sum(ALL["people"]))
        self.assertEqual(A["summary"]["daily_only"], 0)

    def test_filters(self):
        for key, row in R.items():
            for i, label in enumerate((0, "All", "All")):
                if key[i] != label:
                    continue
                parts = [
                    other
                    for k, other in R.items()
                    if k[i] != label and k[:i] + k[i + 1 :] == key[:i] + key[i + 1 :]
                ]
                for name, counts in row.items():
                    if isinstance(counts, list) and not (i == 0 and name == "people"):
                        self.assertEqual(counts, total(*(p[name] for p in parts)))
                for symptom, data in row["outcomes"].items():
                    for field, value in data.items():
                        self.assertEqual(
                            value,
                            total(*(p["outcomes"][symptom][field] for p in parts)),
                        )

    def test_rates(self):
        for row in R.values():
            self.assertEqual(total(row["negative"], row["not_done"]), row["empty"])
            for i in [0, 1]:
                n = row["n"][i]
                self.assertGreaterEqual(n, row["known"][i] + row["empty"][i])
                self.assertGreaterEqual(row["known"][i], row["complete"][i])
                for event in row["outcomes"].values():
                    self.assertLessEqual(event["raw"][i], event["yes"][i])
                    self.assertLessEqual(event["yes"][i], row["known"][i])
                    self.assertLessEqual(event["complete"][i], row["complete"][i])
                    self.assertEqual(
                        event["yes"][i] + event["incomplete_no"][i],
                        n - row["complete"][i] + event["complete"][i],
                    )
                    self.assertLessEqual(
                        event["ae_in_negative"][i], row["ae_in_negative"][i]
                    )

    def test_separate_log(self):
        self.assertEqual(A["log"]["summary_negative_rows"], [65, 19])
        self.assertEqual(ALL["ae_in_negative"], [27, 11])
        self.assertEqual(ALL["matched_in_negative"], [23, 6])
        self.assertEqual(A["log"]["serious"], [1, 1])
        self.assertEqual(A["log"]["serious_related"], 0)
        self.assertEqual(A["log"]["known_earlier"], 0)
        d = next(
            r
            for r in read("pfizer_day0")["rows"]
            if r["window"] == "d6" and r["group"] == "all"
        )
        first = A["log"]["all_dosed"][0]
        self.assertEqual(first["any"], d["ae"])
        self.assertEqual(first["serious"], d["sae"])
        self.assertEqual(first["n"], d["n"])
