"""Approved-paper intake against real parsers, pinned arithmetic and a temporary archive."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from lens import archive, audit, intake

CITATION = b"""<PubmedArticleSet><PubmedArticle>
<MedlineCitation><PMID>117</PMID><Article>
<ArticleTitle>Mortality after vaccination</ArticleTitle>
<Abstract><AbstractText>A cohort measuring all-cause mortality. NCT12345678</AbstractText></Abstract>
</Article><CommentsCorrectionsList><CommentsCorrections RefType="ErratumIn"><PMID>900</PMID>
</CommentsCorrections></CommentsCorrectionsList></MedlineCitation>
<PubmedData><ArticleIdList><ArticleId IdType="pmc">PMC200</ArticleId>
<ArticleId IdType="doi">10.1234/EXAMPLE</ArticleId></ArticleIdList></PubmedData>
</PubmedArticle></PubmedArticleSet>"""
ARTICLE = b"""<article><front><article-meta>
<article-id pub-id-type="pmid">117</article-id><article-id pub-id-type="pmc">200</article-id>
<article-id pub-id-type="doi">10.1234/example</article-id>
</article-meta></front><body><p>Results</p><table-wrap id="t1"><label>Table 1</label>
<table><tr><th>Outcome</th><th>Number (%)</th></tr>
<tr><td>First</td><td>3/6 (75.0%)</td></tr></table></table-wrap></body></article>"""
SEARCH = b'{"esearchresult":{"count":"1","idlist":["117"]}}'
REGISTRY = {
    "protocolSection": {
        "identificationModule": {"briefTitle": "Trial", "nctId": "NCT12345678"},
        "outcomesModule": {
            "primaryOutcomes": [{"measure": "Mortality", "timeFrame": "28 days"}]
        },
    }
}
JOB = {
    "id": "a" * 32,
    "title": "Never send this title to a provider",
    "url": "https://pubmed.ncbi.nlm.nih.gov/117/",
    "reason": "Never send this reason either",
    "identifier": "PMID:117",
    "reports": ["day-zero-mortality"],
    "targets": ["reports", "conclusions", "dashboards"],
}


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.site = self.base / "site"
        self.catalogue = self.site / "catalogue.json"
        report = self.site / "reports" / "day-zero-mortality"
        report.mkdir(parents=True)
        self.enterContext(patch.object(intake, "SITE", self.site))
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "LENS_DATA_DIR": str(self.base / "archive"),
                    "CVL_CATALOGUE": str(self.catalogue),
                },
            )
        )
        self.enterContext(
            patch("socket.getaddrinfo", side_effect=AssertionError("Network lookup"))
        )
        self.pubmed = self.enterContext(
            patch("lens.publications.fetch", return_value=CITATION)
        )
        self.pmc = self.enterContext(patch("lens.corpus.fetch", return_value=ARTICLE))
        self.nct = self.enterContext(
            patch("lens.registry.fetch", return_value=json.dumps(REGISTRY).encode())
        )
        self.catalogue.write_text(
            json.dumps(
                {
                    "papers": [
                        {
                            "title": "Already indexed",
                            "aliases": ["10.1234/example"],
                            "reports": ["covid-mortality"],
                        },
                        {
                            "title": "Trial follow-up",
                            "url": "https://example.org/study",
                            "trial": "NCT12345678",
                            "reports": ["real-world-outcomes"],
                        },
                    ]
                }
            )
        )
        (report / "index.html").write_text(
            '<section data-views="'
            + intake.html.escape(
                json.dumps(
                    [
                        {
                            "tab": "Mortality",
                            "title": "Deaths",
                            "scope": "After vaccination",
                            "unit": "Counts",
                            "sentence": "Inventory of mortality reports.",
                        }
                    ]
                )
            )
            + '"></section>'
        )

    def test_import_screens_tables_and_reports_and_preserves_history(self):
        result = intake.process(JOB)
        self.assertEqual(result["status"], "review")
        self.assertEqual(
            result["identifiers"], ["PMID:117", "PMC200", "10.1234/example"]
        )
        self.assertEqual(result["coverage"], "full_text")
        self.assertEqual(
            result["reports"],
            ["day-zero-mortality", "covid-mortality", "real-world-outcomes"],
        )
        text = result["summary"]
        for value in [
            "3/6 gives 50.0% versus 75.0%",
            "ErratumIn PMID 900",
            "PubMed status · updated",
            "1 source link or identifier matches",
            "1 additional trial ID matches",
            "Inventory of mortality reports.",
            "No public report, conclusion or dashboard changed",
        ]:
            self.assertIn(value, text)
        self.assertLessEqual(len(text), 4800)
        self.assertEqual(len(archive.listing()), 1)
        self.assertEqual(audit.view("117", 1)["report"]["summary"]["review"], 1)
        self.assertEqual(archive.raw_object("117", 1, "citation"), CITATION)
        for provider in [self.pubmed, self.pmc]:
            for call in provider.call_args_list:
                url = call.args[0]
                self.assertIn(
                    urlsplit(url).netloc,
                    {"eutils.ncbi.nlm.nih.gov", "pmc.ncbi.nlm.nih.gov"},
                )
                self.assertNotIn("Never", url)
        self.assertNotIn("Never", text)

    def test_explorers_and_multiple_reports_stay_separate(self):
        selected = [
            "real-world-outcomes",
            "day-zero-mortality",
            "covid-mortality",
            "mortality",
            "flu",
            "fauci",
            "synthetic",
            "trial-data",
            "trial-day-zero",
            "missing-assessments",
            "diary-audit",
            "pfizer-events",
            "heart-attacks",
            "mi-followup",
            "request-45",
        ]
        result = intake.process(dict(JOB, reports=selected))
        self.assertEqual(result["reports"], selected)
        text = result["summary"]
        for route in ["mortality", "flu", "fauci", "synthetic", "trial-data", "trial-day-zero", "missing-assessments", "diary-audit", "pfizer-events", "heart-attacks", "mi-followup", "request-45", "reports/day-zero-mortality"]:
            self.assertIn(f"/covid19/{route}/", text)
        self.assertIn("per 100,000 infections", text)
        self.assertNotIn("/covid19/reports/fauci/", text)
        self.assertIn("Anthony Fauci · COVID-19 statements", text)
        self.assertIn("from vaccination day", text)
        text = intake.summary(["Detail. " * 900], selected)
        self.assertLessEqual(len(text), 4800)
        self.assertIn("Summary shortened", text)
        self.assertIn(", ".join(selected), text)
        self.assertIn("Human assessment required", text)

    def test_provider_identifiers_reuse_one_article(self):
        for value in [
            "DOI:10.1234/example",
            "PMCID:PMC200",
            "https://doi.org/10.1234/EXAMPLE",
        ]:
            self.pubmed.side_effect = [SEARCH, CITATION, CITATION]
            result = intake.process(dict(JOB, identifier=value))
            self.assertEqual(result["status"], "review")
        self.assertEqual(len(archive.detail("117")["history"]), 1)
        self.assertEqual(
            intake.identifier("https://pmc.ncbi.nlm.nih.gov/articles/PMC200/"), "PMC200"
        )

    def test_no_article_or_authenticity_claim_when_only_abstract(self):
        self.pmc.side_effect = ValueError("private message")
        result = intake.process(dict(JOB, identifier=""))
        self.assertEqual(result["coverage"], "abstract")
        self.assertIn("abstract and citation only", result["summary"])
        self.assertNotIn("private message", result["summary"])
        self.assertIsNone(audit.view("117", 1)["report"])

    def test_nct_metadata_only_with_related_paper(self):
        result = intake.process(
            dict(JOB, url="https://clinicaltrials.gov/study/NCT12345678", identifier="")
        )
        self.assertEqual(result["coverage"], "registry")
        self.assertIn("1 primary outcomes", result["summary"])
        self.assertIn(
            "0 source link or identifier matches, 1 additional trial ID matches",
            result["summary"],
        )
        self.pubmed.assert_not_called()
        self.assertEqual(
            urlsplit(self.nct.call_args.args[0]).hostname, "clinicaltrials.gov"
        )

    def test_manual_review_uses_only_local_metadata(self):
        result = intake.process(
            dict(
                JOB,
                url="https://example.org/study",
                identifier="",
                reports=["../../invalid"],
            )
        )
        self.assertEqual(result["coverage"], "manual")
        self.assertEqual(result["reports"], ["real-world-outcomes"])
        self.assertIn("No paper was downloaded", result["summary"])
        self.assertFalse((self.base / "archive").exists())
        self.pubmed.assert_not_called()
        self.pmc.assert_not_called()
        self.nct.assert_not_called()

    def test_rejects_untrusted_queries_without_network(self):
        for value in [
            "COVID-19 [Title]",
            '10.1234/a" OR "b',
            "https://doi.org.invalid/10.1234/a",
            "NCT1234",
            "PMID:0",
            "../file",
        ]:
            with self.subTest(value=value):
                self.assertEqual(
                    intake.process(dict(JOB, identifier=value))["status"], "failed"
                )
        for job in [None, {}, dict(JOB, reports="wrong"), dict(JOB, targets=[[]])]:
            self.assertEqual(intake.process(job)["status"], "failed")
        self.pubmed.assert_not_called()
        self.pmc.assert_not_called()
        self.nct.assert_not_called()

    def test_inconsistent_identifier_and_lookup_outage_fail_closed(self):
        result = intake.process(dict(JOB, url="https://doi.org/10.1234/another"))
        self.assertEqual(result["status"], "failed")
        self.pubmed.side_effect = ValueError("Private error text")
        result = intake.process(JOB)
        self.assertEqual(result["status"], "failed")
        self.assertNotIn("Private", result["summary"])

    def test_cli_malformed_and_oversized_input(self):
        for raw in [b"oops", b"x" * 65537]:
            response = subprocess.run(
                [sys.executable, "-m", "lens.intake"],
                input=raw,
                capture_output=True,
                check=True,
            )
            self.assertEqual(json.loads(response.stdout)["status"], "failed")
            self.assertEqual(response.stderr, b"")
