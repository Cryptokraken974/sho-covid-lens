"""Manual binary extractions use only synthetic sources in an isolated archive."""

from copy import deepcopy
from hashlib import sha256
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from lens import archive, protocol, questions, synthesis


FIRST, SECOND = "NCT10000001", "NCT10000002"


def save(key, *, status="indexed", coverage="abstract", text="", doi="", refs=()):
    trial = key.startswith("NCT")
    record = dict(
        id=key,
        title="Synthetic " + key,
        authors="",
        venue="",
        published="2021-03",
        doi=doi,
        pmcid="",
        url=f"https://pubmed.ncbi.nlm.nih.gov/{key}/",
        status="registry" if trial else status,
        coverage="registry" if trial else coverage,
        abstract=text,
        article_abstract="",
        sections=[],
        tables=[],
        warnings=[],
        related=list(refs),
    )
    body = archive.encode(record).encode()
    files = {"registry" if trial else "citation": (record["url"], body)}
    if coverage == "full_text":
        files["article"] = (record["url"], b"<article>Test</article>")
    return archive.save(record, files)["item"]


def extraction(paper, trial, name, role):
    return dict(
        id=paper["id"],
        revision=paper["revision"],
        fingerprint=paper["fingerprint"],
        nct=trial["id"],
        registry=trial["revision"],
        trial_hash=trial["fingerprint"],
        name=name,
        role=role,
        comparator="Placebo",
        locator="Table 1, row 4",
        treatment_events=6,
        treatment_n=50,
        control_events=8,
        control_n=60,
    )


class QuestionTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"LENS_DATA_DIR": directory}))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("Network lookup")))
        first = save(FIRST)
        second = save(SECOND, refs=[dict(id="12", relation="Registry reference (result)")])
        a = save("11", text=f"Study {FIRST}", doi="10.5555/test", coverage="full_text")
        b = save("12", text="Summary without a trial number.")
        self.data = dict(
            label="Events",
            topic="Example",
            question="Do the rates differ?",
            population="Adults",
            outcome="Event",
            horizon="Day 7",
            direction="lower",
            reviewer="Example reviewer",
            rationale="Distinct trials with comparable outcomes.",
            confirmed=True,
            studies=[extraction(a, first, "A", "primary"), extraction(b, second, "B", "secondary")],
        )

    def test_selectable_sources_and_minimal_pins(self):
        save("13", coverage="metadata", text=FIRST)
        save("14", status="updated", text=FIRST)
        save("15", status="retracted", text=FIRST)
        save("16", status="correction", text=FIRST)
        save("17", text="No matching registration")
        pairs = questions.options()
        self.assertEqual([(p["id"], p["nct"]) for p in pairs], [("11", FIRST), ("12", SECOND)])
        self.assertEqual(pairs[0]["coverage"], "full_text")
        self.assertEqual(pairs[1]["coverage"], "abstract")
        for pair, row in zip(pairs, self.data["studies"], strict=True):
            self.assertEqual(
                pair.keys(),
                {
                    "title",
                    "coverage",
                    "id",
                    "nct",
                    "revision",
                    "registry",
                    "fingerprint",
                    "trial_hash",
                },
            )
            self.assertTrue(all(v == row[k] for k, v in pair.items() if k in row))

    def test_historical_pair_does_not_authorize_an_extraction(self):
        history = {"paper": {"id": "11"}, "trial": {"id": FIRST}, "link": "Historical link only"}
        with patch.object(protocol, "index", return_value={"items": [history]}):
            self.assertEqual(questions.options(), [])
            with self.assertRaises(ValueError):
                questions.prepare(self.data)

    def test_input_identity_and_source_provenance(self):
        raw = deepcopy(self.data)
        raw["label"] = " Events "
        raw["studies"][0]["locator"] = " Table 1, row 4 "
        dataset = questions.prepare(raw)
        self.assertEqual(raw["label"], " Events ")
        self.assertEqual(dataset["manual"], self.data)
        digest = sha256(archive.encode(self.data).encode()).hexdigest()
        self.assertEqual(dataset["input_sha256"], digest)
        self.assertEqual(dataset["claim"]["id"], "custom-" + digest)
        self.assertEqual(dataset, questions.prepare(self.data))
        self.assertEqual(dataset, questions.refresh(dataset, archive.listing()))
        review = synthesis.analyze(dataset)
        self.assertEqual(review["included"], ["paper-11", "paper-12"])
        self.assertIsNotNone(review["pooled"])
        c = review["studies"][0]["case"]
        self.assertEqual((c["state"], c["rule"]), ("review", "EXTRACTION"))
        self.assertEqual(c["sources"][0]["doi"], "10.5555/test")
        self.assertEqual(c["sources"][0]["published_on"], "2021-03")
        self.assertEqual(c["sources"][0]["url"], "https://pubmed.ncbi.nlm.nih.gov/11/")
        self.assertEqual(c["results"][0]["measure"], "none")
        self.assertIsNone(c["results"][0]["estimate"])
        self.assertEqual(c["evidence"][0]["locator"], "Table 1, row 4")
        self.assertIn(self.data["reviewer"], c["evidence"][0]["detail"])
        self.assertEqual(
            synthesis.analyze(dataset, dict(review["settings"], primary=True))["included"],
            ["paper-11"],
        )
        self.assertNotEqual(
            questions.prepare(dict(self.data, horizon="Day 8"))["claim"]["id"],
            dataset["claim"]["id"],
        )

    def test_strict_input_and_confirmation(self):
        for field, value in (
            ("reviewer", " "),
            ("rationale", "r" * 1501),
            ("label", "a" * 101),
            ("horizon", "h" * 181),
            ("outcome", "o" * 501),
            ("direction", "unknown"),
            ("confirmed", 1),
            ("confirmed", False),
            ("unknown", "x"),
            ("studies", []),
            ("studies", self.data["studies"][:1]),
            ("studies", self.data["studies"] * 7),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                questions.prepare(dict(self.data, **{field: value}))

    def test_disallow_invalid_arms_or_pins(self):
        for field, value in (
            ("control_events", 0),
            ("control_events", 60),
            ("treatment_events", 51),
            ("control_n", 100_000_001),
            ("treatment_n", 50.0),
            ("control_events", True),
            ("control_n", -1),
            ("role", "other"),
            ("locator", "\x00"),
            ("unknown", 1),
            ("registry", 2),
            ("revision", True),
            ("fingerprint", "f" * 64),
            ("trial_hash", "e" * 64),
            ("name", "a" * 101),
            ("comparator", " " * 10),
            ("id", "99"),
            ("nct", "NCT10000009"),
        ):
            candidate = deepcopy(self.data)
            candidate["studies"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                questions.prepare(candidate)

    def test_reject_overlap_even_with_different_spellings(self):
        for field, value in (("id", "11"), ("nct", FIRST), ("name", " ａ ")):
            candidate = deepcopy(self.data)
            candidate["studies"][1][field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "overlap"):
                questions.prepare(candidate)
        b = save("12", text=SECOND, doi="https://doi.org/10.5555/TEST")
        self.data["studies"][1] = extraction(b, archive.detail(SECOND), "B", "primary")
        with self.assertRaisesRegex(ValueError, "DOI"):
            questions.prepare(self.data)

    def test_multiple_ids_require_confirmed_pairing(self):
        a = save("11", text=f"Two trials {FIRST} and NCT10000003")
        self.data["studies"][0] = extraction(a, archive.detail(FIRST), "A", "primary")
        with self.assertRaisesRegex(ValueError, "Confirm"):
            questions.prepare(dict(self.data, confirmed=False))
        dataset = questions.prepare(self.data)
        self.assertIn("Multiple trial IDs", dataset["studies"][0]["case"]["summary"])
        self.assertIsNone(dataset["studies"][0]["case"]["sources"][0]["doi"])

    def test_verify_every_original_file(self):
        with patch.object(archive, "raw_object", wraps=archive.raw_object) as read:
            questions.prepare(self.data)
            self.assertEqual(
                {c.args for c in read.call_args_list},
                {
                    ("11", 1, "citation"),
                    ("11", 1, "article"),
                    ("12", 1, "citation"),
                    (FIRST, 1, "registry"),
                    (SECOND, 1, "registry"),
                },
            )
        with patch("lens.archive.sha256", return_value=sha256(b"tampered")):
            with self.assertRaisesRegex(ValueError, "Integrity"):
                questions.prepare(self.data)

    def test_changed_sources_are_blocked_without_replacing_saved_counts(self):
        dataset = questions.prepare(self.data)
        original = deepcopy(dataset)
        save(SECOND, text="New edition")
        refreshed = questions.refresh(dataset, archive.listing())
        self.assertEqual(synthesis.analyze(refreshed)["included"], ["paper-11"])
        self.assertIn("registration", refreshed["studies"][1]["blocked"])
        save("11", status="retracted", text=FIRST)
        revised = questions.refresh(dataset, archive.listing())
        self.assertIn("retracted", revised["studies"][0]["blocked"])
        self.assertFalse(synthesis.analyze(revised)["included"])
        self.assertEqual(dataset, original)
        with self.assertRaises(ValueError):
            questions.prepare(self.data)
        self.assertTrue(all(s["blocked"] for s in questions.refresh(dataset, [])["studies"]))

    def test_new_citation_checks_latest_revision_even_if_status_stays_indexed(self):
        dataset = questions.prepare(self.data)
        save("12", text="New abstract, same publication")
        save("13", text="New duplicate", doi="DOI: 10.5555/Test")
        updated = questions.refresh(dataset, archive.listing())
        self.assertIn("DOI", updated["studies"][0]["blocked"])
        self.assertIn("article", updated["studies"][1]["blocked"])

    def test_create_reopen_then_recalculate_under_new_rules(self):
        params = dict(action="create", question=self.data)
        first = synthesis.dispatch(params)
        self.assertEqual(synthesis.dispatch(params), first)
        saved = synthesis.dispatch(dict(action="view", **first))
        self.assertTrue(saved["saved"])
        self.assertEqual(len(saved["history"]), 1)
        self.assertEqual(saved["report"]["manual"], self.data)
        with patch.object(synthesis, "VERSION", "next"):
            previous = synthesis.dispatch(dict(action="view", **first))
            self.assertTrue(previous["stale"])
            self.assertEqual(previous["report"], saved["report"])
            view = synthesis.dispatch(dict(action="view", claim=first["claim"]))
            self.assertFalse(view["saved"])
            self.assertEqual(view["report"]["version"], "next")
        with archive.connection() as db:
            for cmd in (
                "DELETE FROM synthesis_questions",
                "UPDATE synthesis_questions SET dataset='{}'",
            ):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(cmd)

    def test_concurrent_duplicate_blocks_creation_and_leaves_no_partial_history(self):
        original = questions.prepare

        def race(data):
            candidate = original(data)
            save("22", text="Another paper", doi="https://doi.org/10.5555/test")
            return candidate

        with (
            patch.object(questions, "prepare", side_effect=race),
            self.assertRaisesRegex(ValueError, "DOI"),
        ):
            synthesis.dispatch(dict(action="create", question=self.data))
        with archive.connection() as db:
            for table in ("synthesis_questions", "syntheses"):
                self.assertEqual(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)
