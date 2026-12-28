"""End-to-end integrity screens using disposable archives and synthetic source records."""

import json
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from lens import archive, integrity
from lens.synthesis import digest

if __package__:
    from . import test_audit as numbers, test_integrity_ai as ai
    from .test_protocol import NCT, OTHER, PMID, TEXT, paper, request, save, study, trial
else:
    import test_audit as numbers
    import test_integrity_ai as ai
    from test_protocol import NCT, OTHER, PMID, TEXT, paper, request, save, study, trial


def ask(action="view", **fields):
    return integrity.dispatch(dict(pmid=PMID, nct=NCT, action=action) | fields)


def pair():
    paper(f"{TEXT} {ai.PAPER} Patients were assigned by alternation.")
    record = study()
    record["protocolSection"]["designModule"]["designInfo"] = dict(
        allocation="RANDOMIZED",
        maskingInfo=dict(masking="DOUBLE", whoMasked=["PARTICIPANT", "OUTCOMES_ASSESSOR"]),
    )
    trial(record)
    return ask()["report"]["comparison"]


NOTE = dict(code="mask-patient", decision="defer", reviewer=" A ", rationale=" Check timing. ")


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"LENS_DATA_DIR": directory}))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("Network lookup")))

    def test_index_distinguishes_unlinked_missing_and_historical_pairs(self):
        paper()
        paper("No trial ID.", pmid="118")
        index = ask("index")
        self.assertEqual(index["items"], [])
        self.assertEqual([x["nct"] for x in index["missing"]], [NCT])
        self.assertEqual({x["id"] for x in index["extra"]}, {PMID, "118"})
        trial()
        index = ask("index")
        self.assertIsNone(index["items"][0]["screen"])
        self.assertEqual([x["id"] for x in index["extra"]], ["118"])
        uid = ask("run", basis=ask()["report"]["comparison"], ai=False)["uid"]
        paper("Revised citation without trial ID.")
        index = ask("index")
        self.assertEqual(index["items"][0]["link"], "Historical link only")
        self.assertEqual(index["items"][0]["screen"]["uid"], uid)
        self.assertIn(PMID, {x["id"] for x in index["extra"]})
        with self.assertRaises(ValueError):
            ask()
        self.assertTrue(ask(uid=uid)["stale"])

    def test_preview_has_cited_findings_and_no_saved_side_effects(self):
        basis = pair()
        preview = ask()
        self.assertIsNone(preview["uid"])
        self.assertFalse(preview["stale"])
        self.assertEqual(preview["history"], [])
        self.assertIsNone(request("view")["report"])
        report = preview["report"]
        self.assertEqual(basis, digest(report["source"]))
        self.assertIsNone(report["ai"])
        self.assertIsNone(report["numerical"])
        checks = {c["code"]: c for c in report["checks"]}
        self.assertEqual(len(checks), len(report["checks"]))
        self.assertEqual(checks["registration"]["state"], "documented")
        self.assertEqual(checks["randomization"]["state"], "review")
        self.assertEqual(checks["concealment"]["state"], "unclear")
        self.assertEqual(checks["mask-assessor"]["state"], "unclear")
        self.assertTrue(checks["mask-assessor"]["listed"])
        self.assertFalse(checks["mask-care"]["listed"])
        patient = checks["mask-patient"]
        self.assertEqual(patient["state"], "review")
        self.assertEqual(patient["publication"], [dict(locator="abstract", text=ai.PAPER)])
        self.assertIn("PARTICIPANT", {r["text"] for r in patient["registry"]})
        self.assertTrue(any(c["topic"] == "outcome" for c in report["checks"]))

    def test_registration_timing_requires_actual_dates(self):
        paper()
        for date_type, expected in (("ACTUAL", "review"), ("ESTIMATED", "unclear")):
            record = study()
            record["protocolSection"]["statusModule"]["startDateStruct"] = dict(
                date="2020-02-01", type=date_type
            )
            trial(record)
            row = next(c for c in ask()["report"]["checks"] if c["code"] == "registration")
            self.assertEqual(row["state"], expected)
            self.assertEqual(
                "2020-02-01" in {r["text"] for r in row["registry"]}, date_type == "ACTUAL"
            )

    def test_reruns_preserve_append_only_decisions_and_verifiable_download(self):
        basis = pair()
        first = ask("run", basis=basis, ai=False)
        uid = first["uid"]
        self.assertEqual(uid, digest(first["report"]))
        self.assertEqual(request("view", uid=basis)["report"], first["report"]["source"])
        ask("decide", uid=uid, **NOTE)
        ask("decide", uid=uid, **(NOTE | dict(decision="confirm", rationale="Checked.")))
        self.assertEqual(pair(), basis)
        rerun = ask("run", basis=basis, ai=False)
        self.assertEqual(rerun["uid"], uid)
        self.assertEqual(len(rerun["history"]), 1)
        self.assertEqual(ask(), rerun)
        notes = rerun["decisions"]
        self.assertEqual([n["decision"] for n in notes], ["confirm", "defer"])
        self.assertEqual((notes[1]["reviewer"], notes[1]["rationale"]), ("A", "Check timing."))
        exported = json.loads(ask("download", uid=uid)["payload"])
        self.assertEqual(exported, dict(uid=uid, report=first["report"], decisions=notes))
        with archive.connection() as db:
            for table in ("integrity_runs", "integrity_decisions"):
                for sql in (f"DELETE FROM {table}", f"UPDATE {table} SET uid=uid"):
                    with self.assertRaises(sqlite3.IntegrityError):
                        db.execute(sql)

    def test_saved_comparison_stays_pinned_when_registry_changes(self):
        basis = pair()
        self.assertEqual(save()["uid"], basis)
        trial(study())
        with self.assertRaises(ValueError):
            ask("run", basis=basis, ai=False)
        self.assertEqual(ask()["history"], [])
        old = ask("run", comparison=basis, basis=basis, ai=False)
        self.assertTrue(old["stale"])
        self.assertEqual(old["report"]["source"]["selected"]["token"], "v1")
        ask("decide", uid=old["uid"], **NOTE)
        self.assertIsNone(ask()["uid"])
        current = ask("run", basis=ask()["report"]["comparison"], ai=False)
        self.assertFalse(current["stale"])
        self.assertEqual(current["report"]["source"]["selected"]["token"], "v2")
        self.assertEqual(current["decisions"], [])
        self.assertEqual({x["uid"] for x in current["history"]}, {old["uid"], current["uid"]})
        self.assertEqual(ask(comparison=basis), ask(uid=old["uid"]))
        self.assertEqual(len(ask(uid=old["uid"])["decisions"]), 1)

    def test_changed_article_during_run_aborts_before_saving(self):
        basis = pair()
        build = integrity.build

        def refresh(*args):
            report = build(*args)
            paper(TEXT + " Updated conclusions.")
            return report

        with patch.object(integrity, "build", side_effect=refresh), self.assertRaises(ValueError):
            ask("run", basis=basis, ai=False)
        self.assertEqual(ask()["history"], [])
        self.assertIsNone(request("view")["report"])

    def test_ai_passage_selection_cannot_replace_the_rule_result(self):
        basis = pair()
        original = ask("run", basis=basis, ai=False)
        data = ai.answer(paper=1, reported="aware", timing="before_outcome")
        reply = ai.response(message=dict(content=json.dumps(data)))
        with patch("lens.integrity_ai._local", side_effect=[ai.TAGS, reply, ai.TAGS]):
            reviewed = ask("run", basis=basis, ai=True)
        self.assertNotEqual(reviewed["uid"], original["uid"])
        self.assertEqual(reviewed["report"]["checks"], original["report"]["checks"])
        result = reviewed["report"]["ai"]
        self.assertEqual(result["inputs"]["paper"], [dict(locator="abstract", text=ai.PAPER)])
        self.assertEqual([r["code"] for r in result["leads"] if r["attention"]], ["mask-patient"])
        self.assertEqual(ask(uid=reviewed["uid"])["report"]["ai"], result)
        self.assertIsNone(ask(uid=original["uid"])["report"]["ai"])

    def test_ai_failure_does_not_save_a_partial_result(self):
        basis = pair()
        with (
            patch("lens.integrity_ai._local", return_value={"models": []}),
            self.assertRaises(ValueError),
        ):
            ask("run", basis=basis, ai=True)
        self.assertEqual(ask()["history"], [])
        self.assertIsNone(request("view")["report"])

    def test_numerical_audit_must_match_the_article_edition(self):
        numbers.collect()
        trial(study(reference="RESULT"))
        self.assertIsNone(ask()["report"]["numerical"])
        audit = numbers.request("run")
        result = ask("run", basis=ask()["report"]["comparison"], ai=False)
        expected = dict(audit["report"]["summary"], uid=audit["uid"])
        self.assertEqual(result["report"]["numerical"], expected)
        numbers.collect(numbers.ARTICLE.replace(b"Synthetic results", b"Revised results"))
        self.assertIsNone(ask()["report"]["numerical"])
        self.assertEqual(ask(uid=result["uid"])["report"]["numerical"], expected)

    def test_invalid_inputs_and_cross_pair_access_fail_without_writes(self):
        basis = pair()
        uid = ask("run", basis=basis, ai=False)["uid"]
        paper(TEXT, pmid="118")
        trial(study(OTHER))
        for action, fields in (
            ("view", dict(pmid=117)),
            ("view", dict(nct=None)),
            ("view", dict(nct=NCT.lower())),
            ("view", dict(uid="bad")),
            ("view", dict(uid=uid, comparison=basis)),
            ("view", dict(comparison="f" * 64)),
            ("view", dict(comparison=basis, pmid="118")),
            ("run", dict(uid=uid, basis=basis, ai=False)),
            ("run", dict(basis=basis, ai=1)),
            ("run", dict(ai=False)),
            ("download", {}),
            ("download", dict(uid=uid, nct=OTHER)),
            ("decide", dict(uid=uid)),
            ("remove", dict(uid=uid)),
        ):
            with self.subTest(action=action, fields=fields), self.assertRaises(ValueError):
                ask(action, **fields)
        for changes in (
            dict(uid=None),
            dict(pmid="118"),
            dict(code=[]),
            dict(code="unknown"),
            dict(decision="reject"),
            dict(reviewer=" "),
            dict(reviewer="x" * 101),
            dict(rationale=None),
            dict(rationale="x" * 3001),
            dict(rationale="a\0b"),
        ):
            with self.subTest(fields=changes), self.assertRaises(ValueError):
                ask("decide", **(NOTE | dict(uid=uid) | changes))
        self.assertEqual(ask()["decisions"], [])
        self.assertEqual(len(ask()["history"]), 1)

    def test_damaged_saved_report_cannot_be_viewed_annotated_or_exported(self):
        uid = ask("run", basis=pair(), ai=False)["uid"]
        with archive.connection() as db:
            db.execute("DROP TRIGGER protect_integrity_runs_UPDATE")
            db.execute("UPDATE integrity_runs SET report='{}'")
        for action in ("view", "decide", "download"):
            with self.subTest(action=action), self.assertRaises(ValueError):
                ask(action, uid=uid, **NOTE)
