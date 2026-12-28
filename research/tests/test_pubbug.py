"""Use the real pinned PubBug code for numerical and ordering tests."""

import hashlib
import subprocess
import unittest
from unittest.mock import patch

from lens import pubbug


def proof(method, inputs, reported):
    return {"method": method, "inputs": inputs, "reported": reported, "operator": "="}


class PubBugTests(unittest.TestCase):
    def test_upstream_pin(self):
        # Restore the extensionless upstream import to verify the original source byte-for-byte.
        original = (
            (pubbug._VENDOR / "proof.mts")
            .read_bytes()
            .replace(b'"./forensics/statcheck.mts"', b'"./forensics/statcheck"')
        )
        self.assertEqual(
            hashlib.sha256(original).hexdigest(),
            "95b5c660673e510c70061db0ceeb8773c5a4387feaf9addc09b7f3f3cb4c4c77",
        )
        stat = (pubbug._VENDOR / "forensics/statcheck.mts").read_bytes()
        self.assertEqual(
            hashlib.sha256(stat).hexdigest(),
            "11904c05487c600193002c3f8edc665dc6b25cde5131ed007b94356d937a8e84",
        )

    def test_percentages_and_precision(self):
        rows = pubbug.replay(
            [
                proof("percent", [3, 8], "75.0"),
                proof("percent", [3, 8], "37.5"),
                proof("percent", [1, 16], "6.2"),
                proof("percent", [1, 16], "6.3"),
                proof("percent", [1, 16], "6.20"),
                proof("percent", [111111111111, 333333333333], "33.333333"),
            ]
        )
        self.assertEqual(rows[0]["result"], "37.5")
        self.assertEqual(rows[0]["formula"], "3 ÷ 8 × 100")
        self.assertEqual([r["mismatch"] for r in rows], [True, False, False, False, True, False])
        self.assertFalse(any(r["error"] or r["inconclusive"] for r in rows))

    def test_calculators_and_native_inconclusive(self):
        rows = pubbug.replay(
            [
                proof("frequency", [8], "40.0"),
                proof("frequency", [100], "40"),
                proof("ciBound", [0.8, 1.3], "1.21"),
                proof("ciBound", [0.8, 1.3], "1.42"),
                proof("oddsRatio2x2", [1, 3, 2, 6], "1.0"),
                proof("sum", [1, 2], "3"),
                proof("difference", [4, 2], "2"),
                proof("ratio", [3, 4], "0.75"),
                proof("product", [8, 7], "56"),
            ]
        )
        self.assertFalse(any(r["error"] for r in rows))
        self.assertEqual([i for i, r in enumerate(rows) if r["mismatch"]], [0, 3])
        self.assertEqual([i for i, r in enumerate(rows) if r["inconclusive"]], [1])
        self.assertEqual([r["result"] for r in rows[4:]], ["1", "3", "2", "0.75", "56"])

    def test_malformed_proofs_do_not_prevent_later_replays(self):
        rows = pubbug.replay(
            [
                proof("percent", [2, 0], "1"),
                proof("percent", [True, 4], "25"),
                proof("percent", [float("nan"), 4], "25"),
                proof("percent", [3, 8], 37.5),
                proof("percent", [3, 8], "37.5%"),
                proof("ciBound", [2, 1], "1.5"),
                proof("unsupported", [1, 2], "1"),
                proof("percent", [0, 100], "0.0"),
            ]
        )
        self.assertTrue(all(r["error"] and r["inconclusive"] for r in rows[:-1]))
        self.assertFalse(rows[-1]["error"] or rows[-1]["inconclusive"] or rows[-1]["mismatch"])

    def test_batch_boundary_preserves_order(self):
        proofs = [proof("percent", [n, 1000], f"{n / 10:.1f}") for n in range(513)]
        rows = pubbug.replay(proofs)
        self.assertEqual(len(rows), len(proofs))
        self.assertEqual([float(r["result"]) for r in rows], [n / 10 for n in range(513)])

    def test_only_selected_fields_leave_lens(self):
        p = proof("percent", [1, 10], "10")
        self.assertEqual(pubbug._proof({**p, "article": "unused text"}), p)

    def test_failed_pin_or_missing_binary_never_launches(self):
        proofs = [proof("percent", [1, 2], "50")]
        with patch("lens.pubbug.subprocess.run") as run:
            self.assertEqual(pubbug.replay([]), [])
            with patch.object(pubbug, "SOURCE_SHA256", "0" * 64):
                result = pubbug.replay(proofs)[0]
                self.assertTrue(result["inconclusive"])
                self.assertIn("integrity", result["error"])
            with patch("lens.pubbug.shutil.which", return_value=None):
                self.assertTrue(pubbug.replay(proofs)[0]["inconclusive"])
            run.assert_not_called()

    def test_timeout_and_incomplete_output_never_become_matches(self):
        proofs = [proof("percent", [1, 2], "50")] * 2
        failures = [
            subprocess.TimeoutExpired("node", 5),
            subprocess.CompletedProcess("node", 0, stdout=b"[]"),
            subprocess.CompletedProcess("node", 0, stdout=b"[{},{}]"),
        ]
        with patch("lens.pubbug.subprocess.run", side_effect=failures):
            for _ in failures:
                rows = pubbug.replay(proofs)
                self.assertEqual(len(rows), len(proofs))
                self.assertTrue(all(r["inconclusive"] and r["error"] for r in rows))
