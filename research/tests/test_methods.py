"""Synthetic, offline controls for the trial conduct screens."""

import re
import unittest

from lens.methods import compare


def trial(masking="DOUBLE", roles=("PARTICIPANT", "OUTCOMES_ASSESSOR")):
    return {
        "designModule": {
            "designInfo": {"maskingInfo": {"masking": masking, "whoMasked": list(roles)}},
            "enrollmentInfo": {"count": 1600, "type": "ESTIMATED"},
        },
        "eligibilityModule": {"eligibilityCriteria": "Inclusion criteria\nAdults only"},
    }


def check(text, topic, protocol=None):
    results = compare({"abstract": text}, protocol if protocol is not None else trial())
    return next(c for c in results if c["topic"] == topic)


class MethodsTests(unittest.TestCase):
    def test_absence_never_passes(self):
        results = compare({}, {})
        self.assertEqual([r["topic"] for r in results], ["masking", "exclusions", "population"])
        for c in results:
            self.assertEqual(c["state"], "unclear")
            self.assertEqual(c["publication"], [])
            self.assertEqual(c["registry"], [])
        self.assertEqual(check("Open-label trial.", "masking", {})["state"], "unclear")

    def test_all_excerpts_are_literal_substrings_at_supplied_addresses(self):
        protocol = trial()
        protocol["eligibilityModule"]["eligibilityCriteria"] = (
            "Age ≥ 18 years. " * 70 + "\nExclusion Criteria:\n\nPregnancy."
        )
        locator = "body/sec[1]/block[1] #example"
        doc = {
            "abstract": "We studied an analysis population.",
            "article_abstract": "Eligibility criteria were changed in June.",
            "sections": [
                {
                    "locator": locator,
                    "heading": "Methods",
                    "text": "Participants were blinded to allocation. We performed an intention-to-treat analysis.",
                }
            ],
        }
        seen = set()
        for result in compare(doc, protocol):
            for source in result["registry"]:
                path, text = source["locator"], source["text"]
                self.assertTrue(path.startswith("protocolSection."))
                value = protocol
                for name in re.findall(r"\w+", path)[1:]:
                    value = value[int(name) if name.isnumeric() else name]
                self.assertIn(text, str(value))
                self.assertLessEqual(len(text), 650)
                seen.add(path)
            for source in result["publication"]:
                path, text = source["locator"], source["text"]
                self.assertIn(text, doc["sections"][0]["text"] if path == locator else doc[path])
                seen.add(path)
        self.assertIn("protocolSection.designModule.designInfo.maskingInfo.whoMasked[1]", seen)
        self.assertIn("protocolSection.designModule.enrollmentInfo.count", seen)
        self.assertTrue({locator, "article_abstract"}.issubset(seen))

    def test_open_label_design_and_interim_review(self):
        text = "This was an open-label platform trial. A committee reviewed unblinded interim data."
        self.assertEqual(check(text, "masking", trial("NONE", ()))["state"], "aligned")
        self.assertEqual(check(text, "masking")["state"], "review")
        self.assertEqual(
            check("This was a double-masked trial.", "masking", trial("NONE", ()))["state"],
            "review",
        )

    def test_role_specific_access(self):
        text = "An outcome assessor was accidentally unblinded during follow-up."
        c = check(text, "masking")
        self.assertEqual(c["state"], "review")
        self.assertEqual(c["publication"][0]["text"], text)
        self.assertNotEqual(
            check(text, "masking", trial("SINGLE", ("PARTICIPANT",)))["state"], "review"
        )
        self.assertEqual(
            check("Participants became aware of their assignment.", "masking")["state"], "review"
        )

    def test_non_events_do_not_imply_disclosure(self):
        for text in [
            "The pharmacist was unblinded to dispense medications.",
            "The investigator was unblinded.",
            "A previous open-label trial was larger.",
            "Participants were not unblinded.",
            "Participants were unblinded after database lock.",
            "Participants could be unmasked in an emergency.",
            "Investigators concealed the allocation sequence from patients.",
        ]:
            with self.subTest(text=text):
                self.assertNotEqual(check(text, "masking")["state"], "review")

    def test_labels_and_guesses_do_not_verify_masking(self):
        text = (
            "This double-blind trial measured guesses. "
            "Nine participants correctly identified their assignment."
        )
        c = check(text, "masking", trial("QUADRUPLE"))
        self.assertEqual(c["state"], "documented")
        self.assertIn("guesses", c["detail"])
        self.assertEqual(len(c["publication"]), 2)

    def test_eligibility_and_post_randomization_removals(self):
        c = check("Patients were excluded if they were pregnant.", "exclusions")
        self.assertEqual(c["state"], "documented")
        c = check(
            "Only adults could enroll initially, but eligibility was changed to include outpatients.",
            "exclusions",
        )
        self.assertEqual(c["state"], "review")
        self.assertIn("amendments", c["detail"])
        for text in [
            "After randomization, 18 participants were excluded because they did not meet eligibility criteria.",
            "Two randomized participants were removed from the analysis.",
            "Eight were excluded from the primary analysis.",
        ]:
            with self.subTest(text=text):
                self.assertEqual(check(text, "exclusions")["state"], "review")

    def test_distinguish_sensitivity_analyses_and_absent_exclusions(self):
        for sentence in [
            "In a sensitivity analysis we excluded randomized patients without data.",
            "No patients were excluded after randomization.",
            "Eligibility criteria were not changed.",
            "Before randomization, 4 patients were excluded.",
            "Participants who withdrew would be excluded after randomisation.",
            "One participant withdrew after randomization.",
        ]:
            with self.subTest(sentence=sentence):
                self.assertNotEqual(check(sentence, "exclusions")["state"], "review")

    def test_analysis_sets_without_platform_subtraction(self):
        for name in [
            "intention-to-treat",
            "modified intention to treat",
            "per-protocol",
            "as-treated",
            "complete-case",
            "mITT",
        ]:
            with self.subTest(name=name):
                c = check(
                    f"We used a {name} analysis. We randomly assigned 53 participants.",
                    "population",
                )
                self.assertEqual(c["state"], "documented")
                self.assertIn(name, c["publication"][0]["text"])
                self.assertNotIn("1547", c["summary"])
        self.assertEqual(
            check("We randomly assigned 53 participants.", "population")["state"], "unclear"
        )

    def test_imputation_explains_completion_gap(self):
        c = check(
            (
                "Among 1,000 patients who were randomized (mean age 51.2 years), "
                "899 (89.9%) completed the primary outcome assessment and the rest had outcomes imputed."
            ),
            "population",
        )
        self.assertEqual(c["state"], "review")
        self.assertIn("899 of 1,000", c["summary"])
        self.assertIn("= 101", c["detail"])
        self.assertIn("imputation", c["detail"])
        self.assertNotIn("excluded", c["summary"])

    def test_restricted_population_and_incomplete_signal(self):
        c = check(
            "Among 42 randomized participants who received medication, 12 were women.", "population"
        )
        self.assertEqual(c["state"], "review")
        self.assertIn("receipt", c["summary"])
        c = check("Among 42 randomized participants, 12 were women.", "population")
        self.assertEqual(c["state"], "unclear")
        c = check("In total, five patients had missing outcome data.", "population")
        self.assertEqual(c["state"], "documented")

    def test_analysis_set_summary_retains_modified_qualifier(self):
        for phrase in ("modified intention-to-treat", "mITT", "modified intent to treat"):
            with self.subTest(phrase=phrase):
                c = check(f"We used a {phrase} analysis.", "population")
                self.assertIn("modified", c["summary"])
        c = check("We used an intention-to-treat analysis.", "population")
        self.assertIn("intention to treat", c["summary"])
        self.assertNotIn("modified", c["summary"])
