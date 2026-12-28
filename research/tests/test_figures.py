"""Synthetic JATS and generated PNGs exercise the offline figure pipeline."""

import base64
from hashlib import sha256
import os
import random
import sqlite3
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

from lens import archive, figures

if __package__:
    from .test_audit import PMID, collect as import_paper
else:
    from test_audit import PMID, collect as import_paper


FIGURE = """<fig><label>Panel 1</label><caption><p>Synthetic <b>results</b></p></caption>
<graphic xlink:href="image_1.png"/></fig>"""


def paper(edition="PMC200.1", extra_ids="", body=FIGURE):
    return f"""<article xmlns:xlink="http://www.w3.org/1999/xlink">
    <front><article-meta>{extra_ids}
    <article-id pub-id-type="pmid">{PMID}</article-id>
    <article-id pub-id-type="pmc">200</article-id>
    <article-id pub-id-type="pmcid-ver">{edition}</article-id>
    </article-meta></front><body><p>Synthetic results</p>{body}</body></article>""".encode()


def png(width=103, height=75, *, seed=127, flip=False):
    """Encode an unfiltered eight-bit grayscale PNG with deterministic texture."""

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    rng = random.Random(seed)
    rows = [rng.randbytes(width) for _ in range(height)]
    scanlines = b"".join(b"\0" + (row[::-1] if flip else row) for row in rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(scanlines))
        + chunk(b"IEND", b"")
    )


def refs(revision=1):
    return figures.catalog(
        archive.detail(PMID, revision), archive.raw_object(PMID, revision, "article")
    )


class FigureTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"LENS_DATA_DIR": directory}))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("Network lookup")))
        self.fetch = self.enterContext(patch("lens.transport.fetch", return_value=png()))

    def test_only_one_agreeing_edition_and_source_identity_can_supply_an_object_url(self):
        doc = dict(id=PMID, revision=3, pmcid="PMC200")
        for edition in ("", "PMC200", "PMC200.0", "PMC201.1", "PMC200.1/extra"):
            with self.subTest(edition=edition):
                self.assertFalse(figures.references(doc, paper(edition))[0]["url"])
        for kind, bad in (
            ("pmcid-ver", "PMC200.2"),
            ("pmcid", "PMC202"),
            ("pmc", "202"),
            ("pmid", "118"),
        ):
            extra = f'<article-id pub-id-type="{kind}">{bad}</article-id>'
            with self.subTest(kind=kind):
                self.assertFalse(figures.references(doc, paper(extra_ids=extra))[0]["url"])
        same = """<article-id pub-id-type="pmcid-ver">PMC200.1</article-id>
                  <article-id pub-id-type="pmcid">PMC200</article-id>"""
        [ref] = figures.references(doc, paper(extra_ids=same))
        self.assertEqual(ref["url"], figures.HOST + "PMC200.1/image_1.png")
        self.assertEqual((ref["label"], ref["caption"]), ("Panel 1", "Synthetic results"))
        self.assertEqual((ref["id"], ref["revision"]), (PMID, 3))
        self.assertEqual(figures.references(doc, b"<root/>"), [])
        self.assertEqual(figures.references(doc, b"<root>" + paper() + paper() + b"</root>"), [])

    def test_missing_and_unsupported_references_stay_visible_without_download_links(self):
        body = (
            """<fig/><fig><label>"""
            + "L" * 200
            + """</label><caption>"""
            + "C" * 400
            + """</caption>
        <graphic href="normal.JPEG"/><graphic href="../x.png"/><graphic href="https://invalid/x.png"/>
        <graphic href="x.jpg?query=1"/><graphic href="x.svg"/></fig>"""
        )
        import_paper(paper(body=body))
        missing, valid, *unavailable = refs()
        self.assertEqual(missing["label"], "Figure 1")
        self.assertFalse(missing["url"])
        self.assertEqual(valid["url"], figures.HOST + "PMC200.1/normal.JPEG")
        self.assertEqual((len(valid["label"]), len(valid["caption"])), (130, 360))
        self.assertTrue(all(not r["url"] for r in unavailable))
        for filename in [
            "unlisted.png",
            "../x.png",
            "https://invalid/x.png",
            "x.svg",
            "f" * 180 + ".jpg",
        ]:
            with self.subTest(filename=filename), self.assertRaises(ValueError):
                figures.collect(PMID, 1, filename)
        self.fetch.assert_not_called()
        self.assertEqual(figures.scan(refs())["scanned"], 0)

    def test_collection_verifies_original_bytes_and_keeps_editions_separate(self):
        original, replacement = png(), png(seed=99)
        import_paper(paper())
        self.fetch.return_value = original
        self.assertEqual(figures.collect(PMID, 1, "image_1.png"), {"ok": True})
        [old] = refs()
        self.assertEqual(old["hash"], sha256(original).hexdigest())
        self.assertTrue(old["captured"])
        self.assertEqual(old["size"], len(original))
        self.assertEqual(
            figures.image(old["hash"]),
            dict(mime="image/png", data=base64.b64encode(original).decode()),
        )
        figures.collect(PMID, 1, "image_1.png")
        self.fetch.assert_called_once_with(figures.HOST + "PMC200.1/image_1.png")
        import_paper(paper("PMC200.2"))
        self.assertFalse(refs(2)[0]["hash"])
        self.fetch.return_value = replacement
        figures.collect(PMID, 2, "image_1.png")
        self.fetch.assert_called_with(figures.HOST + "PMC200.2/image_1.png")
        self.assertEqual(refs(2)[0]["hash"], sha256(replacement).hexdigest())
        self.assertEqual(refs(1), [old])
        with archive.connection() as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM forensic_media")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE forensic_media SET revision=7")

    def test_nonfigure_objects_and_corrupted_pixels_cannot_be_served_or_reused(self):
        doc = import_paper(paper())
        for asset in doc["assets"]:
            with self.assertRaises(ValueError):
                figures.image(asset["hash"])
        figures.collect(PMID, 1, "image_1.png")
        key = refs()[0]["hash"]
        with archive.connection() as db:
            db.execute("DROP TRIGGER protect_objects_UPDATE")
            db.execute("UPDATE objects SET payload=? WHERE hash=?", (png(seed=3), key))
        with self.assertRaises(ValueError):
            figures.image(key)
        with self.assertRaises(ValueError):
            figures.collect(PMID, 1, "image_1.png")
        with self.assertRaises(ValueError):
            figures.scan(refs())
        self.assertEqual(self.fetch.call_count, 1)

    def test_collection_bounds_and_decoder_errors_leave_no_saved_figure(self):
        import_paper(paper())
        self.assertEqual(figures.kind(b"\xff\xd8\xff"), "image/jpeg")
        for name, data in (
            ("unsupported", b"GIF89a"),
            ("oversized", png() + b"\0" * (4 * 1024 * 1024)),
            ("truncated", png()[:45]),
            ("narrow", png(width=31)),
        ):
            self.fetch.return_value = data
            with self.subTest(name=name), self.assertRaises(ValueError):
                figures.collect(PMID, 1, "image_1.png")
        self.assertFalse(refs()[0]["hash"])
        with archive.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM forensic_media").fetchone()[0], 0)

    def test_actual_png_decoder_and_pixel_comparison_keep_both_source_addresses(self):
        body = (
            FIGURE
            + """<fig><label>Missing</label></fig>
            <fig><label>Panel 3</label><graphic href="second.png"/></fig>"""
        )
        import_paper(paper(body=body))
        self.fetch.side_effect = [png(), png(flip=True)]
        for filename in ("image_1.png", "second.png"):
            figures.collect(PMID, 1, filename)
        sources = refs()
        result = figures.scan(sources)
        self.assertEqual((result["scanned"], result["checked"]), (2, 3))
        self.assertIn("sharp", result["decoder"])
        [match] = result["findings"]
        self.assertEqual((match["rule"], match["state"]), ("panel-identical", "review"))
        self.assertIn("horizontal reflection", match["summary"])
        for evidence, source in zip(match["evidence"], (sources[0], sources[2]), strict=True):
            self.assertEqual(evidence["image"], source["hash"])
            self.assertEqual((evidence["id"], evidence["revision"]), (PMID, 1))
            self.assertEqual(evidence["locator"], source["label"] + " · " + source["filename"])
            self.assertEqual(evidence["box"], dict(x=0, y=0, width=103, height=75))
            self.assertEqual((evidence["sourceWidth"], evidence["sourceHeight"]), (103, 75))

    def test_image_count_and_analysis_dimensions_are_bounded(self):
        import_paper(paper())
        self.fetch.return_value = png(width=800, height=100)
        figures.collect(PMID, 1, "image_1.png")
        [saved] = refs()
        checked = figures.scan([saved] * (figures.MAX_FILES + 1))
        self.assertTrue(checked["limited"])
        self.assertEqual(checked["scanned"], 12)
        box = checked["findings"][0]["evidence"][0]
        self.assertEqual((box["sourceWidth"], box["sourceHeight"]), (640, 80))
        tiny = base64.b64encode(png(32, 32)).decode()
        with self.assertRaises(ValueError):
            figures.invoke("scan", [tiny] * 13)
        with patch("lens.figures.shutil.which", return_value=None), self.assertRaises(ValueError):
            figures.scan([saved])
