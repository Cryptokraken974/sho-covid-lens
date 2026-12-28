"""Offline cross-study, version, sensitivity and appraisal regression checks."""

from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

from lens import archive, build, synthesis


MORTALITY = "hcq-mortality"
RECOVERY_DOI = "10.1056/NEJMoa2022926"
DEFAULT = dict(metric="rr", model="common", primary=False, omit=[])
QUESTIONS = {
    MORTALITY: ["recovery", "orchid"],
    "ivermectin-recovery": ["activ-6"],
    "hcq-prevention": ["boulware"],
    "hcq-clearance": [],
    "registry-mortality": [],
}


def request(action, claim=MORTALITY, **fields):
    return synthesis.dispatch(dict(action=action, claim=claim, **fields))


def save(claim=MORTALITY, **options):
    report = request("view", claim)["report"]
    return request(
        "run", claim, basis=report["basis"], settings=dict(report["settings"], **options)
    )


def rating(**changes):
    domains = [
        dict(id=key, concern="unclear", reason=" Check the source. ")
        for key in ("bias", "inconsistency", "indirectness", "imprecision", "publication")
    ]
    return dict(
        dict(
            reviewer=" Test reviewer ", level="low", rationale=" Test rationale. ", domains=domains
        ),
        **changes,
    )


def capture(doi=RECOVERY_DOI, key="123", status="indexed"):
    """Synthetic citation with its own local ID and version history."""
    record = dict(
        id=key,
        title="Test",
        authors="",
        venue="",
        published="",
        doi=doi,
        pmcid="",
        url="https://example.org/",
        status=status,
        coverage="metadata",
        sections=[],
        tables=[],
    )
    return archive.save(record, {"citation": (record["url"], archive.encode(record).encode())})


class SynthesisTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"LENS_DATA_DIR": directory}))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("Network lookup")))
        self.assertEqual(archive.store_dir(), Path(directory))

    def test_questions_stay_separate_and_retractions_remain_visible(self):
        datasets = synthesis.catalog()
        self.assertEqual(datasets.keys(), QUESTIONS.keys())
        for key, ids in QUESTIONS.items():
            with self.subTest(claim=key):
                report = synthesis.analyze(datasets[key])
                self.assertEqual(report["included"], ids)
                self.assertEqual(report["claim"]["id"], key)
                for row in report["studies"]:
                    self.assertEqual(row["case"]["claim"]["id"], key)
                    if not ids:
                        self.assertIn("retract", row["reason"].lower())
                        self.assertTrue(
                            any(d["kind"] == "retraction" for d in row["case"]["sources"])
                        )
                if len(ids) < 2:
                    self.assertIsNone(report["pooled"])
                    self.assertFalse(report["sensitivity"])
        self.assertEqual(
            {q["id"]: q["count"] for q in request("view")["questions"]},
            {key: len(ids) for key, ids in QUESTIONS.items()},
        )

    def test_current_versions_and_observed_denominators_only(self):
        report = request("view")["report"]
        self.assertEqual(report["settings"], DEFAULT)
        self.assertEqual(
            [s["result_id"] for s in report["studies"]], ["recovery-final", "orchid-final"]
        )
        self.assertEqual(
            report["counts"],
            [
                dict(
                    id="recovery",
                    treatment_events=421,
                    treatment_n=1561,
                    control_events=790,
                    control_n=3155,
                ),
                dict(
                    id="orchid",
                    treatment_events=25,
                    treatment_n=241,
                    control_events=25,
                    control_n=236,
                ),
            ],
        )
        self.assertAlmostEqual(report["pooled"]["estimate"], 1.07339038125)
        corrected = request("view", "ivermectin-recovery")["report"]
        self.assertEqual(corrected["studies"][0]["result_id"], "activ-updated")
        self.assertEqual(corrected["settings"]["metric"], "reported")
        self.assertEqual(corrected["counts"], [])
        self.assertEqual(corrected["effects"], [])

    def test_published_intervals_never_pool_and_missing_ones_are_explained(self):
        datasets = synthesis.catalog()
        settings = dict(DEFAULT, metric="reported")
        for claim in [MORTALITY, "hcq-prevention", "ivermectin-recovery"]:
            result = synthesis.analyze(datasets[claim], settings)
            self.assertEqual(result["included"], QUESTIONS[claim])
            for key in ("counts", "effects", "sensitivity", "pooled"):
                self.assertFalse(result[key])
        dataset = datasets[MORTALITY]
        dataset["studies"][0]["case"]["results"][-1]["interval"] = None
        result = synthesis.analyze(dataset, settings)
        self.assertEqual(result["included"], ["orchid"])
        self.assertEqual(result["skipped"][0]["reason"], result["studies"][0]["reason"])

    def test_invalid_binary_counts_cannot_influence_sensitivity(self):
        dataset = synthesis.catalog()[MORTALITY]
        dataset["studies"][1]["case"]["results"][0]["control_events"] = None
        report = synthesis.analyze(dataset)
        self.assertEqual(report["included"], ["recovery"])
        self.assertEqual([e["id"] for e in report["counts"]], ["recovery"])
        self.assertTrue(report["studies"][1]["reason"])
        self.assertEqual(report["skipped"][0]["id"], "orchid")
        self.assertFalse(report["sensitivity"])
        self.assertIsNone(report["pooled"])

    def test_sensitivity_replays_and_primary_filter(self):
        dataset = synthesis.catalog()[MORTALITY]
        original = deepcopy(dataset)
        report = synthesis.analyze(dataset, dict(DEFAULT, metric="rd", model="random"))
        self.assertAlmostEqual(report["pooled"]["estimate"], 15.1989940962)
        replayable = [v for v in report["sensitivity"] if v["settings"]]
        self.assertEqual(len(replayable), 3)
        for scenario in replayable:
            replay = synthesis.analyze(dataset, scenario["settings"])
            for field in ("included", "counts", "effects", "pooled"):
                self.assertEqual(scenario[field], replay[field])
            if scenario["settings"]["omit"]:
                self.assertIsNone(scenario["pooled"])
                self.assertEqual(
                    set(scenario["settings"]["omit"] + scenario["included"]),
                    set(report["included"]),
                )
            else:
                self.assertEqual(scenario["settings"], dict(DEFAULT, metric="rd"))
        primary = synthesis.analyze(dataset, dict(DEFAULT, primary=True))
        self.assertEqual(primary["included"], ["recovery"])
        self.assertIn("primary", primary["studies"][1]["reason"])
        self.assertIsNone(primary["pooled"])
        self.assertEqual(primary["sensitivity"], [])
        self.assertEqual(dataset, original)

    def test_missing_status_bounds_are_hypothetical_and_use_both_randomized_denominators(self):
        report = request("view")["report"]
        bounds = [s for s in report["sensitivity"] if s["settings"] is None]
        self.assertEqual(len(bounds), 2)
        for scenario in bounds:
            arm = "control" if "control" in scenario["label"] else "treatment"
            expected = dict(
                id="orchid", treatment_n=242, control_n=237, treatment_events=25, control_events=25
            )
            expected[arm + "_events"] += 1
            self.assertEqual(scenario["counts"], [report["counts"][0], expected])
            self.assertIsNotNone(scenario["pooled"])
        estimates = sorted(s["pooled"]["estimate"] for s in bounds)
        self.assertLess(estimates[0], report["pooled"]["estimate"])
        self.assertGreater(estimates[1], report["pooled"]["estimate"])

    def test_plan_rejects_unknown_results_and_blocks_superseded_or_unresolved_choices(self):
        cases = build.project(json.loads(build.DATA.read_text()))["cases"]
        plan = json.loads(synthesis.PLAN.read_text())[MORTALITY]
        spec = plan["comparisons"]["recovery"]
        for change in (dict(result="recovery-preprint"), dict(result=None), dict(family=None)):
            with self.subTest(change=change):
                comparisons = dict(plan["comparisons"], recovery=dict(spec, **change))
                rows = synthesis.candidates(
                    cases, dict(plan, comparisons=comparisons), MORTALITY, []
                )
                self.assertTrue(rows[0]["blocked"])
                self.assertFalse(rows[1]["blocked"])
        with self.assertRaises(ValueError):
            synthesis.candidates(cases, plan, "hcq-prevention", [])
        spec["result"] = "orchid-final"
        with self.assertRaises(ValueError):
            synthesis.candidates(cases, plan, MORTALITY, [])

    def test_identity_conflicts_block_both_rows_before_restricting_to_primary(self):
        dataset = synthesis.catalog()[MORTALITY]
        for conflict in ("study", "trial", "family", "document", "doi"):
            with self.subTest(conflict=conflict):
                plan = json.loads(synthesis.PLAN.read_text())[MORTALITY]
                a, b = [deepcopy(e["case"]) for e in dataset["studies"]]
                if conflict == "study":
                    b["study"]["id"] = a["study"]["id"]
                elif conflict == "trial":
                    b["study"]["registry_id"] = a["study"]["registry_id"]
                elif conflict == "family":
                    plan["comparisons"]["orchid"]["family"] = plan["comparisons"]["recovery"][
                        "family"
                    ]
                elif conflict == "document":
                    b["sources"][0]["id"] = b["results"][0]["document_id"] = a["sources"][-1]["id"]
                else:
                    b["sources"][0]["doi"] = a["sources"][-1]["doi"].swapcase()
                rows = synthesis.candidates([a, b], plan, MORTALITY, [])
                self.assertTrue(all("overlap" in row["blocked"].lower() for row in rows))
                ds = dict(dataset, studies=rows)
                self.assertFalse(synthesis.analyze(ds, dict(DEFAULT, primary=True))["included"])
                with self.assertRaises(ValueError):
                    synthesis.analyze(ds, dict(DEFAULT, omit=["orchid"]))

    def test_unsupported_settings_are_refused(self):
        ds = synthesis.catalog()
        for bad in (
            dict(metric="odds_ratio"),
            dict(model="fixed"),
            dict(omit=["orchid", "orchid"]),
            dict(omit=["unknown"]),
            dict(omit="orchid"),
            dict(metric="reported", model="random"),
            dict(primary=1),
            dict(extra=True),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                synthesis.analyze(ds[MORTALITY], dict(DEFAULT, **bad))
        with self.assertRaises(ValueError):
            synthesis.analyze(ds["ivermectin-recovery"], DEFAULT)

    def test_pin_matching_unrelated_library_and_identical_refresh(self):
        item = capture(doi=RECOVERY_DOI.lower())["item"]
        initial = save()
        (pin,) = initial["report"]["studies"][0]["local"]
        for key in ("id", "coverage", "revision", "status", "doi", "fingerprint"):
            self.assertEqual(pin[key], item[key])
        self.assertFalse(capture(doi=RECOVERY_DOI.lower())["changed"])
        capture(doi="10.0000/other", key="456")
        self.assertEqual(save(), initial)
        capture(key="789", doi="https://doi.org/" + RECOVERY_DOI)
        duplicate = request("view")["report"]
        self.assertEqual(duplicate["included"], ["orchid"])
        self.assertEqual(len(duplicate["studies"][0]["local"]), 2)
        self.assertTrue(duplicate["studies"][0]["blocked"])

    def test_source_change_withdraws_eligibility_and_protects_pinned_review(self):
        capture()
        original = save()
        uid = original["uid"]
        for status in ("updated", "retracted"):
            capture(status=status)
            new = request("view")
            self.assertEqual(new["report"]["included"], ["orchid"])
            self.assertIsNone(new["report"]["pooled"])
            self.assertNotEqual(new["uid"], uid)
            previous = request("view", uid=uid)
            self.assertTrue(previous["stale"])
            self.assertEqual(previous["report"], original["report"])
            with self.assertRaises(ValueError):
                request("run", basis=original["report"]["basis"], settings=DEFAULT)
            with self.assertRaises(ValueError):
                request("rate", uid=uid, rating=rating())
            self.assertEqual(len(new["history"]), 1)
        exported = json.loads(request("download", uid=uid)["payload"])
        self.assertEqual(exported["report"], original["report"])

    def test_draft_no_evidence_and_unpinned_grading_are_refused(self):
        draft = request("view")
        self.assertFalse(draft["saved"])
        self.assertFalse(draft["history"])
        for fields in ({}, dict(uid=draft["uid"]), dict(uid="bad")):
            with self.assertRaises(ValueError):
                request("rate", rating=rating(), **fields)
        empty = save(omit=["recovery", "orchid"])
        self.assertEqual(empty["report"]["included"], [])
        self.assertEqual(empty, save(omit=["orchid", "recovery"]))
        with self.assertRaises(ValueError):
            request("rate", uid=empty["uid"], rating=rating())
        self.assertEqual(request("view", uid=empty["uid"])["ratings"], [])

    def test_grade_requires_five_distinct_judgments_and_reasons(self):
        uid = save()["uid"]
        domains = rating()["domains"]
        for bad in [
            rating(reviewer=" "),
            rating(reviewer="x" * 101),
            rating(rationale="x" * 2501),
            rating(level="certain"),
            rating(extra=True),
            rating(domains=domains[:4]),
            rating(domains=[domains[1], *domains[1:]]),
            *[
                rating(domains=[dict(domains[0], **kw), *domains[1:]])
                for kw in (
                    dict(concern="yes"),
                    dict(reason=""),
                    dict(reason="x" * 801),
                    dict(reason="\0"),
                )
            ],
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                request("rate", uid=uid, rating=bad)
        self.assertFalse(request("view", uid=uid)["ratings"])

    def test_idempotent_save_and_append_only_grading_history_export(self):
        saved = save()
        self.assertTrue(saved["saved"])
        self.assertEqual(saved, save())
        self.assertEqual(saved, request("view"))
        uid = saved["uid"]
        self.assertEqual(uid, sha256(archive.encode(saved["report"]).encode()).hexdigest())
        first = request("rate", uid=uid, rating=rating())["ratings"][0]
        self.assertEqual(first["reviewer"], "Test reviewer")
        self.assertEqual(first["domains"][0]["reason"], "Check the source.")
        second = request("rate", uid=uid, rating=rating(level="moderate"))
        self.assertEqual(second["ratings"][1], first)
        other = save(metric="rd")
        self.assertNotEqual(other["uid"], uid)
        self.assertFalse(other["ratings"])
        self.assertEqual([v["uid"] for v in other["history"]], [other["uid"], uid])
        self.assertEqual(other["history"][1]["level"], "moderate")
        self.assertFalse(request("view", "hcq-prevention")["history"])
        exported = request("download", uid=uid)["payload"]
        self.assertEqual(
            exported,
            archive.encode(dict(report=saved["report"], uid=uid, ratings=second["ratings"])),
        )
        with self.assertRaises(ValueError):
            request("download", "hcq-prevention", uid=uid)
        with archive.connection() as db:
            for table in ("syntheses", "synthesis_ratings"):
                for sql in (
                    f"DELETE FROM {table}",
                    f"UPDATE {table} SET uid=uid",
                    f"INSERT OR REPLACE INTO {table} SELECT * FROM {table}",
                ):
                    with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                        db.execute(sql)

    def test_damaged_saved_report_cannot_be_read_exported_or_graded(self):
        saved = save()
        uid = saved["uid"]
        with archive.connection() as db:
            db.execute("DROP TRIGGER protect_syntheses_UPDATE")
            db.execute("UPDATE syntheses SET report='{}' WHERE uid=?", (uid,))
        for action in ("view", "download", "rate"):
            with self.subTest(action=action), self.assertRaises(ValueError):
                request(action, uid=uid, rating=rating())

        with self.assertRaises(ValueError):
            request("view")
        with self.assertRaises(ValueError):
            request("run", basis=saved["report"]["basis"], settings=DEFAULT)

    def test_stored_question_must_match_the_payload(self):
        saved = save()
        uid = saved["uid"]
        with archive.connection() as db:
            db.execute("DROP TRIGGER protect_syntheses_UPDATE")
            db.execute("UPDATE syntheses SET claim='hcq-prevention' WHERE uid=?", (uid,))
        with self.assertRaises(ValueError):
            request("view")
        with self.assertRaises(ValueError):
            request("run", basis=saved["report"]["basis"], settings=DEFAULT)
        for action in ("view", "download"):
            with self.subTest(action=action), self.assertRaises(ValueError):
                request(action, "hcq-prevention", uid=uid)

    def test_batch_and_bridge_share_the_same_archive(self):
        def cli(*args, body=""):
            with (
                patch.object(sys, "argv", ["synthesis", *args]),
                patch.object(sys, "stdin", StringIO(body)),
                redirect_stdout(StringIO()) as output,
            ):
                self.assertEqual(synthesis.main(), 0)
                return output.getvalue()

        batch = cli("batch")
        self.assertEqual(batch, cli("batch"))
        for line in batch.splitlines():
            claim, count, uid = line.split()
            self.assertEqual(int(count), len(QUESTIONS[claim]))
            view = json.loads(cli("view", claim, "--uid", uid))
            self.assertTrue(view["saved"])
            self.assertEqual(len(view["history"]), 1)
        run = json.loads(cli("run", "--primary"))
        self.assertEqual(run["report"]["included"], ["recovery"])
        self.assertEqual(
            run, json.loads(cli("bridge", body=json.dumps(dict(action="view", uid=run["uid"]))))
        )
        self.assertIn("error", json.loads(cli("bridge", body='{"action":"bogus"}')))
