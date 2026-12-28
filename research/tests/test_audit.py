"""Offline publication import, numerical replay and immutable evidence history."""

from hashlib import sha256
import json
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from lens import archive, audit, corpus, pubbug


PMID = "117"
CITATION = b"""<PubmedArticleSet><PubmedArticle>
<MedlineCitation><PMID>117</PMID><Article><ArticleTitle>Fixture</ArticleTitle>
<Abstract><AbstractText>Example</AbstractText></Abstract></Article></MedlineCitation>
<PubmedData><ArticleIdList><ArticleId IdType="pmc">PMC200</ArticleId>
</ArticleIdList></PubmedData></PubmedArticle></PubmedArticleSet>"""
TABLE = """<table-wrap id="t1"><label>Table 1</label><caption>Example</caption><table>
<tr><th>Outcome</th><th>Group (N=8)</th><th>P value</th><th>Risk ratio (95% CI)</th></tr>
<tr><td>First</td><td>3 (37.50%)</td><td>0.1</td><td>1.00 (0.50–1.80)</td></tr>
<tr><td>Second</td><td>3/6 (75.0%)</td><td>1.8</td><td>2.1 (0.90–1.5)</td></tr>
<tr><td>Missing</td><td>0/6</td><td>—</td><td/></tr></table></table-wrap>"""
ARTICLE = f"""<article><front><article-meta>
<article-id pub-id-type="pmid">117</article-id><article-id pub-id-type="pmc">200</article-id>
</article-meta></front><body><p>Synthetic results</p>{TABLE}</body></article>""".encode()


def collect(article=ARTICLE):
    with (
        patch("lens.publications.fetch", return_value=CITATION),
        patch("lens.corpus.fetch", return_value=article),
    ):
        return corpus.acquire(PMID)["item"]


def request(action, revision=1, **options):
    return audit.dispatch({"id": PMID, "action": action, "revision": revision, **options})


class NumericalAuditTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"LENS_DATA_DIR": directory}))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("Network lookup")))

    def test_import_to_audit_with_real_pubbug(self):
        doc = collect()
        result = request("run")
        report = result["report"]
        self.assertEqual(report["schema"], "covid-lens/numerical-v1")
        self.assertEqual(report["assets"], doc["assets"])
        self.assertEqual(report["source"], doc["history"][0])
        self.assertEqual(report["extractor"], doc["extractor"])
        self.assertEqual(report["tables"][0]["locator"], "table-wrap[1] #t1")
        summary = report["summary"]
        self.assertEqual(summary["version"], audit.VERSION)
        self.assertEqual(summary["pubbug_revision"], pubbug.REVISION)
        self.assertEqual(report["pubbug_sha256"], pubbug.SOURCE_SHA256)
        self.assertEqual((summary["replays"], summary["inconclusive"]), (2, 0))
        self.assertEqual((summary["matched"], summary["review"], summary["unassessed"]), (3, 3, 2))

        cells = {(c["row"], c["column"]): c for c in report["checks"]}
        good, bad, missing = (cells[r, 2] for r in (2, 3, 4))
        self.assertEqual((good["table"], good["raw"], good["computed"]), (1, "3 (37.50%)", "37.50"))
        self.assertIn({"row": 1, "column": 2, "text": "Group (N=8)"}, good["context"])
        self.assertEqual(
            good["proof"],
            {"inputs": [3, 8], "reported": "37.50", "method": "percent", "operator": "="},
        )
        self.assertFalse(good["pubbug"]["mismatch"])
        self.assertEqual(good["pubbug"]["result"], "37.5")
        self.assertEqual(
            (bad["basis"], bad["computed"], bad["state"]), ("inline", "50.0", "review")
        )
        self.assertEqual(bad["pubbug"]["formula"], "3 ÷ 6 × 100")
        self.assertTrue(bad["pubbug"]["mismatch"])
        self.assertEqual(missing["state"], "unassessed")
        self.assertIsNone(missing["computed"])
        self.assertIsNone(missing["pubbug"])
        self.assertEqual((cells[3, 3]["rule"], cells[3, 3]["state"]), ("p_value", "review"))
        self.assertEqual((cells[3, 4]["rule"], cells[3, 4]["state"]), ("interval", "review"))

    def test_rounding_alternatives_and_invalid_counts(self):
        values = ["1/16 (6.2%)", "54403/81144 (67.1%)", "1/0 (0%)", "3/2 (150%)"]
        table = {
            "label": "Table 1",
            "caption": "Example",
            "locator": "#t1",
            "rows": [["Group", "n (%)"]] + [["Example", v] for v in values],
        }
        _, checks, _ = audit.evaluate({"tables": [table]})
        tie, twice, zero, out_of_range = checks
        self.assertEqual((tie["computed"], tie["state"]), ("6.3", "review"))
        self.assertIn("halfway", tie["reason"].lower())
        self.assertFalse(tie["pubbug"]["mismatch"])
        self.assertEqual((twice["computed"], twice["state"]), ("67.0", "review"))
        self.assertTrue(twice["pubbug"]["mismatch"])
        self.assertIn("67.05%", twice["reason"])
        self.assertIn("double rounding", twice["reason"].lower())
        self.assertEqual(zero["state"], "unassessed")
        self.assertEqual(out_of_range["state"], "review")
        for item in (zero, out_of_range):
            self.assertIsNone(item["proof"])
            self.assertIsNone(item["pubbug"])

    def test_reruns_append_and_preserve_verifiable_reports(self):
        collect()
        first = request("run")
        second = request("run")
        ids = [second["uid"], first["uid"]]
        self.assertNotEqual(*ids)
        self.assertEqual([run["uid"] for run in second["history"]], ids)
        self.assertEqual(request("view")["uid"], ids[0])
        self.assertEqual(request("view", uid=ids[1])["report"], first["report"])
        self.assertEqual(second["report"]["checks"], first["report"]["checks"])
        for run in (first, second):
            canonical = json.dumps(
                run["report"], sort_keys=True, ensure_ascii=False, separators=(",", ":")
            )
            self.assertEqual(sha256(canonical.encode()).hexdigest(), run["uid"])
        with archive.connection() as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE numerical_runs SET report='{}'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM numerical_runs")

    def test_old_run_does_not_cover_an_updated_article(self):
        collect()
        original = request("run")
        revised = collect(ARTICLE.replace(b"75.0%", b"50.0%"))
        self.assertEqual(revised["revision"], 2)
        self.assertIsNone(audit.dispatch({"action": "index"})["items"][0]["audit"])
        self.assertIsNone(request("view", 2)["report"])
        with self.assertRaises(ValueError):
            request("view", 2, uid=original["uid"])
        new = request("run", 2)
        old = request("run", 1)
        self.assertEqual(old["source"]["revision"], 1)
        self.assertEqual(old["latest"]["revision"], 2)
        self.assertEqual(old["report"]["source"], original["report"]["source"])
        self.assertNotEqual(new["source"]["fingerprint"], old["source"]["fingerprint"])
        self.assertEqual(new["report"]["summary"]["review"], 2)
        self.assertEqual(old["report"]["summary"]["review"], 3)
        self.assertEqual(audit.index()["items"][0]["audit"]["uid"], new["uid"])

    def test_no_tables_leaves_no_audit(self):
        collect(ARTICLE.replace(TABLE.encode(), b""))
        with self.assertRaisesRegex(ValueError, "no extracted"):
            request("run")
        self.assertEqual(request("view")["history"], [])

    def test_unsupported_table_records_no_matches_or_replays(self):
        prose = b"<table-wrap><table><tr><td>Qualitative description</td></tr></table></table-wrap>"
        collect(ARTICLE.replace(TABLE.encode(), prose))
        with patch("lens.pubbug.replay") as replay:
            report = request("run")["report"]
        replay.assert_not_called()
        self.assertEqual(len(report["tables"]), 1)
        self.assertEqual(report["checks"], [])
        self.assertEqual(report["summary"]["matched"], 0)

    def test_corrupted_source_stops_before_calculation(self):
        with archive.connection() as db:
            db.execute(
                "INSERT INTO objects VALUES (?, ?)", (sha256(ARTICLE).hexdigest(), b"damaged")
            )
        collect()
        with patch("lens.pubbug.replay") as replay, self.assertRaisesRegex(ValueError, "Integrity"):
            request("run")
        replay.assert_not_called()
        self.assertIsNone(audit.index()["items"][0]["audit"])

    def test_different_extraction_never_runs_against_old_grid(self):
        collect()
        with (
            patch("lens.audit.extract_jats", return_value={"tables": []}),
            self.assertRaisesRegex(ValueError, "reproduced"),
        ):
            request("run")
        self.assertIsNone(request("view")["report"])

    def test_corrupted_audit_is_not_read(self):
        collect()
        uid = "0" * 64
        with archive.connection() as db:
            db.execute(
                "INSERT INTO numerical_runs VALUES (?,?,?,?,?,?)",
                (uid, PMID, 1, "2024-01-01", "{}", "{}"),
            )
        with self.assertRaisesRegex(ValueError, "integrity"):
            request("view", uid=uid)

    def test_failed_replay_is_visible_and_local_calculations_survive(self):
        collect()
        with patch("lens.pubbug.shutil.which", return_value=None):
            report = request("run")["report"]
        self.assertEqual(report["summary"]["inconclusive"], 2)
        good = report["checks"][0]
        self.assertEqual(good["computed"], "37.50")
        self.assertTrue(good["pubbug"]["inconclusive"])
        self.assertTrue(good["pubbug"]["error"])

    def test_limits_are_explicit_and_oversized_report_is_never_saved(self):
        collect()
        with patch.object(audit, "MAX_REPORT", 1), self.assertRaises(ValueError):
            request("run")
        self.assertEqual(request("view")["history"], [])
        with patch.object(audit, "MAX_CHECKS", 1):
            report = request("run")["report"]
        self.assertTrue(report["summary"]["limited"])
        self.assertEqual(len(report["checks"]), 1)

    def test_invalid_requests(self):
        collect()
        valid = {"action": "run", "id": PMID, "revision": 1}
        for data in (
            None,
            {},
            {"action": "run", "id": PMID},
            {**valid, "id": "https://example.com"},
            {**valid, "id": 117},
            {**valid, "action": "update"},
            {**valid, "uid": "a" * 64},
            {**valid, "action": "view", "uid": "not-a-digest"},
            *({**valid, "revision": rev} for rev in (True, 0, -1, 2, "1", 2**31)),
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                audit.dispatch(data)
        self.assertEqual(request("view")["history"], [])
