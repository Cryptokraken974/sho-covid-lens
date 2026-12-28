"""Synthetic controls for role-specific, passage-backed blinding checks."""

import unittest

from lens import blinding, protocol


def screen(text, roles=("PARTICIPANT", "OUTCOMES_ASSESSOR"), mode="DOUBLE", description=""):
    plan = {
        "designModule": {
            "designInfo": {
                "maskingInfo": {
                    "masking": mode,
                    "whoMasked": list(roles),
                    "maskingDescription": description,
                }
            }
        }
    }
    doc = {
        "abstract": "",
        "article_abstract": "",
        "sections": [{"text": text, "heading": "Methods", "locator": "Methods 2.1"}],
    }
    results = blinding.checks(doc, plan)
    protocol._verify(doc, plan, results)
    return {entry["code"].removeprefix("mask-"): entry for entry in results}


class TestBlinding(unittest.TestCase):
    def test_an_empty_record_never_passes(self):
        rows = blinding.checks({}, {})
        self.assertEqual(len(rows), 8)
        self.assertEqual(len({r["code"] for r in rows}), 8)
        self.assertTrue(all(r["topic"] == "masking" and r["state"] == "unclear" for r in rows))
        self.assertTrue(all(not r["registry"] and not r["publication"] for r in rows))

    def test_outcome_reviewers_are_distinct_from_care_providers(self):
        rows = screen(
            "Physicians who were unaware of the trial-group assignments reviewed records to determine whether symptoms met the case definition."
        )
        self.assertEqual(rows["assessor"]["state"], "aligned")
        self.assertEqual(rows["care"]["state"], "unclear")
        self.assertEqual(
            screen("The placebo tablets were similar in appearance.")["method"]["state"],
            "documented",
        )

    def test_treatment_guess_surveys_cannot_prove_disclosure(self):
        text = (
            "Participants with side effects were more likely to guess their treatment assignment."
        )
        rows = screen(text)
        self.assertEqual(rows["assessment"]["state"], "review")
        self.assertEqual(rows["patient"]["state"], "unclear")
        self.assertEqual(screen(text, (), "NONE")["assessment"]["state"], "documented")
        self.assertEqual(
            screen(text.replace("were more", "were not more"))["assessment"]["state"], "unclear"
        )
        self.assertEqual(
            screen("Patients correctly identified their assignment.")["assessment"]["state"],
            "documented",
        )

    def test_design_labels_alone_cannot_locate_a_masked_role(self):
        results = screen("This was a double-blind, placebo-controlled trial.")
        self.assertTrue(all(r["state"] == "unclear" for r in results.values()))
        results = screen("Both patients and clinicians knew their assignment.", (), "NONE")
        self.assertEqual(results["patient"]["state"], "documented")
        self.assertEqual(results["care"]["state"], "documented")
        self.assertFalse(any(r["state"] == "review" for r in results.values()))

    def test_compound_role_assignment_and_precise_registry_reference(self):
        text = "Study investigators, patients, care providers, and outcome assessors were blinded to the treatment assignments."
        result = screen(text)
        for key in ("patient", "assessor"):
            row = result[key]
            self.assertEqual(row["state"], "aligned")
            self.assertEqual(row["publication"], [{"locator": "Methods 2.1", "text": text}])
            self.assertTrue(any("whoMasked[1]" in e["locator"] for e in row["registry"]))
        self.assertEqual(result["investigator"]["state"], "documented")
        self.assertEqual(result["care"]["state"], "documented")
        self.assertEqual(result["analyst"]["state"], "unclear")

    def test_analyst_promise_must_be_explicit(self):
        text = "Data analysts were unblinded before database lock."
        result = screen(text, description="Data analysts will remain blinded to group assignment.")
        self.assertEqual(result["analyst"]["state"], "review")
        self.assertEqual(screen(text)["analyst"]["state"], "documented")
        for description in (
            "No analysts will be blinded.",
            "A double-blind design.",
            "Investigators will remain blinded.",
        ):
            with self.subTest(plan=description):
                self.assertEqual(
                    screen(text, description=description)["analyst"]["state"], "documented"
                )

    def test_role_specific_timing_and_counterevidence(self):
        early = "The treatment allocation was revealed to outcome assessors before scoring."
        result = screen(
            "Assessors were blinded to treatment. "
            + early
            + " Participants were unaware of their assigned treatment."
        )
        self.assertEqual(result["assessor"]["state"], "review")
        self.assertEqual(result["assessor"]["publication"][0]["text"], early)
        self.assertEqual(len(result["assessor"]["publication"]), 2)
        self.assertIn("timing", result["assessor"]["detail"])
        self.assertEqual(result["patient"]["state"], "aligned")
        self.assertEqual(
            screen(early, ("PARTICIPANT",), "SINGLE")["assessor"]["state"], "documented"
        )

    def test_direct_disclosure_distinguishes_unknown_timing(self):
        for phrase in (
            "Participants became aware of their assignment.",
            "The participant was informed of the treatment allocation.",
            "A patient was not blinded.",
            "The participants were accidentally unmasked.",
        ):
            with self.subTest(text=phrase):
                result = screen(phrase)["patient"]
                self.assertEqual(result["state"], "review")
                self.assertIn("unresolved", result["detail"])

    def test_safeguards_are_not_disclosures(self):
        for text in (
            "Unblinded pharmacists dispensed treatment to participants.",
            "The pharmacist was unblinded.",
            "The data monitoring committee reviewed unblinded interim data.",
            "Nine patients correctly guessed their allocation.",
            "An outcome assessor could be unmasked in an emergency.",
            "If the investigator needed access, participants were unblinded.",
            "Patients were not unblinded.",
            "No patients were unblinded.",
            "None of the patients were unblinded.",
            "Participants were unblinded after database lock.",
            "Participants were unblinded after the trial ended.",
            "Patients were unblinded for a medical emergency.",
            "An outcome assessor was unblinded to laboratory test results.",
            "Participants were aware of their assignment before randomization.",
            "Investigators concealed the allocation sequence from patients.",
            "In another trial participants were unmasked.",
            "We assessed whether participants were unmasked.",
        ):
            with self.subTest(text=text):
                self.assertFalse(any(r["state"] == "review" for r in screen(text).values()))

    def test_emergencies_and_post_trial_releases_retain_evidence(self):
        for text in (
            "A patient was unblinded for emergency treatment.",
            "Participants were unblinded after the database was locked.",
            "The patient was unblinded following the final assessment.",
        ):
            with self.subTest(text=text):
                result = screen(text)["patient"]
                self.assertEqual(result["state"], "documented")
                self.assertEqual(result["publication"][0]["text"], text)

    def test_matching_procedures_and_sensory_differences(self):
        self.assertEqual(screen("We used a matching placebo.")["method"]["state"], "documented")
        self.assertEqual(
            screen("The tablets were identical in appearance.")["method"]["state"], "documented"
        )
        different = "The active tablets and placebo differed in taste."
        self.assertEqual(screen(different)["method"]["state"], "review")
        self.assertEqual(screen(different, (), "NONE")["method"]["state"], "documented")
        for wording in ("differed", "were not identical"):
            text = f"The tablets {wording} in appearance."
            self.assertEqual(screen(text)["method"]["state"], "review")
        self.assertEqual(
            screen("The tablets appeared distinguishable by taste.")["method"]["state"], "unclear"
        )
        self.assertEqual(
            screen("The placebo was not distinguishable from the drug.")["method"]["state"],
            "unclear",
        )

    def test_concrete_early_code_break_and_exceptions(self):
        self.assertEqual(
            screen("The treatment code was broken before assessment.")["release"]["state"], "review"
        )
        self.assertEqual(
            screen("The blind was broken for emergency rescue before assessment.")["release"][
                "state"
            ],
            "documented",
        )
        self.assertEqual(
            screen("The treatment code was never broken.")["release"]["state"], "unclear"
        )
        self.assertEqual(
            screen("The treatment code was broken after study completion.")["release"]["state"],
            "documented",
        )
