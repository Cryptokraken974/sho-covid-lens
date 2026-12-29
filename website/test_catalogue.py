"""Offline regression checks against the public evidence collection."""

import json
import unittest

if __package__:
    from . import catalogue as mod
else:
    import catalogue as mod


class CatalogueTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = mod.catalogue()
        cls.by_doi = {r["doi"]: r for r in cls.rows if r["doi"]}

    def test_public_shape_and_backlinks(self):
        self.assertEqual(self.rows, mod.catalogue())
        self.assertGreaterEqual(len(self.rows), 400)
        reports = json.loads((mod.HERE / "reports.json").read_text(encoding="utf-8"))
        self.assertEqual(
            {r["id"] for r in reports} | {"flu", "mortality", "fauci", "synthetic", "trial-data", "trial-day-zero", "missing-assessments", "diary-audit", "pfizer-events", "heart-attacks", "mi-followup", "request-45"},
            {tag for row in self.rows for tag in row["reports"]},
        )
        self.assertEqual({r["stage"] for r in self.rows}, {"Assessed", "Cited"})
        keys = [
            "id",
            "title",
            "year",
            "kind",
            "url",
            "doi",
            "pmid",
            "pmcid",
            "trial",
            "stage",
        ]
        for row in self.rows:
            self.assertEqual(set(row), set(keys) | {"aliases", "reports"})
            for key in keys:
                self.assertIsInstance(row[key], str)
            self.assertTrue(row["title"].strip())
            self.assertRegex(row["year"], r"^(?:\d{4})?$")
            self.assertEqual(len(row["reports"]), len(set(row["reports"])))
            for link in (row["url"], *row["aliases"]):
                self.assertTrue(link.startswith("https://"))
                self.assertEqual(mod._clean(link), link)

    def test_unique_keys(self):
        for key in ["id", "doi", "pmid", "pmcid", "trial"]:
            values = [row[key] for row in self.rows if row[key]]
            self.assertEqual(len(values), len(set(values)), key)
        links = [s for row in self.rows for s in [row["url"], *row["aliases"]]]
        self.assertEqual(len(links), len(set(links)))
        meta = json.loads(
            (mod.HERE / "catalogue-data.json").read_text(encoding="utf-8")
        )
        for work in meta["works"]:
            if work["doi"]:
                self.assertIn(work["doi"], self.by_doi)

    def test_shared_publication_across_reports_and_providers(self):
        row = self.by_doi["10.1016/j.vaccine.2024.02.032"]
        self.assertEqual(row["pmid"], "38388239")
        self.assertEqual(row["pmcid"], "PMC11238073")
        self.assertEqual(row["stage"], "Assessed")
        self.assertTrue(
            {"timing-and-ade", "causes-of-death", "covid-vaccine-comparison"}
            <= set(row["reports"])
        )
        self.assertIn("https://pubmed.ncbi.nlm.nih.gov/38388239/", row["aliases"])

    def test_linked_documents_keep_distinct_identities(self):
        original = self.by_doi["10.1001/jama.2023.1650"]
        correction = self.by_doi["10.1001/jama.2024.8712"]
        self.assertNotEqual(original["id"], correction["id"])
        self.assertEqual(correction["kind"], "Journal notice")
        registry = next(r for r in self.rows if r["trial"] == "NCT04368728")
        self.assertEqual(registry["kind"], "Trial registry")
        documents = [
            r
            for r in self.rows
            if "NCT04368728" in r["title"] and r["kind"] == "Trial document"
        ]
        self.assertGreaterEqual(len(documents), 2)
        self.assertTrue(all(not row["trial"] for row in documents))
        retraction = next(r for r in self.rows if r["pmid"] == "32511943")
        self.assertEqual(retraction["pmcid"], "PMC7274621")
        self.assertNotIn("PMC7274594", str(retraction))

    def test_fauci_sources_reuse_existing_documents_and_preserve_versions(self):
        sources = mod._read("fauci/sources")
        indexed = {
            url: row
            for row in self.rows
            if "fauci" in row["reports"]
            for url in [row["url"], *row["aliases"]]
        }
        records = {key: indexed[mod._clean(s["url"])] for key, s in sources.items()}
        for key in mod.FAUCI_ASSESSED:
            self.assertEqual(records[key]["stage"], "Assessed")
        self.assertIn("public-statements", records["cbs"]["reports"])
        self.assertIn("public-statements", records["abc"]["reports"])
        self.assertNotEqual(records["cbs"]["id"], records["abc"]["id"])
        self.assertIs(records["mn"], records["mnmethod"])
        self.assertIs(records["mn"], self.by_doi["10.3201/eid3007.231522"])
        self.assertEqual(records["eyre"]["pmid"], "34986294")
        self.assertIs(records["eyre"], self.by_doi["10.1056/nejmoa2116597"])
        self.assertEqual(records["preprint"]["url"], sources["preprint"]["url"])
        self.assertNotEqual(records["preprint"]["id"], records["boostfinal"]["id"])
        self.assertEqual(records["district"]["kind"], "Journal notice")
        self.assertEqual(records["rates"]["kind"], "Dataset")

    def test_trial_sources_link_both_reviewer_guides_without_subject_data(self):
        cited = {
            ref
            for row in self.rows if "trial-data" in row["reports"]
            for ref in (row["url"], *row["aliases"])
        }
        self.assertEqual({url for url in cited if "fdahhs.ent.box.com" in url}, mod.PUBLIC_GUIDES)
        for key in ["m-guide", "pf-guide", "m-def"]:
            guide = mod._read("trial-integrity/sources")[key]
            self.assertIn(mod._clean(guide["url"]), cited)
        self.assertEqual(mod._clean(next(iter(mod.PUBLIC_GUIDES))+"1"), "")

    def test_excludes_nonpublic_or_unsafe_links(self):
        for value in [
            None,
            "file:///example",
            "http://example.org",
            "https://localhost/",
            "https://127.0.0.1/",
            "https://host.internal/",
            "https://name@example.org",
            "https://example.org?token=example",
            "https://example.org/?X-Amz-Signature=x",
            "https://fdahhs.ent.box.com/example",
        ]:
            self.assertEqual(mod._clean(value), "", value)


if __name__ == "__main__":
    unittest.main()
