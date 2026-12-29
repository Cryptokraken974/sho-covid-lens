"""Public margins and synthetic crossover checks."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase

import pandas as pd

from scripts import pfizer_mi_followup as follow


class PfizerFollowup(TestCase):
    def test_wrapped_terms_match_only_on_correct_dates_and_grade(self):
        r = SimpleNamespace(
            AEDECOD="Myocardial infarction",
            AETERM="Heart attack",
            when=5,
            AENDT=6,
            ADURN=2,
            ATOXGRN=4,
        )
        line = "1 card myocardial heart 06jan1960 07jan1960 2 4 infarction attack 2 resp test"
        self.assertTrue(follow.match_card(line, r))
        for value in ("06jan1960", "2 4", "attack"):
            self.assertFalse(follow.match_card(line.replace(value, ""), r))

    def test_history_boundaries_and_pre_crossover(self):
        s = pd.DataFrame(
            {
                follow.KEY: list("abcd"),
                "VAX201": "BNT162b2",
                "AGEGR1N": 2,
                "SAF1FL": "Y",
                "TRT01AN": 9,
                "VAX101DT": 1,
                "BDCSRDT": 7,
                "VAX201DT": 12,
                "STCSRDT": 13,
                "AAI1EFFL": ["Y", "Y", "N", "Y"],
            }
        ).set_index(follow.KEY)
        cc = pd.DataFrame(
            {
                follow.KEY: list("abcd"),
                "PARAMCD": "C19ONST",
                "AVALC": "POS",
                "FILOCRFL": "Y",
                "ILD1FL": "Y",
                "ADT": [7, 8, 11, 12],
            }
        )
        adult, prior, v = follow.positive_history(s, cc)
        self.assertEqual(len(adult), 4)
        self.assertEqual(prior.to_dict(), {"a": 7})
        self.assertEqual(v["positive_before_crossover"], 3)
        self.assertEqual(v["positive_before_crossover_all_available"], 2)

    def test_private_export_is_exclusive_and_owner_only(self):
        with TemporaryDirectory() as where:
            target = Path(where) / "private.json"
            with self.assertRaises(ValueError):
                follow.save_private(target, [{"unsafe": "2037-01-03"}])
            follow.save_private(target, [])
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                follow.save_private(target, [])
            target.parent.chmod(0o755)
            try:
                with self.assertRaises(ValueError):
                    follow.save_private(target, [])
            finally:
                target.parent.chmod(0o700)

    def test_public_artifact_contains_no_profiles(self):
        result = json.loads((follow.ROOT / "pfizer_mi_followup.json").read_text())
        self.assertEqual(result["trial"], "C4591001")
        g = result["groups"]["crossover"]
        self.assertEqual(g["n"], 2)
        for key in ["verified_profiles", "hospitalized", "serious", "unrelated"]:
            self.assertEqual(g[key], g["n"])
        for key in ["age", "sex", "timing", "dose"]:
            self.assertEqual(sum(g[key].values()), g["n"])
        self.assertEqual(g["related"] + g["unrelated"], g["n"])
        self.assertEqual(g["unknown_alternative"] + g["stated_alternative"], g["n"])
        self.assertEqual(g["fatal"], 0)
        self.assertEqual(result["verification"]["sponsor_table_21_n"], 19525)
        self.assertTrue(result["verification"]["sponsor_table_21_match"])
        self.assertEqual(result["verification"]["sponsor_table_21_any_sae"], 65)
        self.assertEqual(result["verification"]["sponsor_table_21_cardiac"], 8)
        self.assertEqual(result["verification"]["positive_by_blinded_end"], 846)
        self.assertEqual(result["verification"]["positive_before_crossover"], 853)
        self.assertEqual(
            result["verification"]["positive_before_crossover_all_available"], 852
        )
        content = json.dumps(result)
        for value in [
            "conditions",
            "past_history",
            "notes",
            "SUBJID",
            "AESEQ",
            "/Users/",
            "/private/",
            "profile_id",
        ]:
            self.assertNotIn(value, content)
        self.assertNotRegex(content, r"\d{4}-\d{2}-\d{2}\b")

    def test_active_dose_index_resets_on_injection_day(self):
        keys = list("ab")
        ids = pd.DataFrame(
            {
                follow.KEY: keys,
                "PHASEN": 2,
                "RAND1FL": "Y",
                "TRT01P": "Placebo",
                "VAX101DT": 1,
                "VAX102DT": 22,
                "BDCSRDT": 47,
                "UNBLNDDT": 48,
                "STCSRDT": 100,
                "DTHDT": float("nan"),
                "VAX201": "BNT162b2",
                "VAX201DT": 58,
                "VAX202DT": [79, 78],
            }
        ).set_index(follow.KEY)
        term = next(iter(follow.MI))
        ae = pd.DataFrame(
            {
                follow.KEY: keys,
                "AESEQ": 1,
                "AEDECOD": term,
                "AEPTCD": follow.MI[term],
                "AESTDTC": "1960-03-19",
                "AESER": "Y",
                "AEOUT": "RECOVERED/RESOLVED",
                "AECAT": "ADVERSE EVENT",
            }
        )
        z = follow.crossed(ids, ae)
        self.assertEqual(z.active.tolist(), [1, 2])
        self.assertEqual(z.offset.tolist(), [20, 0])
        ids["VAX201DT"] = 85
        with self.assertRaises(ValueError):
            follow.crossed(ids, ae)
