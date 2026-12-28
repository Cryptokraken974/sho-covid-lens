import json
import unittest
from unittest.mock import patch

from lens.registry import get_registry


NCT = "NCT12345678"


@patch("lens.registry.fetch")
class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.protocol = {"identificationModule": {"nctId": NCT, "briefTitle": "Trial"}}
        self.study = {"protocolSection": self.protocol}

    def test_selects_current_protocol_and_preserves_input(self, fetch):
        self.protocol.update(
            {
                "statusModule": {
                    "studyFirstPostDateStruct": {"date": "2021-06-08"},
                    "primaryCompletionDateStruct": {"date": "2030-07", "type": "ESTIMATED"},
                    "lastUpdatePostDateStruct": {"date": "2023-08-03"},
                },
                "sponsorCollaboratorsModule": {
                    "leadSponsor": {"name": "Institute", "class": "NIH"}
                },
                "designModule": {
                    "designInfo": {
                        "allocation": "RANDOMIZED",
                        "maskingInfo": {
                            "masking": "DOUBLE",
                            "whoMasked": ["PARTICIPANT", "CARE_PROVIDER"],
                        },
                    }
                },
                "outcomesModule": {
                    "primaryOutcomes": [{"measure": "Time to discharge", "timeFrame": "28 days"}],
                    "secondaryOutcomes": [{"measure": "Status", "timeFrame": "7 days"}],
                    "otherOutcomes": [{"measure": "Follow-up"}],
                },
                "referencesModule": {
                    "references": [
                        {"pmid": "1234567", "type": "DERIVED"},
                        {"pmid": "invalid"},
                        {"citation": "Unlinked"},
                    ]
                },
            }
        )
        self.study["documentSection"] = {
            "largeDocumentModule": {
                "largeDocs": [
                    {"label": "Protocol", "date": "2020-03", "filename": "Prot_000.pdf"},
                ]
            }
        }
        fetch.return_value = json.dumps(self.study).encode()
        meta, url, raw, parsed = get_registry(NCT)
        fetch.assert_called_once_with(url)
        self.assertTrue(url.startswith(f"https://clinicaltrials.gov/api/v2/studies/{NCT}?fields="))
        self.assertNotIn("ContactsLocationsModule", url)
        self.assertEqual(fetch.return_value, raw)
        self.assertEqual(meta["url"], f"https://clinicaltrials.gov/study/{NCT}")
        self.assertEqual(meta["authors"], "Institute")
        self.assertEqual(meta["published"], "2021-06-08")
        self.assertEqual(
            meta["related"], [{"id": "1234567", "relation": "Registry reference (derived)"}]
        )
        sections = {s["heading"]: s for s in parsed["sections"]}
        self.assertIn("2030-07 (estimated)", sections["Registry timeline"]["text"])
        self.assertIn("2023-08-03", sections["Registry timeline"]["text"])
        self.assertIn("PARTICIPANT, CARE_PROVIDER", sections["Design and masking"]["text"])
        self.assertEqual(
            sections["Primary outcome 1"]["locator"],
            "protocolSection.outcomesModule.primaryOutcomes[0]",
        )
        self.assertIn("28 days", sections["Primary outcome 1"]["text"])
        self.assertIn("7 days", sections["Secondary outcome 1"]["text"])
        self.assertIn("Follow-up", sections["Other outcome 1"]["text"])
        self.assertEqual(parsed["supplements"], ["Protocol · 2020-03 · Prot_000.pdf"])

    def test_no_contact_projection_or_invented_outcome(self, fetch):
        self.protocol["contactsLocationsModule"] = {"centralContacts": [{"name": "Private"}]}
        self.protocol["sponsorCollaboratorsModule"] = {
            "leadSponsor": {"name": "Private", "class": "OTHER"}
        }
        self.study["resultsSection"] = {
            "outcomeMeasuresModule": {"outcomeMeasures": [{"title": "Result"}]}
        }
        fetch.return_value = json.dumps(self.study).encode()
        meta, _, _, parsed = get_registry(NCT)
        self.assertNotIn("Private", str((meta, parsed)))
        self.assertEqual(meta["published"], "")
        self.assertEqual(parsed["tables"], [])
        self.assertEqual(parsed["sections"], [])
        self.assertIn("primary outcome", " ".join(parsed["warnings"]))

    def test_invalid_key_cannot_trigger_requests(self, fetch):
        for key in ("NCT1234", NCT + "?query=x", "NCT１２３４５６７８", None):
            with self.subTest(key=key), self.assertRaises(ValueError):
                get_registry(key)
        fetch.assert_not_called()

    def test_rejects_mismatched_ids_and_malformed_records(self, fetch):
        self.protocol["identificationModule"]["nctId"] = "NCT87654321"
        mismatch = json.dumps(self.study).encode()
        self.protocol["identificationModule"]["nctId"] = NCT
        self.protocol["outcomesModule"] = {"primaryOutcomes": ["bad"]}
        for raw in (b"<html>", b"[]", b"{}", mismatch, json.dumps(self.study).encode()):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                fetch.return_value = raw
                get_registry(NCT)
