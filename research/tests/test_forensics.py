"""Offline corpus-wide screens on synthetic citations, XML tables and PNGs."""

import base64
from hashlib import sha256
import json
import os
import random
import sqlite3
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

from lens import archive, forensics
from lens.synthesis import digest

if __package__:
    from . import test_audit as numbers, test_integrity_ai as ai
    from .test_protocol import NCT, PMID, paper, trial
else:
    import test_audit as numbers
    import test_integrity_ai as ai
    from test_protocol import NCT, PMID, paper, trial


def ask(action="view", **fields):
    return forensics.dispatch(dict(action=action, **fields))


def overlap():
    paper(f"Trial {NCT}. We report a subgroup of the same patients.")
    paper(f"Trial {NCT}. An additional reference to {NCT}.", pmid="118")
    return ask()["basis"]


def png():
    def chunk(tag, payload=b""):
        return (
            struct.pack(">I", len(payload))
            + tag
            + payload
            + struct.pack(">I", zlib.crc32(tag + payload))
        )

    rng = random.Random(479)
    rows = b"".join(b"\0" + rng.randbytes(64) for _ in range(64))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">2I5B", 64, 64, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND")
    )


NOTE = dict(decision="defer", reviewer=" Reviewer A ", rationale=" Verify the control arm. ")


class ForensicTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"LENS_DATA_DIR": directory}))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("Network lookup")))
        self.local = self.enterContext(
            patch("lens.integrity_ai._local", side_effect=AssertionError("Live AI request"))
        )

    def test_inventory_excludes_registry_and_never_implicitly_runs(self):
        trial()
        view = ask()
        self.assertEqual(view["manifest"]["papers"], [])
        self.assertIsNone(view["uid"])
        self.assertEqual(view["history"], [])
        with self.assertRaises(ValueError):
            ask("run", basis=view["basis"], ai=False)
        paper()
        current = ask()
        self.assertEqual([d["id"] for d in current["manifest"]["papers"]], [PMID])
        self.assertEqual(current["basis"], digest(current["manifest"]))
        self.assertNotEqual(view["basis"], current["basis"])
        self.assertIsNone(current["report"])
        self.assertFalse(current["stale"])
        self.assertEqual(current["decisions"], [])
        self.local.assert_not_called()

    def test_shared_identifiers_are_cited_once_per_pair_and_always_context(self):
        paper(f"Trial {NCT}, {NCT}. Dataset GSE728314.")
        paper(f"Trial {NCT.lower()}. Dataset gse728314.", pmid="118")
        paper(f"An unmatched accession PRJNA987650 and {NCT}0.", pmid="119")
        view = ask("run", basis=ask()["basis"], ai=False)
        report = view["report"]
        self.assertEqual(report["schema"], "covid-lens/forensics-v1")
        self.assertEqual(view["uid"], digest(report))
        self.assertEqual(report["manifest"], view["manifest"])
        self.assertEqual(report["basis"], view["basis"])
        self.assertEqual(report["coverage"]["identifiers"], dict(checked=3, limited=False))
        self.assertEqual(len(report["findings"]), 2)
        for finding in report["findings"]:
            self.assertEqual(finding["rule"], "shared-identifier")
            self.assertEqual(finding["state"], "context")
            self.assertEqual(
                finding["key"], digest({k: v for k, v in finding.items() if k != "key"})
            )
            evidence = finding["evidence"]
            self.assertEqual({e["id"] for e in evidence}, {PMID, "118"})
            for ref in evidence:
                self.assertEqual(ref["locator"], "abstract")
                self.assertIn(ref["text"], archive.detail(ref["id"], ref["revision"])["abstract"])
        self.assertEqual(report["coverage"]["figures"]["scanned"], 0)
        self.assertEqual(report["coverage"]["arithmetic"]["checked"], 0)
        self.assertIsNone(report["ai"])

    def test_omitted_documents_and_restricted_identifiers_are_visible(self):
        paper("Other material.", pmid="118")
        paper(" ".join(f"GSE{10000 + i}" for i in range(80)))
        with patch.object(forensics, "MAX_DOCUMENTS", 1):
            view = ask("run", basis=ask()["basis"], ai=False)
            self.assertEqual(view["manifest"]["omitted"], 1)
            self.assertEqual(len(view["manifest"]["papers"]), 1)
            self.assertTrue(view["report"]["coverage"]["identifiers"]["limited"])
        self.assertTrue(ask(uid=view["uid"])["stale"])

    def test_original_table_cells_and_offline_pubbug_replay(self):
        numbers.collect()
        view = ask("run", basis=ask()["basis"], ai=False)
        report = view["report"]
        summary = report["coverage"]["arithmetic"]
        self.assertEqual((summary["replays"], summary["failed"]), (2, 0))
        checks = {f["rule"]: f for f in report["findings"] if f["topic"] == "arithmetic"}
        self.assertEqual(set(checks), {"percentage", "p_value", "interval"})
        self.assertIn("50.0%", checks["percentage"]["summary"])
        self.assertIn("75.0%", checks["percentage"]["summary"])
        self.assertIn("PubBug", checks["percentage"]["detail"])
        self.assertEqual(
            checks["percentage"]["evidence"][0],
            dict(id=PMID, revision=1, locator="Table 1 · row 3, column 2", text="3/6 (75.0%)"),
        )

    def test_pinned_decisions_download_and_idempotent_rerun(self):
        basis = overlap()
        view = ask("run", basis=basis, ai=False)
        uid = view["uid"]
        finding = view["report"]["findings"][0]["key"]
        ask("decide", uid=uid, finding=finding, **NOTE)
        ask(
            "decide",
            uid=uid,
            finding=finding,
            **(NOTE | dict(decision="dismiss", rationale="Control arm verified.")),
        )
        self.assertEqual(overlap(), basis)
        repeat = ask("run", basis=basis, ai=False)
        self.assertEqual(ask(), repeat)
        self.assertEqual(repeat["uid"], uid)
        self.assertEqual(len(repeat["history"]), 1)
        notes = repeat["decisions"]
        self.assertEqual([n["decision"] for n in notes], ["dismiss", "defer"])
        self.assertEqual(notes[1]["reviewer"], "Reviewer A")
        self.assertEqual(notes[1]["rationale"], "Verify the control arm.")
        record = dict(uid=uid, report=view["report"], decisions=notes)
        self.assertEqual(ask("download", uid=uid)["payload"], archive.encode(record))
        with archive.connection() as db:
            for table in ("forensic_runs", "forensic_decisions"):
                for sql in (f"DELETE FROM {table}", f"UPDATE {table} SET uid=uid"):
                    with self.assertRaises(sqlite3.IntegrityError):
                        db.execute(sql)

    def test_revised_source_detaches_report_and_its_decisions_from_current_view(self):
        basis = overlap()
        previous = ask("run", basis=basis, ai=False)
        uid = previous["uid"]
        finding = previous["report"]["findings"][0]["key"]
        ask("decide", uid=uid, finding=finding, **NOTE)
        paper("Changed article with no registration identifier.")
        with self.assertRaises(ValueError):
            ask("run", basis=basis, ai=False)
        preview = ask()
        self.assertIsNone(preview["uid"])
        self.assertIsNone(preview["report"])
        self.assertEqual(preview["decisions"], [])
        self.assertEqual(len(preview["history"]), 1)
        current = ask("run", basis=preview["basis"], ai=False)
        self.assertNotEqual(current["uid"], uid)
        self.assertEqual(current["report"]["findings"], [])
        self.assertEqual(current["decisions"], [])
        with self.assertRaises(ValueError):
            ask("decide", uid=current["uid"], finding=finding, **NOTE)
        old = ask(uid=uid)
        self.assertTrue(old["stale"])
        self.assertEqual(old["manifest"], previous["manifest"])
        self.assertEqual(old["report"], previous["report"])
        self.assertEqual(len(old["decisions"]), 1)
        self.assertEqual(
            json.loads(ask("download", uid=uid)["payload"])["report"], previous["report"]
        )

    def test_change_during_run_rejected_before_save(self):
        basis = overlap()
        original = forensics.build

        def edit(*args, **kwargs):
            report = original(*args, **kwargs)
            paper("Changed during check.")
            return report

        with patch.object(forensics, "build", side_effect=edit), self.assertRaises(ValueError):
            ask("run", basis=basis, ai=False)
        self.assertEqual(ask()["history"], [])

    def test_ai_adds_only_a_cited_passage_and_cannot_change_the_check(self):
        basis = overlap()
        plain = ask("run", basis=basis, ai=False)
        self.local.side_effect = [
            ai.TAGS,
            ai.response(message=dict(content='{"lead1":1}')),
            ai.TAGS,
        ]
        reviewed = ask("run", basis=basis, ai=True)
        self.assertNotEqual(plain["uid"], reviewed["uid"])
        result = reviewed["report"]
        self.assertEqual(result["findings"], plain["report"]["findings"])
        self.assertEqual(result["coverage"], plain["report"]["coverage"])
        context = result["ai"]
        self.assertEqual(context["digest"], ai.MODEL["digest"])
        self.assertEqual(context["prompt_sha256"], digest(self.local.call_args_list[1].args[1]))
        lead = context["entries"][0]
        self.assertEqual(lead["finding"], result["findings"][0]["key"])
        self.assertEqual(lead["choice"], 1)
        self.assertEqual(
            lead["passages"],
            [
                dict(
                    id=PMID,
                    revision=1,
                    locator="abstract",
                    text="We report a subgroup of the same patients.",
                )
            ],
        )
        self.assertIsNone(ask(uid=plain["uid"])["report"]["ai"])
        self.assertEqual(ask(uid=reviewed["uid"])["report"]["ai"], context)

    def test_ai_may_abstain_or_have_no_candidates(self):
        paper("No candidate passages.")
        raw = ask("run", basis=ask()["basis"], ai=True)
        self.assertIsNone(raw["report"]["ai"])
        self.local.assert_not_called()
        basis = overlap()
        self.local.side_effect = [
            ai.TAGS,
            ai.response(message=dict(content='{"lead1":0}')),
            ai.TAGS,
        ]
        review = ask("run", basis=basis, ai=True)
        self.assertEqual(review["report"]["ai"]["entries"][0]["choice"], 0)

    def test_model_errors_cannot_save_a_partial_result(self):
        basis = overlap()
        for data in (
            {},
            {"lead1": 2},
            {"lead1": True},
            {"lead1": "1"},
            {"lead1": 1, "injected": 1},
        ):
            self.local.side_effect = [
                ai.TAGS,
                ai.response(message=dict(content=json.dumps(data))),
                ai.TAGS,
            ]
            with self.subTest(data=data), self.assertRaises(ValueError):
                ask("run", basis=basis, ai=True)
        self.local.side_effect = [{"models": []}]
        with self.assertRaises(ValueError):
            ask("run", basis=basis, ai=True)
        self.assertEqual(ask()["history"], [])

    def test_invalid_requests_never_write(self):
        basis = overlap()
        view = ask("run", basis=basis, ai=False)
        uid = view["uid"]
        finding = view["report"]["findings"][0]["key"]
        for request in [
            None,
            {},
            dict(action="delete"),
            dict(action="view", uid="unknown"),
            dict(action="view", uid="f" * 64),
            dict(action="run", basis=basis, ai=1),
            dict(action="run", basis=basis, ai=True, uid=uid),
            dict(action="run", ai=False),
            dict(action="download"),
            dict(action="image", hash="a" * 64),
            dict(action="collect", id=PMID, revision=0, filename="abc.png"),
            dict(action="collect", id=PMID, revision=1, filename="../not.png"),
        ]:
            with self.subTest(request=request), self.assertRaises(ValueError):
                forensics.dispatch(request)
        for change in (
            dict(uid=None),
            dict(finding=[]),
            dict(finding="0" * 64),
            dict(decision="invalid"),
            dict(reviewer="   "),
            dict(reviewer="x" * 101),
            dict(rationale="y" * 3001),
            dict(rationale=None),
            dict(rationale="a\0b"),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                ask("decide", **(NOTE | dict(uid=uid, finding=finding) | change))
        self.assertEqual(ask(), view)

    def test_damaged_saved_report_cannot_be_read_annotated_or_exported(self):
        view = ask("run", basis=overlap(), ai=False)
        with archive.connection() as db:
            db.execute("DROP TRIGGER protect_forensic_runs_UPDATE")
            db.execute("UPDATE forensic_runs SET report='{}'")
        for action in ("view", "decide", "download"):
            with self.subTest(action=action), self.assertRaises(ValueError):
                ask(action, uid=view["uid"], finding=view["report"]["findings"][0]["key"], **NOTE)

    def test_citation_abstract_must_match_verified_pubmed_bytes(self):
        basis = overlap()
        # A damaged parsed record can invent or suppress a shared identifier
        # while leaving the citation hash and public summary unchanged.
        with archive.connection() as db:
            db.execute("DROP TRIGGER protect_versions_UPDATE")
            db.execute(
                "UPDATE versions SET record=json_set(record, '$.abstract', ?) WHERE key=?",
                ("Tampered identification text.", PMID),
            )
        with self.assertRaisesRegex(ValueError, "citation"):
            ask("run", basis=basis, ai=True)
        self.local.assert_not_called()
        self.assertEqual(ask()["history"], [])

    def test_missing_citation_blocks_automatic_checks(self):
        paper()
        with archive.connection() as db:
            db.execute("DROP TRIGGER protect_assets_DELETE")
            db.execute("DELETE FROM assets WHERE kind='citation'")
        with self.assertRaisesRegex(ValueError, "citation"):
            ask("run", basis=ask()["basis"], ai=False)
        self.assertEqual(ask()["history"], [])

    def test_article_extraction_must_match_raw_xml(self):
        numbers.collect()
        basis = ask()["basis"]
        with (
            patch(
                "lens.extract.extract_jats", return_value=dict(tables=[], sections=[], abstract="")
            ),
            self.assertRaises(ValueError),
        ):
            ask("run", basis=basis, ai=False)
        self.assertEqual(ask()["history"], [])

    def test_only_archived_versioned_figures_can_be_retrieved_and_compared(self):
        article = numbers.ARTICLE.replace(
            b"</article-meta>",
            b'<article-id pub-id-type="pmcid-ver">PMC200.2</article-id></article-meta>',
        )
        article = article.replace(
            b"</body>",
            b'<fig><label>First</label><graphic href="one.png"/></fig><fig><label>Second</label><graphic href="two.png"/></fig></body>',
        )
        numbers.collect(article)
        before = ask()
        self.assertEqual(len(before["manifest"]["media"]), 2)
        with self.assertRaises(ValueError):
            ask("collect", id=PMID, revision=1, filename="not-listed.png")
        payload = png()
        key = sha256(payload).hexdigest()
        with patch("lens.transport.fetch", return_value=payload) as fetch:
            for name in ("one.png", "two.png", "one.png"):
                ask("collect", id=PMID, revision=1, filename=name)
            self.assertEqual(fetch.call_count, 2)
        self.assertEqual(
            ask("image", hash=key), dict(mime="image/png", data=base64.b64encode(payload).decode())
        )
        with self.assertRaises(ValueError):
            ask("image", hash=sha256(article).hexdigest())
        with self.assertRaises(ValueError):
            ask("run", basis=before["basis"], ai=False)
        view = ask("run", basis=ask()["basis"], ai=False)
        report = view["report"]
        self.assertEqual(report["coverage"]["figures"]["scanned"], 2)
        matches = [f for f in report["findings"] if f["topic"] == "figures"]
        self.assertTrue(matches)
        self.assertEqual({e["image"] for e in matches[0]["evidence"]}, {key})
        self.assertEqual(
            {e["locator"] for e in matches[0]["evidence"]}, {"First · one.png", "Second · two.png"}
        )
