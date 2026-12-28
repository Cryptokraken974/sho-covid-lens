"""Exercise the API dispatcher, extraction and real SQLite archive without network access."""

import base64
from hashlib import sha256
import json
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from lens import archive, corpus


PMID = "1234"
CITATION = b"""<PubmedArticleSet><PubmedArticle>
<MedlineCitation><PMID>1234</PMID><Article><ArticleTitle>Example</ArticleTitle>
<Abstract><AbstractText>Indexed abstract</AbstractText></Abstract></Article></MedlineCitation>
<PubmedData><ArticleIdList><ArticleId IdType="pmc">PMC5678</ArticleId>
<ArticleId IdType="doi">10.1234/EXAMPLE</ArticleId></ArticleIdList></PubmedData>
</PubmedArticle></PubmedArticleSet>"""
ARTICLE = b"""<OAI-PMH><responseDate>2024-01-01</responseDate><GetRecord><record><metadata>
<article><front><article-meta>
<article-id pub-id-type="pmid">1234</article-id><article-id pub-id-type="pmc">5678</article-id>
<article-id pub-id-type="doi">10.1234/example</article-id>
<abstract><p>Article abstract</p></abstract></article-meta></front>
<body><sec><title>Results</title><p>First version</p>
<table-wrap><table><tr><td>12</td></tr></table></table-wrap></sec></body>
</article></metadata></record></GetRecord></OAI-PMH>"""


def request(action, key=PMID, **params):
    return corpus.dispatch({"action": action, "id": key, **params})


class CorpusTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        override = patch.dict(os.environ, {"LENS_DATA_DIR": directory.name})
        override.start()
        self.addCleanup(override.stop)
        for provider in ("publications", "corpus", "registry"):
            mock = patch(f"lens.{provider}.fetch")
            setattr(self, provider, mock.start())
            self.addCleanup(mock.stop)
        self.publications.return_value = CITATION
        self.corpus.return_value = ARTICLE

    def test_import_refresh_and_offline_history(self):
        self.assertEqual(request("list")["items"], [])
        first = request("import")
        self.assertTrue(first["changed"])
        item = first["item"]
        self.assertEqual(item["coverage"], "full_text")
        self.assertEqual(item["abstract"], "Indexed abstract")
        self.assertEqual(item["article_abstract"], "Article abstract")
        self.assertEqual(item["tables"][0]["rows"], [["12"]])
        self.assertEqual(
            {a["kind"]: a["hash"] for a in item["assets"]},
            {"article": sha256(ARTICLE).hexdigest(), "citation": sha256(CITATION).hexdigest()},
        )
        self.corpus.return_value = ARTICLE.replace(b"2024-01-01", b"2024-02-01")
        refresh = request("import")
        self.assertFalse(refresh["changed"])
        self.assertEqual(refresh["item"]["captured"], item["captured"])
        self.corpus.return_value = ARTICLE.replace(b"First version", b"Second version")
        self.assertTrue(request("import")["changed"])

        self.corpus.side_effect = self.publications.side_effect = AssertionError(
            "Unexpected network read"
        )
        latest = request("read")
        self.assertEqual([v["revision"] for v in latest["history"]], [2, 1])
        self.assertEqual(latest["sections"][0]["text"], "Second version")
        self.assertNotEqual(item["fingerprint"], latest["fingerprint"])
        old = request("read", revision=1)
        self.assertEqual(old["sections"], item["sections"])
        encoded = request("raw", revision=1, kind="article")["bytes"]
        self.assertEqual(base64.b64decode(encoded), ARTICLE)
        self.assertEqual(request("list")["items"], latest["history"][:1])
        with archive.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM observations").fetchone()[0], 3)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM objects").fetchone()[0], 3)
            for table in ("versions", "assets", "objects", "observations"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(f"DELETE FROM {table}")

    def test_mismatched_article_never_binds_to_citation(self):
        for raw in (
            ARTICLE.replace(b"1234</article-id>", b"9999</article-id>"),
            ARTICLE.replace(b"5678", b"9999"),
            ARTICLE.replace(b"/example", b"/other"),
            ARTICLE.replace(b"<body>", b"<back>").replace(b"</body>", b"</back>"),
            b"<error/>",
        ):
            with self.subTest(raw=raw):
                self.corpus.return_value = raw
                item = request("import")["item"]
                self.assertEqual(item["coverage"], "abstract")
                self.assertEqual([a["kind"] for a in item["assets"]], ["citation"])
                self.assertEqual(item["sections"], [])
                self.assertTrue(item["warnings"])
        self.corpus.return_value = ARTICLE
        upgraded = request("import")["item"]
        self.assertEqual((upgraded["coverage"], upgraded["revision"]), ("full_text", 2))
        self.corpus.side_effect = ValueError("Provider offline")
        with self.assertRaisesRegex(ValueError, "unchanged"):
            request("import")
        self.assertEqual(request("read"), upgraded)

    def test_retraction_survives_loss_of_pmc_access(self):
        request("import")
        self.corpus.side_effect = ValueError("Full text unavailable")
        self.publications.return_value = CITATION.replace(
            b"</Article>",
            b"<PublicationTypeList><PublicationType>Retracted Publication</PublicationType>"
            b"</PublicationTypeList></Article>",
        )
        current = request("import")["item"]
        self.assertEqual(
            (current["revision"], current["status"], current["coverage"]),
            (2, "retracted", "abstract"),
        )
        self.assertIn("History", current["warnings"][0])
        self.assertEqual(current["tables"], [])
        self.assertEqual([a["kind"] for a in current["assets"]], ["citation"])
        self.assertEqual(request("list")["items"][0]["status"], "retracted")
        self.assertEqual(archive.raw_object(PMID, 1, "article"), ARTICLE)
        self.assertFalse(request("import")["changed"])

    def test_metadata_only_and_rejected_citation_id(self):
        self.publications.return_value = CITATION.replace(b"Indexed abstract", b"").replace(
            b"PMC5678", b""
        )
        self.assertEqual(request("import")["item"]["coverage"], "metadata")
        self.corpus.assert_not_called()
        self.publications.return_value = CITATION.replace(b"<PMID>1234", b"<PMID>9999")
        with self.assertRaises(ValueError):
            request("import")
        self.assertEqual(request("read")["revision"], 1)

    def test_registry_lookup_and_snapshot_reformatting(self):
        key = "NCT12345678"
        doc = {
            "protocolSection": {
                "identificationModule": {"briefTitle": "Example", "nctId": key},
                "statusModule": {"overallStatus": "COMPLETED"},
            }
        }
        raw = json.dumps(doc).encode()
        self.registry.return_value = raw
        search = request("search", query=f"https://clinicaltrials.gov/study/{key}?tab=history")
        self.assertEqual(search["items"][0]["id"], key)
        self.assertEqual(request("list")["items"], [])
        self.assertEqual(request("import", key)["item"]["coverage"], "registry")
        self.registry.return_value = json.dumps(doc, sort_keys=True, indent=2).encode()
        self.assertFalse(request("import", key)["changed"])
        self.assertEqual(archive.raw_object(key, 1, "registry"), raw)
        self.publications.assert_not_called()
        self.corpus.assert_not_called()

    def test_corrupt_content_is_never_returned(self):
        # Simulate previously damaged content in the isolated store.
        with archive.connection() as db:
            db.execute(
                "INSERT INTO objects VALUES (?, ?)", (sha256(CITATION).hexdigest(), b"damaged")
            )
        request("import")
        with self.assertRaisesRegex(ValueError, "Integrity"):
            request("raw", revision=1, kind="citation")

    def test_invalid_requests_are_rejected_locally(self):
        for bad in (
            None,
            {},
            {"action": "search", "query": " "},
            {"action": "search", "query": "NCT12"},
            {"action": "search", "query": "x", "page": True},
            {"action": "import", "id": "https://example.org"},
            {"action": "raw", "id": PMID, "kind": "citation"},
            {"action": "raw", "id": PMID, "kind": "other", "revision": 1},
            {"action": "read", "id": PMID, "revision": 0},
            {"action": "read", "id": PMID, "revision": True},
            {"action": "delete", "id": PMID},
        ):
            with self.subTest(request=bad), self.assertRaises(ValueError):
                corpus.dispatch(bad)
        self.registry.assert_not_called()
        self.publications.assert_not_called()
        self.corpus.assert_not_called()
