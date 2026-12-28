"""Contract, audit arithmetic and source checks for the frozen December report."""

import json
import unittest
from hashlib import sha256
from urllib.parse import urlparse

from lens.vaccine_scan import (
    OUT,
    ROOT,
    TRIALS,
    document_text,
    eu_rows,
    fraction_scan,
    registry,
)


def load(part):
    return json.loads((OUT / (part + ".json")).read_text())


DOCS = [load(k) for k in ("pfizer", "moderna", "az", "registry", "micro")]
SOURCES = [x for d in DOCS for x in d["sources"]]
INDEX = {x["id"]: x for x in SOURCES}
FINDINGS = [x for d in DOCS for x in d["findings"]]
SCANS = load("scan")["files"]


class Vaccines(unittest.TestCase):
    def test_links(self):
        self.assertEqual(len(INDEX), len(SOURCES))
        self.assertEqual(len({x["id"] for x in FINDINGS}), len(FINDINGS))
        self.assertEqual(
            {s["file"] for s in SOURCES if "archiveUrl" not in s}, set(SCANS)
        )
        for s in SOURCES:
            self.assertEqual(urlparse(s["url"]).scheme, "https")
            self.assertNotIn("/", s["file"])
        for x in FINDINGS:
            self.assertIn(x["id"].split("-")[0], {"pfizer", "moderna", "az"})
            self.assertIn(x["state"], {"issue", "question", "verified", "explained"})
            for field in (
                "evidence",
                "interpretation",
                "refs",
                "next",
                "summary",
                "title",
                "area",
            ):
                self.assertTrue(x[field], x["id"])
            for r in x["refs"]:
                s = INDEX[r["id"]]
                if r.get("page"):
                    self.assertIn(r["page"], range(1, SCANS[s["file"]]["pages"] + 1))
        self.assertEqual(len(load("micro")["sources"]), 5)
        self.assertTrue(all(x["area"] == "Records" for x in load("micro")["findings"]))
        for s in load("micro")["sources"]:
            self.assertNotIn(s["file"], SCANS)
            self.assertEqual(len(s["sha256"]), 64)

    def test_disclosures(self):
        a = load("aggregates")
        self.assertEqual(a["files_verified"], 5)
        p = a["pfizer"]["age16plus"]
        self.assertEqual(p["classification_discrepancies"], 0)
        self.assertEqual(sum(p["excluded"]), 1729)
        self.assertEqual(p["any_reason"]["deviations"], [240, 58])
        self.assertEqual(p["any_reason"]["early_disclosure"], [44, 11])
        self.assertEqual(a["pfizer"]["death"]["vaccinated_under_62_days"], 6)
        self.assertEqual(a["moderna"]["COVIDA"]["proxy_censored"], [55, 744])

    def test_fractions(self):
        x = fraction_scan(
            [
                "4,885/19,525 (2.5%) 2/5 [40.0%] 30/5807 (0·5%) 2/0 (0.0%)",
                "2 / 337 (<0.1) 3/7 (42.9)",
            ]
        )
        self.assertEqual(x["total"], 5)
        self.assertEqual(x["skipped"], 1)
        self.assertEqual([z["page"] for z in x["flags"]], [1, 2])
        self.assertEqual(x["flags"][0]["computed"], 25.01921)
        self.assertEqual(
            sum(len(s.get("fractions", {}).get("flags", [])) for s in SCANS.values()),
            29,
        )

    def test_balance(self):
        studies = [s["registry"] for s in SCANS.values() if s.get("registry")]
        self.assertEqual(len(studies), 7)
        self.assertFalse(any(s["flags"] for s in studies))
        self.assertTrue(all(row["balanced"] for s in studies for row in s["flow"]))
        self.assertEqual(sum(s["stats"]["rows"] for s in studies), 40264)
        self.assertEqual(sum(s["stats"].get("missing", 0) for s in studies), 2)

    def test_primary(self):
        for id in ["pfizer-primary", "moderna-primary", "az-oxford-interim"]:
            c = next(f["calc"] for f in FINDINGS if f["id"] == id)
            a, b = c["cases"]
            n, m = c["base"]
            self.assertEqual(round(100 * (1 - (a / n) / (b / m)), 1), c["reported"])

    @unittest.skipUnless(
        (ROOT / "eu-pfizer.html").is_file(), "local archive unavailable"
    )
    def test_source_files(self):
        for file, s in SCANS.items():
            self.assertEqual(
                sha256((ROOT / file).read_bytes()).hexdigest(), s["sha256"], file
            )
        for id in TRIALS:
            if "registry" in SCANS[id + ".json"]:
                self.assertEqual(
                    registry(json.loads((ROOT / (id + ".json")).read_text())),
                    SCANS[id + ".json"]["registry"],
                )
        for i, k in enumerate(["eu-pfizer-1.html", "eu-pfizer.html"]):
            s = document_text(ROOT / k)
            self.assertIn("Death - - 18 16", s)
            row = eu_rows(s)
            self.assertEqual(len(row), 28)
            self.assertEqual(sum(x > 0 for x in row), 6 if i else 0)
