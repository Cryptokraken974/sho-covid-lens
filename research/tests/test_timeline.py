"""Historical views, published editions and retrospective judgments on disposable archives."""

from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

from lens import archive, chronology, synthesis, timeline

if __package__:
    from .test_questions import FIRST, SECOND, extraction, save
else:
    from test_questions import FIRST, SECOND, extraction, save


MORTALITY = "hcq-mortality"
IVERMECTIN = "ivermectin-recovery"
CUTOFF = "2021-01-01"
GUIDELINE = "who-hcq-treatment-guideline"


def ask(action="view", claim=MORTALITY, **kwargs):
    return timeline.dispatch(dict(action=action, claim=claim, **kwargs))


def at(day=CUTOFF, claim=MORTALITY):
    return ask(claim=claim, as_of=day)


def pin(action="save", day=CUTOFF, claim=MORTALITY, **kwargs):
    return ask(action, claim, as_of=day, basis=at(day, claim)["uid"], **kwargs)


def ids(entries):
    return [e["id"] for e in entries]


def statement(**changes):
    value = dict(
        institution="Test agency",
        date="2020-12-01",
        kind="statement",
        title="Synthetic evidence review",
        summary="The agency reported the result.",
        scope="Adults in hospital",
        url="https://example.org/report",
        locator="Section 1, paragraph 2",
        reviewer="Test reviewer",
        confirmed=True,
        claims=[MORTALITY],
        previous=None,
    )
    return dict(value, **changes)


def appraisal(**changes):
    value = dict(
        reviewer="A",
        reason="The result is relevant to hospitalized adults.",
        counterpoint="The statement covers a broader population.",
        fit="mixed",
        strength="low",
        sources=["recovery-final", "orchid-final"],
    )
    return dict(value, **changes)


class TimelineTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"LENS_DATA_DIR": directory}))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("Network lookup")))

    def test_inclusive_day_separates_announcements_from_paper_results(self):
        start = at(chronology.START)
        self.assertFalse(start["report"]["records"])
        self.assertFalse(start["report"]["statements"])
        self.assertNotIn("recovery-final", archive.encode(start["report"]))
        self.assertIn("recovery-final", ids(start["later"]))
        self.assertFalse(at("2020-06-04")["report"]["records"])
        view = at("2020-06-05")
        self.assertEqual(ids(view["report"]["records"]), ["recovery-announcement"])
        self.assertIsNone(view["report"]["records"][0]["result"])
        self.assertEqual(view["report"]["active"], [])
        self.assertTrue(all(r["date"] > "2020-06-05" for r in view["later"]))
        self.assertIn("orchid-announcement", ids(at("2020-06-20")["report"]["records"]))

    def test_preprint_and_final_use_only_the_counts_available_by_that_date(self):
        early = at("2020-10-07")["report"]
        self.assertEqual(early["active"], ["recovery-preprint"])
        version = next(r for r in early["records"] if r["id"] == "recovery-preprint")
        self.assertEqual(version["result"]["treatment_events"], 418)
        self.assertNotIn("recovery-final", archive.encode(early))
        publication = at("2020-10-08")["report"]
        self.assertEqual(publication["active"], ["recovery-final"])
        final = next(r for r in publication["records"] if r["id"] == "recovery-final")
        self.assertEqual(final["replaces"], "recovery-preprint")
        self.assertEqual(final["result"]["treatment_events"], 421)
        self.assertEqual(at("2020-11-09")["report"]["active"], ["recovery-final", "orchid-final"])
        self.assertNotIn("boulware-final", ids(at()["report"]["records"]))

    def test_correction_changes_edition_once_and_preserves_earlier_estimate(self):
        self.assertEqual(at("2022-12-15", IVERMECTIN)["report"]["active"], ["activ-preprint"])
        before = at("2024-05-15", IVERMECTIN)["report"]
        self.assertEqual(before["active"], ["activ-original"])
        self.assertNotIn("activ-notice", archive.encode(before))
        self.assertNotIn("activ-updated", archive.encode(before))
        after = at("2024-05-16", IVERMECTIN)["report"]
        self.assertEqual(after["active"], ["activ-updated"])
        records = {r["id"]: r for r in after["records"]}
        self.assertEqual(records["activ-notice"]["applies_to"], "activ-original")
        self.assertEqual(records["activ-updated"]["replaces"], "activ-original")
        for key, n, upper in (("activ-original", 1206, 1.13), ("activ-updated", 1432, 1.12)):
            value = records[key]["result"]
            self.assertEqual(value["treatment_n"] + value["control_n"], n)
            self.assertEqual(value["high"], upper)
        self.assertEqual(
            next(r for r in before["records"] if r["id"] == "activ-original"),
            records["activ-original"],
        )

    def test_public_retraction_dates_are_not_backdated_to_the_article(self):
        for claim, study, first, before, notice in (
            ("registry-mortality", "mehra", "2020-05-22", "2020-06-03", "2020-06-04"),
            ("hcq-clearance", "gautret", "2020-03-20", "2024-12-25", "2024-12-26"),
        ):
            with self.subTest(claim=claim):
                paper = study + "-article"
                early = at(first, claim)["report"]
                self.assertEqual(early["active"], [paper])
                self.assertNotIn("retracted", archive.encode(early).lower())
                self.assertIsNone(early["records"][0]["result"])
                interim = at(before, claim)["report"]
                self.assertTrue(any(r["kind"] == "concern" for r in interim["records"]))
                self.assertNotIn(study + "-notice", ids(interim["records"]))
                released = at(notice, claim)["report"]
                self.assertNotIn(paper, released["active"])
                self.assertIn(paper, ids(released["records"]))
                self.assertIn(study + "-notice", ids(released["records"]))

    def test_ambiguous_editions_and_correction_without_replacement_cannot_be_selected(self):
        report = at("2024-05-16", IVERMECTIN)["report"]
        rows = [r for r in report["records"] if r["id"] != "activ-updated"]
        self.assertFalse(chronology.project(report["claim"], report["as_of"], rows, [])["active"])
        publication = at("2020-10-08")["report"]
        rows = [dict(r, replaces=None) for r in publication["records"]]
        self.assertFalse(
            chronology.project(publication["claim"], publication["as_of"], rows, [])["active"]
        )

    def test_trial_regulatory_and_guideline_series_remain_distinct(self):
        june = at("2020-06-03")["report"]["statements"]
        self.assertIn("who-solidarity-pause", ids(june))
        self.assertIn("who-solidarity-resume", ids(june))
        self.assertNotIn("who-solidarity-stop", ids(june))
        self.assertNotIn("fda-hcq-revocation", ids(june))
        dec = {s["id"]: s for s in at()["report"]["statements"]}
        self.assertEqual(dec["who-solidarity-stop"]["previous"], "who-solidarity-resume")
        self.assertEqual(dec["who-solidarity-stop"]["kind"], "trial")
        self.assertEqual(dec[GUIDELINE]["kind"], "recommendation")
        self.assertIsNone(dec[GUIDELINE]["previous"])
        self.assertEqual(dec["fda-hcq-revocation"]["previous"], "fda-hcq-authorization")
        self.assertEqual(dec["fda-hcq-authorization"]["date"], "2020-03-30")
        self.assertEqual(dec["fda-hcq-heart-rhythm"]["kind"], "statement")
        self.assertNotIn(GUIDELINE, ids(at(CUTOFF, "hcq-prevention")["report"]["statements"]))
        first = at("2021-03-31", IVERMECTIN)["report"]
        self.assertEqual(ids(first["statements"]), ["who-ivermectin-trials"])
        self.assertFalse(first["records"])
        later = at("2023-11-10", IVERMECTIN)["report"]
        self.assertEqual(later["statements"][-1]["previous"], "who-ivermectin-trials")

    def test_calendar_and_source_validation(self):
        self.assertEqual(chronology.day("2020-02-29"), "2020-02-29")
        for value in (
            "2019-11-30",
            "2021-02-29",
            "2020-1-01",
            "2020-01",
            "2020-03-30T12:00Z",
            "9999-12-31",
            1,
        ):
            with self.subTest(day=value), self.assertRaises(ValueError):
                at(value)
        for link in (
            "http://example.org",
            "https:///empty",
            "https://a:b@example.org",
            "https://a@b",
            "https://x:70000",
            "https://a b",
            "https://a\\b",
            "javascript:void(0)",
        ):
            with self.subTest(link=link), self.assertRaises(ValueError):
                ask("add", statement=statement(url=link))
        for bad in (
            dict(confirmed=1),
            dict(reviewer=" "),
            dict(kind="verdict"),
            dict(claims=[]),
            dict(claims=[IVERMECTIN]),
            dict(claims=[MORTALITY, MORTALITY]),
            dict(claims=[MORTALITY, "unknown"]),
            dict(title="x" * 131),
            dict(locator=""),
            dict(extra=True),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ask("add", statement=statement(**bad))
        self.assertFalse(any(s["reviewer"] for s in at()["all_statements"]))

    def test_curated_edition_requires_verified_release_and_unique_identity(self):
        original = chronology.read
        releases = original("releases")

        def fake(name):
            return releases if name == "releases" else original(name)

        with patch.object(chronology, "read", side_effect=fake):
            final = releases["recovery-final"]
            for change in (
                dict(date="2020-09-20"),
                dict(kind="preprint"),
                dict(url="http://example.org"),
            ):
                with (
                    self.subTest(change=change),
                    patch.dict(final, change),
                    self.assertRaises(ValueError),
                ):
                    at()
            with patch.dict(final, date=None):
                missing = at()
                self.assertNotIn("recovery-final", ids(missing["report"]["records"]))
                self.assertFalse(
                    next(r for r in missing["undated"] if r["id"] == "recovery-final")["can_date"]
                )
        announcements = original("announcements")
        with patch.object(
            chronology,
            "read",
            side_effect=lambda name: announcements + [announcements[0]]
            if name == "announcements"
            else original(name),
        ):
            with self.assertRaises(ValueError):
                at()

    def test_statement_deduplication_and_series_rules(self):
        first = ask("add", statement=statement(title="  First version  "))
        self.assertEqual(first, ask("add", statement=statement(title="First version")))
        next_item = statement(date="2020-12-02", previous=first["id"], title="Revision")
        for change in (
            dict(date="2020-12-01"),
            dict(date="2020-11-30"),
            dict(institution="Other"),
            dict(previous="no-such-id"),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                ask("add", statement=dict(next_item, **change))
        with self.assertRaises(ValueError):
            ask("add", IVERMECTIN, statement=dict(next_item, claims=[IVERMECTIN]))
        second = ask("add", statement=next_item)
        self.assertEqual(second, ask("add", statement=next_item))
        with self.assertRaises(ValueError):
            ask("add", statement=dict(next_item, title="Fork"))
        items = [s for s in at()["report"]["statements"] if s["reviewer"]]
        self.assertEqual(ids(items), [first["id"], second["id"]])
        self.assertEqual(items[1]["series"], items[0]["series"])
        self.assertEqual(items[1]["previous"], first["id"])
        self.assertNotIn(second["id"], ids(at(first["date"])["report"]["statements"]))

    def test_backfill_changes_only_affected_cutoffs_and_preserves_snapshot(self):
        start = pin()
        uid = start["uid"]
        ask("add", statement=statement(date="2021-01-02"))
        ask("add", IVERMECTIN, statement=statement(claims=[IVERMECTIN]))
        self.assertEqual(pin()["uid"], uid)
        self.assertFalse(ask(uid=uid)["stale"])
        earlier = ask("add", statement=statement(date=CUTOFF))
        current = at()
        self.assertIn(earlier["id"], ids(current["report"]["statements"]))
        self.assertFalse(current["saved"])
        self.assertNotEqual(current["uid"], uid)
        archived = ask(uid=uid)
        self.assertTrue(archived["stale"])
        self.assertEqual(archived["report"], start["report"])
        self.assertEqual(json.loads(ask("download", uid=uid)["payload"])["report"], start["report"])
        for action in ("save", "appraise"):
            with self.assertRaises(ValueError):
                ask(action, as_of=CUTOFF, basis=uid, statement=GUIDELINE, appraisal=appraisal())
        self.assertEqual(len(pin()["history"]), 2)

    def test_snapshot_identity_export_and_append_only_appraisals(self):
        view = at()
        self.assertFalse(view["saved"])
        with self.assertRaises(ValueError):
            ask("download", uid=view["uid"])
        decision = pin("appraise", statement=GUIDELINE, appraisal=appraisal())
        uid = decision["uid"]
        self.assertEqual(uid, sha256(archive.encode(view["report"]).encode()).hexdigest())
        self.assertEqual(pin(), decision)
        second = pin(
            "appraise", statement=GUIDELINE, appraisal=appraisal(reviewer="B", fit="challenges")
        )
        self.assertEqual(second["uid"], uid)
        self.assertEqual(second["report"], view["report"])
        self.assertEqual(len(second["history"]), 1)
        self.assertEqual([x["reviewer"] for x in second["appraisals"]], ["B", "A"])
        self.assertTrue(
            all(x["uid"] == uid and x["statement"] == GUIDELINE for x in second["appraisals"])
        )
        later = pin(day="2021-01-02")
        self.assertNotEqual(later["uid"], uid)
        self.assertFalse(later["appraisals"])
        self.assertEqual(later["history"][1]["appraisals"], second["appraisals"])
        self.assertFalse(ask(claim=IVERMECTIN)["history"])
        exported = ask("download", uid=uid)["payload"]
        self.assertEqual(
            exported,
            archive.encode(dict(report=view["report"], uid=uid, appraisals=second["appraisals"])),
        )

    def test_reject_future_wrong_question_superseded_or_retracted_sources(self):
        for day, claim, stmt, source in (
            ("2020-06-15", MORTALITY, "fda-hcq-revocation", "recovery-preprint"),
            (CUTOFF, MORTALITY, GUIDELINE, "recovery-preprint"),
            (CUTOFF, MORTALITY, GUIDELINE, "boulware-final"),
            (CUTOFF, "registry-mortality", GUIDELINE, "mehra-article"),
            ("2024-05-16", IVERMECTIN, "who-ivermectin-trials", "activ-original"),
        ):
            with self.subTest(claim=claim, source=source), self.assertRaises(ValueError):
                pin("appraise", day, claim, statement=stmt, appraisal=appraisal(sources=[source]))
            self.assertFalse(at(day, claim)["history"])
        with self.assertRaises(ValueError):
            pin("appraise", "2020-12-16", statement=GUIDELINE, appraisal=appraisal())
        with self.assertRaises(ValueError):
            pin("appraise", statement="who-ivermectin-trials", appraisal=appraisal())
        self.assertFalse(at()["history"])

    def test_require_judgment_reason_counterpoint_and_appropriate_sources(self):
        for changes in (
            dict(reviewer=" "),
            dict(counterpoint=""),
            dict(reason=""),
            dict(fit="true"),
            dict(strength="proven"),
            dict(sources=["orchid-final"] * 2),
            dict(sources=[]),
            dict(sources="orchid-final"),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                pin("appraise", statement=GUIDELINE, appraisal=appraisal(**changes))
        self.assertFalse(at()["history"])
        evidence_gap = appraisal(fit="insufficient", sources=[])
        with self.assertRaises(ValueError):
            pin(
                "appraise",
                "2021-03-31",
                IVERMECTIN,
                statement="who-ivermectin-trials",
                appraisal=evidence_gap,
            )
        gap = pin(
            "appraise",
            "2021-03-31",
            IVERMECTIN,
            statement="who-ivermectin-trials",
            appraisal=dict(evidence_gap, strength="unassessed"),
        )
        self.assertFalse(gap["appraisals"][0]["sources"])

    def test_request_pins_must_match_claim_day_and_operation(self):
        uid = pin()["uid"]
        for command in (
            dict(action="view", claim="unknown"),
            dict(action="view", uid="no"),
            dict(action="view", uid=uid, as_of=CUTOFF),
            dict(action="view", claim=IVERMECTIN, uid=uid),
            dict(action="save", as_of=CUTOFF),
            dict(action="save", as_of="2021-01-02", basis=uid),
            dict(action="save", as_of=CUTOFF, basis=uid, uid=uid),
            dict(action="download"),
            dict(action="download", claim=IVERMECTIN, uid=uid),
            dict(action="delete", uid=uid),
        ):
            with self.subTest(command=command), self.assertRaises(ValueError):
                timeline.dispatch(command)

    def test_integrity_of_stored_snapshot_and_appraisal_target(self):
        uid = pin()["uid"]
        with archive.connection() as db:
            db.execute("DROP TRIGGER protect_timeline_snapshots_UPDATE")
            db.execute("UPDATE timeline_snapshots SET report='{}'")
        for action in ("view", "download"):
            with self.assertRaises(ValueError):
                ask(action, uid=uid)
        with self.assertRaises(ValueError):
            at()
        with self.assertRaises(ValueError):
            ask("appraise", as_of=CUTOFF, basis=uid, statement=GUIDELINE, appraisal=appraisal())
        with archive.connection() as db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM timeline_appraisals").fetchone()[0], 0
            )

    def test_integrity_of_saved_statement(self):
        ask("add", statement=statement())
        with archive.connection() as db:
            db.execute("DROP TRIGGER protect_timeline_statements_UPDATE")
            db.execute("UPDATE timeline_statements SET record='{}'")
        with self.assertRaisesRegex(ValueError, "integrity"):
            at()

    def manual(self):
        studies = []
        for i, nct in enumerate((FIRST, SECOND), start=11):
            trial = save(nct)
            paper = save(str(i), text="Trial " + nct)
            studies.append(extraction(paper, trial, nct, "primary"))
        question = dict(
            label="Events",
            topic="Drug",
            question="Do the rates differ?",
            population="Adults",
            outcome="Event",
            horizon="Day 7",
            direction="lower",
            reviewer="Extractor",
            rationale="Distinct trials with comparable outcomes.",
            confirmed=True,
            studies=studies,
        )
        claim = synthesis.dispatch(dict(action="create", question=question))["claim"]
        proof = dict(
            reviewer="Date reviewer",
            date="2021-03-12",
            url="https://example.org/issue",
            locator="Electronic publication date",
            source=studies[0]["id"],
            fingerprint=studies[0]["fingerprint"],
            confirmed=True,
        )
        return claim, proof

    def test_manual_edition_requires_date_proof_for_that_exact_snapshot(self):
        claim, proof = self.manual()
        start = pin("save", "2021-03-12", claim)
        self.assertEqual(ids(start["undated"]), ["11", "12"])
        self.assertFalse(start["report"]["records"])
        self.assertFalse(start["later"])
        for bad in (
            dict(fingerprint="0" * 64),
            dict(source="12"),
            dict(confirmed=False),
            dict(date="2021-03"),
            dict(locator=""),
            dict(url="http://example.org"),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ask("date", claim, publication=dict(proof, **bad))
        with self.assertRaises(ValueError):
            ask("date", MORTALITY, publication=proof)
        ask("date", claim, publication=proof)
        with self.assertRaises(ValueError):
            ask("date", claim, publication=proof)
        before = at("2021-03-11", claim)
        self.assertFalse(before["report"]["records"])
        self.assertEqual(ids(before["later"]), ["11"])
        release = pin("save", "2021-03-12", claim)
        self.assertTrue(ask(claim=claim, uid=start["uid"])["stale"])
        self.assertEqual(release["report"]["active"], ["11"])
        self.assertEqual(ids(release["undated"]), ["12"])
        row = release["report"]["records"][0]
        self.assertEqual(row["pin"]["fingerprint"], proof["fingerprint"])
        self.assertEqual(row["date_url"], proof["url"])
        self.assertEqual(row["result"]["treatment_events"], 6)
        save("11", text="Revised " + FIRST)
        current = at("2021-03-12", claim)
        self.assertFalse(current["report"]["active"])
        self.assertFalse(next(r for r in current["undated"] if r["id"] == "11")["can_date"])
        with self.assertRaises(ValueError):
            ask("date", claim, publication=proof)
        old = ask(claim=claim, uid=release["uid"])
        self.assertTrue(old["stale"])
        self.assertEqual(old["report"], release["report"])

    def test_tampering_with_date_proof_is_detected(self):
        claim, proof = self.manual()
        ask("date", claim, publication=proof)
        with archive.connection() as db:
            db.execute("DROP TRIGGER protect_timeline_dates_UPDATE")
            db.execute("UPDATE timeline_dates SET record='{}'")
        with self.assertRaisesRegex(ValueError, "integrity"):
            ask(claim=claim)

    def test_timeline_records_resist_update_delete_and_replace(self):
        claim, proof = self.manual()
        ask("date", claim, publication=proof)
        ask("add", statement=statement())
        pin("appraise", statement=GUIDELINE, appraisal=appraisal())
        with archive.connection() as db:
            for table in (
                "timeline_statements",
                "timeline_dates",
                "timeline_snapshots",
                "timeline_appraisals",
            ):
                for sql in (
                    f"UPDATE {table} SET rowid=rowid",
                    f"DELETE FROM {table}",
                    f"INSERT OR REPLACE INTO {table} SELECT * FROM {table}",
                ):
                    with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                        db.execute(sql)

    def test_cli_and_json_bridge_share_the_same_archive(self):
        def cli(*args, body="", code=0):
            with (
                patch.object(sys, "argv", ["timeline", *args]),
                patch.object(sys, "stdin", StringIO(body)),
                redirect_stdout(StringIO()) as output,
            ):
                self.assertEqual(timeline.main(), code)
                return json.loads(output.getvalue())

        saved = cli("save", MORTALITY, "--as-of", CUTOFF)
        self.assertEqual(cli("view", "--uid", saved["uid"]), saved)
        self.assertEqual(cli("bridge", body=json.dumps(dict(action="view", as_of=CUTOFF))), saved)
        self.assertIn("error", cli("bridge", body='{"action":"bogus"}'))
        self.assertIn("error", cli("view", "--as-of", "2020-02-31", code=1))
