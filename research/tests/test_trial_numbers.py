"""Public aggregate invariants and synthetic controls, without participant files."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

try:
    import numpy as np
    import pandas as pd
    import pyreadstat  # noqa: F401
except ImportError:
    np = None

DATA = Path(__file__).resolve().parents[1] / "data/trial-integrity"


def public(name):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


class PublicReports(unittest.TestCase):
    def test_inventory_links_and_file_totals(self):
        files = public("files")
        by_id = {row["id"]: row for row in files}
        self.assertEqual(len(files), len(by_id))
        self.assertEqual(len(files), len({r["sha256"] for r in files}))
        self.assertEqual(
            {r["brand"] for r in files}, {"Pfizer", "Moderna", "AstraZeneca"}
        )
        for row in files:
            with self.subTest(id=row["id"]):
                self.assertRegex(row["sha256"], r"^[a-f0-9]{64}$")
                report = row["report"]
                self.assertNotIn("hits", report)
                self.assertEqual(report["flags"], sum(report["families"].values()))
                self.assertEqual(
                    report["checks"], (report["prefixes"] + report["windows"]) * 10080
                )
                self.assertEqual(
                    report["columns"],
                    report["prefixes"] + report["repetitive"] + report["short"],
                )
                if row["brand"] == "AstraZeneca":
                    self.assertTrue(report["selection"])
                else:
                    self.assertEqual(report["values"], sum(report["fields"].values()))

        reviewed = []
        inventory = public("inventory")
        for item in inventory:
            if item["state"] == "Unreviewed":
                self.assertFalse(item.get("id"))
                self.assertTrue(item["reason"])
                continue
            self.assertIn(item["state"], {"Reviewed", "Duplicate"})
            self.assertIn(item["id"], by_id)
            source = by_id[item["id"]]
            for key in ("brand", "domain", "format", "bytes"):
                self.assertEqual(item[key], source[key])
            if item["state"] == "Reviewed":
                self.assertEqual(item["reference"], source["reference"])
                self.assertEqual(item["member"], source["member"])
                reviewed.append(item["id"])
        self.assertCountEqual(reviewed, [r["id"] for r in files if "reference" in r])

    def test_releases_are_compared_at_supported_precision(self):
        data = public("outcomes")
        mod = data["moderna"]["versions"]
        self.assertEqual(mod["same_after_partial_date_normalization"], mod["s3"])
        self.assertEqual(mod["s27"] - mod["same_plus_dates"], 65)
        pf = data["pfizer"]
        supplement = pf["supplement"]
        shared = supplement["same_clinical_fields_and_dates"]
        self.assertEqual(pf["reported"] - shared, supplement["main_only_reactions"])
        self.assertEqual(
            supplement["events"]["reported"] - shared,
            supplement["supplement_only_reactions"],
        )
        self.assertEqual(supplement["added_people"], 0)

    def test_censoring_reproduces_people_and_dates(self):
        proxy = public("moderna")["release_counts"]["S3"]
        for code, result in public("censoring")["endpoints"].items():
            self.assertEqual(
                proxy[code]["adttea"], result["after_scheduled_test_rules"]
            )
            self.assertEqual(
                proxy[code]["discordant_memberships"],
                result["proxy_discordant_memberships"],
            )
            self.assertEqual(result["discordant_member_date_pairs"], [0, 0])
            self.assertEqual(result["discordant_memberships"], [0, 0])
        self.assertEqual(proxy["COVIDSVA"]["discordant_memberships"], [0, 2])

    def test_event_and_death_reconciliation(self):
        for brand, result in public("outcomes").items():
            with self.subTest(brand=brand):
                self.assertEqual(
                    result["reported"], result["matched"] + result["source_only"]
                )
                self.assertEqual(
                    result["analysis"], result["matched"] + result["analysis_only"]
                )
                self.assertEqual(
                    result["source_only"], result["solicited"] + result["other"]
                )
                for source in result["sources"].values():
                    self.assertEqual(
                        source["people"],
                        result["deaths"] - source["absent"] + source["extra"],
                    )


@unittest.skipIf(
    np is None, "Install requirements-numbers-clinical.txt for the clinical controls"
)
class TrialControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from lens import trial_numbers
        from scripts import trial_scan

        cls.screen = trial_numbers
        cls.cli = trial_scan

    def test_version_matching_keeps_times_and_complete_dates(self):
        from scripts.trial_outcomes import version_check

        data = pd.DataFrame(
            {
                "USUBJID": ["S", "S"],
                "AESEQ": [1, 2],
                "AETERM": ["a", "b"],
                "AESTDY": [0, 1],
                "AEENDY": [1, 2],
                "AESER": ["Y", "N"],
                "AESDTH": ["Y", "N"],
                "AEOUT": ["FATAL", ""],
                "AESTDTC": ["-----T17:00", "2021-01-02"],
                "AEENDTC": ["", ""],
            }
        ).set_index(["USUBJID", "AESEQ"])
        newer = data.iloc[::-1].copy()
        newer.index = data.index
        newer.loc[("S", 2), "AESTDTC"] = "2021-01--T17:00"
        compared = version_check(data, newer)
        self.assertEqual(compared["same_key_fatal_flag_differences"], 2)
        self.assertEqual(compared["same_after_partial_date_normalization"], 2)
        newer.loc[("S", 1), "AESTDTC"] = "2021-01-03"
        newer.loc[("S", 2), "AESTDTC"] = "2021-01--T17:01"
        self.assertEqual(
            version_check(data, newer)["same_after_partial_date_normalization"], 0
        )

    def test_same_day_is_zero_and_incomplete_dates_are_missing(self):
        data = pd.DataFrame(
            {
                "RFXSTDTC": ["2020-05-01T22:00", "2020-05-01", "2020-05-01"],
                "DTHDTC": ["2020-05-01", "2020-05-08", "2020-05"],
            }
        )
        np.testing.assert_equal(
            self.screen.intervals(data, "DM").to_numpy(), [0, 7, np.nan]
        )
        data = pd.DataFrame({"TR01SDT": [10, 10], "DTHDT": [10, 17]})
        self.assertEqual(list(self.screen.intervals(data, "ADSL")), [0, 7])

    def test_censoring_and_unit_strata_prevent_spurious_windows(self):
        data = pd.DataFrame(
            {
                "LBSTRESN": np.arange(64),
                "LBSTRESU": ["first"] * 32 + ["second"] * 32,
                "LBORRES": [""] * 64,
                "LBSTRESC": [""] * 64,
            }
        )
        data.loc[10, ["LBORRES", "LBSTRESC"]] = ["<10", "BLQ"]
        data.loc[52, "LBSTRESC"] = ">52"
        with patch.object(self.screen, "read_fields", return_value=data):
            report = self.screen.inspect_file(Path("test.xpt"), "LB")
        self.assertEqual(report["qualified_removed"], 2)
        self.assertEqual(report["fields"], {"LBSTRESN": 62})
        self.assertEqual(report["prefixes"], 2)
        self.assertEqual(report["windows"], 0)
        self.assertEqual(report["flags"], 0)

    def test_cli_selection_positive_and_negative_controls(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            data = folder / "example.csv"
            data.write_text(
                "".join(
                    f"{i},{x}\n"
                    for i, x in enumerate(np.random.RandomState(42).rand(32))
                )
            )
            data.chmod(0o600)
            baseline = self.screen.inspect_figure(data, "A")
            self.assertEqual(baseline["flags"], 0)
            report = self.screen.inspect_figure(data, "B")
            self.assertEqual(report["families"], {"numpy_rand": 2})
            self.assertNotIn("hits", report)
            row = {
                "id": "example",
                "format": "csv",
                "domain": "lab",
                "sha256": self.screen.sha(data),
                "report": report,
            }
            manifest = folder / "files.json"
            manifest.write_text(json.dumps([row]))
            captured = io.StringIO()
            with (
                patch.object(self.cli, "MANIFEST", manifest),
                redirect_stdout(captured),
            ):
                self.assertEqual(
                    self.cli.main([tmp, "--id", "example", "--id", "example"]), 0
                )
                self.assertEqual(json.loads(captured.getvalue())["status"], "verified")
                data.write_text("private-input")
                self.assertEqual(self.cli.main([tmp]), 1)
            self.assertIn("checksum-mismatch", captured.getvalue())
            self.assertNotIn(tmp, captured.getvalue())
            self.assertNotIn("private-input", captured.getvalue())

    def test_cli_missing_unknown_and_changed_report(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            data = folder / "example.csv"
            row = {
                "id": "example",
                "format": "csv",
                "domain": "lab",
                "report": {"selection": "A"},
                "sha256": "",
            }
            self.assertEqual(self.cli.verify(folder, row)["status"], "missing")
            data.write_text("0,1\n")
            row["sha256"] = self.screen.sha(data)
            data.chmod(0o644)
            self.assertEqual(
                self.cli.verify(folder, row)["status"], "unsafe-permissions"
            )
            data.chmod(0o600)
            self.assertEqual(self.cli.verify(folder, row)["status"], "report-mismatch")
            error = io.StringIO()
            with redirect_stderr(error), self.assertRaises(SystemExit):
                self.cli.main([tmp, "--id", "../unknown"])
            self.assertNotIn(tmp, error.getvalue())
            self.assertNotIn("../unknown", error.getvalue())
