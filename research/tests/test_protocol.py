"""Offline publication-to-registration comparisons using isolated synthetic records."""

import base64
from hashlib import sha256
import json
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from xml.sax.saxutils import escape

from lens import amendments, archive, corpus, protocol


NCT = "NCT12345678"
OTHER = "NCT87654321"
PMID = "117"
TEXT = f"Trial {NCT}. The primary outcome was 28-day mortality."
EARLY = "2020-03-01"
LATE = "2021-01-02"


def outcome(measure="Mortality", days=28, description=""):
    return {"measure": measure, "timeFrame": f"{days} days", "description": description}


def study(nct=NCT, posted=LATE, reference=None):
    data = {
        "identificationModule": {"nctId": nct, "briefTitle": "Synthetic trial"},
        "statusModule": {
            "studyFirstPostDateStruct": {"date": EARLY, "type": "ACTUAL"},
            "lastUpdatePostDateStruct": {"date": posted, "type": "ACTUAL"},
            "startDateStruct": {"date": "2020-03-15", "type": "ACTUAL"},
            "primaryCompletionDateStruct": {"date": "2020-08-01", "type": "ESTIMATED"},
        },
        "designModule": {"designInfo": {"maskingInfo": {"masking": "NONE"}}},
        "outcomesModule": {
            "primaryOutcomes": [outcome()],
            "secondaryOutcomes": [outcome("Clinical status", 14)],
        },
        "eligibilityModule": {"eligibilityCriteria": "Adults aged 18 years or older."},
    }
    if reference:
        data["referencesModule"] = {"references": [{"type": reference, "pmid": PMID}]}
    return {"protocolSection": data}


def trial(record=None):
    data = record or study()
    nct = data["protocolSection"]["identificationModule"]["nctId"]
    with patch("lens.registry.fetch", return_value=archive.encode(data).encode()):
        return corpus.acquire(nct)["item"]


def paper(text=TEXT, pmid=PMID):
    xml = f"""<PubmedArticleSet><PubmedArticle><MedlineCitation>
       <PMID>{pmid}</PMID><Article><ArticleTitle>Trial</ArticleTitle>
       <Abstract><AbstractText>{escape(text)}</AbstractText></Abstract>
       </Article></MedlineCitation></PubmedArticle></PubmedArticleSet>"""
    with patch("lens.publications.fetch", return_value=xml.encode()):
        return corpus.acquire(pmid)["item"]


def request(action, **fields):
    return protocol.dispatch({"action": action, "pmid": PMID, "nct": NCT, **fields})


def save(**fields):
    return request(
        "save", **{"article": 1, "registry": 1, "selection": "v1", "baseline": "", **fields}
    )


class ProtocolReviewTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"LENS_DATA_DIR": directory}))
        self.enterContext(
            patch("socket.getaddrinfo", side_effect=AssertionError("Unexpected network lookup"))
        )

    def test_exact_identifiers_and_missing_registration(self):
        paper()
        self.assertEqual(request("index")["items"], [])
        self.assertEqual(request("index")["missing"][0]["nct"], NCT)
        trial(study(OTHER, reference="RESULT"))
        self.assertEqual(request("index")["items"], [])
        with self.assertRaises(ValueError):
            save(nct=OTHER)
        trial()
        index = request("index")
        self.assertEqual(index["missing"], [])
        self.assertEqual(len(index["items"]), 1)
        self.assertEqual(index["items"][0]["link"], "Trial ID in article")
        paper(f"References {NCT} and {OTHER}.")
        linked = request("index")["items"]
        self.assertEqual(len(linked), 2)
        self.assertTrue(all("Multiple" in entry["link"] for entry in linked))

    def test_only_results_references_support_an_unlabelled_report(self):
        paper("No trial number appears in this citation.")
        trial(study(reference="BACKGROUND"))
        self.assertFalse(request("index")["items"])
        with self.assertRaises(ValueError):
            save()
        trial(study(reference="RESULT"))
        result = save(registry=2, selection="v2")
        self.assertEqual(result["report"]["link"], "Result listed by registry")
        for check in result["report"]["checks"]:
            self.assertEqual(check["state"], "unclear")
            self.assertFalse(check["publication"])

    def test_field_and_passage_provenance(self):
        doc = paper(TEXT + " This was an open-label trial.")
        reg = trial()
        self.assertIsNone(request("view")["report"])
        result = save()
        report = result["report"]
        self.assertEqual(report["assets"], doc["assets"])
        self.assertEqual(report["trial"], reg["history"][0])
        self.assertEqual(report["paper"], doc["history"][0])
        self.assertEqual(result["uid"], sha256(archive.encode(report).encode()).hexdigest())
        self.assertEqual(report["selected"]["hash"], reg["assets"][0]["hash"])
        self.assertEqual(report["selected"]["posted"], LATE)
        self.assertEqual(report["first_posted"], EARLY)
        self.assertEqual(report["started"], "2020-03-15")
        self.assertEqual(report["completed"], "")
        self.assertIsNone(report["baseline"])
        self.assertEqual(report["differences"], [])
        checks = {c["topic"]: c for c in report["checks"]}
        self.assertEqual(checks["outcome"]["state"], "aligned")
        self.assertEqual(
            checks["outcome"]["publication"],
            [{"locator": "abstract", "text": "The primary outcome was 28-day mortality."}],
        )
        self.assertEqual(
            checks["outcome"]["registry"][0]["locator"],
            "protocolSection.outcomesModule.primaryOutcomes[0].measure",
        )
        self.assertEqual(checks["masking"]["state"], "aligned")
        self.assertEqual(checks["population"]["state"], "unclear")
        self.assertEqual(checks["exclusions"]["state"], "unclear")

    def test_unlocatable_evidence_prevents_saving(self):
        trial()
        paper()
        for side, locator in (
            ("registry", "protocolSection.outcomesModule.primaryOutcomes[0].measure"),
            ("registry", "protocolSection.outcomesModule.primaryOutcomes[8].measure"),
            ("publication", "abstract"),
            ("publication", "body/nonexistent"),
        ):
            check = {"registry": [], "publication": []}
            check[side] = [{"locator": locator, "text": "This passage is absent."}]
            with (
                self.subTest(side=side, locator=locator),
                patch("lens.outcomes.compare", return_value=[check]),
                self.assertRaises(ValueError),
            ):
                save()
        self.assertIsNone(request("view")["report"])

    def test_imported_history_pin_and_role_timing_changes(self):
        trial()
        trial(study(OTHER))
        paper()
        archived = study(posted=EARLY)
        old = archived["protocolSection"]
        old["outcomesModule"] = {
            "primaryOutcomes": [outcome("Clinical status", 7)],
            "secondaryOutcomes": [outcome()],
        }
        old["designModule"]["designInfo"]["maskingInfo"] = {
            "masking": "DOUBLE",
            "whoMasked": ["PARTICIPANT", "CARE_PROVIDER"],
        }
        old["eligibilityModule"]["eligibilityCriteria"] = "Minimum age 21."
        raw = json.dumps(archived, indent=2).encode()
        digest = sha256(raw).hexdigest()
        self.assertTrue(request("history", data=base64.b64encode(raw).decode())["ok"])
        self.assertEqual(base64.b64decode(request("file", digest=digest)["bytes"]), raw)
        self.assertEqual({e["token"] for e in request("view")["editions"]}, {"v1", digest})
        with self.assertRaises(ValueError):
            request("file", nct=OTHER, digest=digest)
        older = save(selection=digest)
        self.assertEqual(older["report"]["selected"]["hash"], digest)
        check = older["report"]["checks"][0]
        self.assertEqual(check["state"], "review")
        self.assertIn("secondary", check["summary"])
        self.assertNotIn("switch", check["summary"].lower())
        updated = save(baseline=digest)
        self.assertNotEqual(updated["uid"], older["uid"])
        report = updated["report"]
        self.assertEqual(report["checks"][0]["state"], "aligned")
        self.assertEqual(report["baseline"]["hash"], digest)
        changes = {c["field"]: c for c in report["differences"]}
        self.assertEqual(set(changes), {"Role", "Role + Time frame", "Masking", "Eligibility"})
        self.assertEqual(changes["Role"]["before"]["role"], "secondary")
        self.assertEqual(changes["Role"]["after"]["role"], "primary")
        self.assertEqual(changes["Role + Time frame"]["before"]["time"], "7 days")
        self.assertEqual(changes["Role + Time frame"]["after"]["time"], "14 days")
        with self.assertRaises(ValueError):
            save(baseline="v1", selection=digest)

    def test_registry_revisions_require_earlier_distinct_posting_day(self):
        paper()
        trial(study(posted=EARLY))
        late = study()
        late["protocolSection"]["outcomesModule"]["primaryOutcomes"] = [outcome(days=14)]
        trial(late)
        trial()
        diff = save(registry=2, selection="v2", baseline="v1")["report"]
        self.assertEqual(diff["differences"][0]["field"], "Time frame")
        self.assertEqual(diff["checks"][0]["state"], "review")
        for baseline in ("v2", "v3"):
            with self.assertRaises(ValueError):
                save(registry=3, selection="v3", baseline=baseline)

    def test_preserve_old_pair_when_a_citation_loses_the_link(self):
        trial()
        paper()
        previous = save()
        paper("No registration number provided.")
        self.assertEqual(request("index")["items"][0]["link"], "Historical link only")
        with self.assertRaises(ValueError):
            save(article=2)
        self.assertEqual(request("view", uid=previous["uid"])["report"], previous["report"])

    def test_decisions_are_append_only_and_scoped_to_one_comparison(self):
        trial()
        paper()
        original = save()
        uid = original["uid"]
        self.assertEqual(save()["uid"], uid)

        def record(decision, rationale):
            return request(
                "decide",
                uid=uid,
                position=1,
                decision=decision,
                reviewer=" Reviewer ",
                rationale=rationale,
            )

        record("defer", "Awaiting dated sources")
        history = record("dismiss", "Explained by the dated plan")["decisions"]
        self.assertEqual([x["decision"] for x in history], ["dismiss", "defer"])
        self.assertEqual(history[1]["rationale"], "Awaiting dated sources")
        self.assertEqual(history[0]["reviewer"], "Reviewer")
        paper(TEXT.replace("28-day", "14-day"))
        update = save(article=2)
        self.assertNotEqual(update["uid"], uid)
        self.assertEqual(update["decisions"], [])
        earlier = request("view", uid=uid)
        self.assertEqual(earlier["decisions"], history)
        self.assertEqual(earlier["report"], original["report"])
        with archive.connection() as db:
            for table, field in (
                ("protocol_decisions", "decision"),
                ("protocol_reviews", "report"),
            ):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(f"DELETE FROM {table}")
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(f"UPDATE {table} SET {field}='altered'")

    def test_unchanged_refresh_preserves_report_identity_and_decisions(self):
        trial()
        paper()
        original = save()
        request(
            "decide",
            uid=original["uid"],
            position=1,
            decision="defer",
            reviewer="Reviewer",
            rationale="Awaiting the analysis plan",
        )
        refreshed_paper = paper()
        refreshed_trial = trial()
        self.assertEqual((refreshed_paper["revision"], refreshed_trial["revision"]), (1, 1))
        same = save()
        self.assertEqual(same["uid"], original["uid"])
        self.assertEqual(same["report"], original["report"])
        self.assertEqual(len(same["runs"]), 1)
        self.assertEqual([d["decision"] for d in same["decisions"]], ["defer"])

    def test_invalid_decisions_and_cross_pair_pins(self):
        trial()
        paper()
        paper(TEXT, pmid="118")
        uid = save()["uid"]
        valid = {
            "uid": uid,
            "position": 1,
            "decision": "confirm",
            "reviewer": "Reviewer",
            "rationale": "Verified",
        }
        for change in (
            {"pmid": "118"},
            {"uid": "0" * 64},
            {"position": False},
            {"position": 0},
            {"position": 100},
            {"reviewer": " "},
            {"decision": "reject"},
            {"rationale": " "},
            {"rationale": "x" * 3001},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                request("decide", **{**valid, **change})
        with self.assertRaises(ValueError):
            request("view", pmid="118", uid=uid)
        self.assertEqual(request("view", uid=uid)["decisions"], [])

    def test_reject_invalid_source_pins_before_writing(self):
        trial()
        paper()
        for options in (
            {"article": True},
            {"registry": False},
            {"article": "1"},
            {"registry": 0},
            {"registry": 99},
            {"article": 99},
            {"nct": "nct12345678"},
            {"pmid": "000"},
            {"selection": "v0"},
            {"selection": "v99"},
            {"selection": "a" * 64},
            {"baseline": "v2"},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                save(**options)
        self.assertFalse(request("view")["runs"])


class RegistrationDiffTests(unittest.TestCase):
    def test_unchanged_arm_specific_and_duplicate_measures_do_not_create_amendments(self):
        first = outcome(description="Arm A")
        second = outcome(description="Arm B")

        def reg(items):
            return {"outcomesModule": {"primaryOutcomes": items}}

        old = reg([first, second, second])
        new = reg([second, first, second])
        self.assertEqual(amendments.changes(old, new), [])

    def test_ambiguous_measure_does_not_imply_a_switch(self):
        old = {"outcomesModule": {"primaryOutcomes": [outcome(days=7), outcome(days=14)]}}
        new = {"outcomesModule": {"secondaryOutcomes": [outcome(days=28)]}}
        differences = amendments.changes(old, new)
        self.assertEqual(len(differences), 3)
        self.assertEqual(
            {d["field"] for d in differences}, {"Only in earlier record", "Only in selected record"}
        )
        self.assertTrue(all(d["before"] is None or d["after"] is None for d in differences))

    def test_word_spacing_and_order_only_changes_do_not_trigger(self):
        old = study()["protocolSection"]
        new = study()["protocolSection"]
        new["outcomesModule"]["primaryOutcomes"][0]["measure"] = "  MORTALITY  "
        new["eligibilityModule"]["eligibilityCriteria"] = "  Adults aged 18 years   or older.  "
        self.assertEqual(amendments.changes(old, new), [])

    def test_imprecise_estimated_or_invalid_dates_stay_unknown(self):
        for day in ("2020", "2020-05", "2020-02-31"):
            reg = study(posted=day)["protocolSection"]
            self.assertEqual(amendments.posted(reg, "lastUpdatePostDateStruct"), "")
        self.assertEqual(
            amendments.posted(study()["protocolSection"], "primaryCompletionDateStruct"), ""
        )
