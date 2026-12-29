"""Independent positive and negative controls. Never read any participant file."""

import json
import random
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

try:
    import numpy as np
    from openpyxl import Workbook
except ImportError as error:
    raise unittest.SkipTest(
        "Install requirements-numbers.txt for the numerical tests"
    ) from error

from lens import number_screen as screen


def column(values):
    return list(enumerate(values, 2))


class NumberScreenTest(unittest.TestCase):
    def test_reference_library(self):
        keys, numbers = screen.references()
        self.assertEqual(len(keys), 10080)
        self.assertEqual(len(set(keys)), len(keys))
        rng = random.Random(42)
        samples = {
            ("numpy_rand", 42, 0): np.random.RandomState(42).rand(250),
            ("numpy_randn", 42, 0): np.random.RandomState(42).randn(250),
            ("python_random", 42, 0): [rng.random() for _ in range(250)],
            ("r_runif", 42, 0): [
                0.9148060434963554,
                0.9370754132978618,
                0.2861395347863436,
            ],
            ("r_rnorm", 42, 0): [
                1.3709584471466685,
                -0.5646981713960887,
                0.3631284113373392,
            ],
            ("matlab_randn", 5489, 0): [
                0.5376671395461,
                1.8338850145951,
                -2.25884686100365,
            ],
        }
        for key, sample in samples.items():
            np.testing.assert_allclose(
                numbers[keys.index(key), : len(sample)], sample, atol=1e-10, rtol=0
            )

    def test_native_generators_offsets_affine_and_rounding(self):
        rng = random.Random(2021)
        cols = {
            (1, "A"): column([rng.random() for _ in range(34)][2:]),
            (1, "B"): column(12 + 4 * np.random.RandomState(7).randn(24)[3:]),
            (1, "C"): column(
                np.round(np.random.default_rng(42).standard_normal(48), 2)
            ),
            (2, "A"): column(np.random.default_rng(123).random(64)),
        }
        result = screen.screen(cols, rolling=False)
        self.assertEqual(result["checks"], 4 * 10080)
        got = {
            (r["sheet"], r["column"]): (r["family"], r["seed"], r["offset"], r["kind"])
            for r in result["hits"]
        }
        self.assertEqual(
            got,
            {
                (1, "A"): ("python_random", 2021, 2, "direct"),
                (1, "B"): ("numpy_randn", 7, 3, "rescaled"),
                (1, "C"): ("pcg_standard_normal", 42, 0, "similar"),
                (2, "A"): ("pcg_random", 123, 0, "direct"),
            },
        )

    def test_sliding_finds_local_start_and_respects_blanks(self):
        values = np.r_[np.arange(300), np.random.RandomState(31).rand(32)]
        rows = column(values)
        result = screen.screen({(1, "C"): rows})
        self.assertEqual(result["windows"], 301)
        self.assertEqual([(h["start"], h["seed"]) for h in result["hits"]], [(302, 31)])
        gapped = rows[:-1] + [(340, rows[-1][1])]
        self.assertEqual(screen.screen({(1, "C"): gapped})["hits"], [])

    def test_negative_controls(self):
        cols = {
            (1, "A"): column(range(7)),
            (1, "B"): column([1, 0] * 40),
            (1, "C"): column(range(100)),
            (1, "D"): column(np.random.default_rng(75813).random(128)),
            (1, "E"): column(np.sort(np.random.RandomState(42).rand(80))),
        }
        result = screen.screen(cols)
        self.assertEqual(result["hits"], [])
        self.assertEqual(
            (result["short"], result["repetitive"], result["prefixes"]), (1, 1, 3)
        )

    def test_formulas_and_text_are_different(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "private.xlsx"
            book = Workbook()
            ws = book.create_sheet("Private label")
            ws.sheet_state = "hidden"
            ws.append(
                [
                    "=RAND()",
                    "=RANDBETWEEN(2,20)",
                    "=_xlfn.RANDARRAY(4)",
                    '="RAND()"',
                    "=SUM(A1:B1)",
                    "RAND()",
                    "='RAND()'!A1",
                ]
            )
            book.save(path)
            report = screen.audit_file(path)
            self.assertEqual(report["hidden"], 1)
            self.assertEqual(report["formulas"], 6)
            self.assertEqual([x["cell"] for x in report["calls"]], ["A1", "B1", "C1"])
            self.assertEqual(report["values"], 0)
            self.assertNotIn("Private", json.dumps(report))
            path = path.with_suffix(".csv")
            path.write_text("Secret,Other\n=RAND(),3\n4,2\n")
            result = screen.audit_file(path)
            self.assertEqual(
                (result["text_calls"], result["formulas"], result["values"]), (1, 0, 3)
            )
            self.assertNotIn("Secret", json.dumps(result))

    def test_published_replay_arithmetic(self):
        report = json.loads(
            (Path(__file__).parent.parent / "data/synthetic/results.json").read_text()
        )
        self.assertEqual(sum(r["flags"] for r in report["sources"].values()), 15)
        self.assertEqual(sum(r["checks"] > 0 for r in report["sources"].values()), 37)
        case = report["case"]
        self.assertEqual(sorted(case["controls"].values())[-3:], [19, 19, 179])
        self.assertEqual(sum(b["same_class"] for b in case["blocks"]), 191)
        for group in case["groups"]:
            a, b, c, d = group["counts"]
            self.assertEqual(a + b + c + d, group["n"])
            self.assertAlmostEqual(a * d / (b * c), group["odds"], places=5)
