"""Public counts and synthetic boundaries for the IR45 document search."""

import json
import unittest
from pathlib import Path

from scripts.ir45_correspondence import (
    NAME_RE,
    attachment,
    pbrer_search,
    selection,
    terms,
)

REPORT = json.loads(
    (
        Path(__file__).resolve().parents[1]
        / "data/trial-integrity/ir45_correspondence.json"
    ).read_text()
)


class Correspondence(unittest.TestCase):
    def test_scope(self):
        self.assertIsNone(
            selection("80_BLA 125752-0_01-12-2022_Telecon_Information Reques.pdf")
        )
        self.assertEqual(
            selection("84_BLA 125752-0_01-13-2022_Telecon_Information Reques.pdf"),
            "FDA 84",
        )
        self.assertEqual(
            selection("123b_BLA 125752-10_03-18-2022_Memo_Review.pdf"), "FDA 123b"
        )
        self.assertEqual(selection("125752_S46_M1_cover-0046.pdf"), "S46 cover")
        self.assertEqual(selection("125752_S46_M1_form-356h-0046.pdf"), "S46 form")
        self.assertIsNone(selection("125752_S5001_M1_cover-5001.pdf"))
        self.assertIsNone(selection("125752_S55_M1_pbrer.pdf"))

    def test_terms(self):
        self.assertTrue(NAME_RE.search("rsp-req45-13jan2022.pdf"))
        self.assertFalse(NAME_RE.search("rsp-req450-other.pdf"))
        for sample in [
            "Information Request#45",
            "IR # 045",
            "sequence No. 0046",
            "amendment 46",
            "125752/046",
        ]:
            self.assertIn("reference", terms(sample))
        self.assertNotIn("reference", terms("IR #46 on lot testing"))
        for sample in [
            "acute myocardial infarction",
            "chest discomfort",
            "chest pain",
            "NSTEMI",
            "heart attack",
        ]:
            self.assertIn("requested_terms", terms(sample))
        self.assertNotIn("requested_terms", terms("Myocarditis and pericarditis"))
        self.assertEqual(terms("revised label"), {"revision_words"})

    def test_coverage(self):
        c = REPORT["coverage"]
        self.assertEqual(
            (c["archives"], c["members"], c["fda_records"]), (24, 3295, 45)
        )
        self.assertEqual(
            (c["documents"], c["sponsor_reviewed"], c["sponsor_members"]), (91, 44, 44)
        )
        self.assertEqual(
            sum(c["by_type"].values()) + c["final_fda_documents"], c["documents"]
        )
        self.assertEqual(len(REPORT["sha256"]), c["documents"])
        self.assertEqual(
            sum(x["reviewed"] for x in REPORT["timeline"]), c["sponsor_reviewed"]
        )
        self.assertEqual(
            sum(x["members"] for x in REPORT["timeline"]), c["sponsor_members"]
        )
        self.assertEqual(
            [x["sequence"] for x in REPORT["timeline"]], [*range(46, 54), 55, 57]
        )
        self.assertEqual(REPORT["timeline"][0]["date"], "January 14, 2022")

    def test_attachments(self):
        self.assertEqual(attachment("125752_S55_M1_pbrer.pdf"), "S55 pbrer")
        self.assertEqual(
            attachment("125752_S48_M1_draft-labeling-text-patient-info-redline.docx"),
            "S48 label_docx redline",
        )
        c = REPORT["coverage"]
        self.assertEqual((c["pdfs"], c["docx"]), (83, 8))
        self.assertEqual(c["pdf_pages"], c["pages"])
        self.assertTrue(
            all(row["reviewed"] == row["members"] for row in REPORT["timeline"])
        )
        a = REPORT["pbrer"]
        self.assertEqual(a["pdf_pages"], 13123)
        self.assertEqual(a["all_three_terms"], 71)
        self.assertEqual(a["three_and_p301"], 0)
        self.assertEqual(a["any_term_and_p301"], 5)
        self.assertEqual(a["matching_pages"]["reference"], 0)

    def test_cooccurrence(self):
        result = pbrer_search(
            [
                "Chest pain Chest pain P301",
                "Chest discomfort Myocardial infarction",
                "Chest pain Chest discomfort Myocardial infarction Placebo",
            ]
        )
        self.assertEqual(result["all_three_terms"], 1)
        self.assertEqual(result["three_and_placebo"], 1)
        self.assertEqual(result["any_term_and_p301"], 1)
        self.assertEqual(result["three_and_p301"], 0)
        self.assertEqual(result["matching_pages"]["chest_pain"], 2)

    def test_hits(self):
        self.assertEqual(
            REPORT["hits"]["request_or_sequence"],
            ["FDA 84", "S46 cover", "S46 form", "S46 reply"],
        )
        self.assertEqual(
            REPORT["hits"]["symptom_or_infarction"],
            [
                "FDA 84",
                "S46 reply",
                "S53 label_docx recipient",
                "S53 label_pdf recipient",
                "S55 pbrer",
            ],
        )
        self.assertTrue(
            all(source["url"].startswith("https://") for source in REPORT["sources"])
        )
        self.assertNotIn("@", json.dumps(REPORT))
