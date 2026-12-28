"""Synthetic allocation examples. No registry or library access."""

import unittest

from lens import allocation, protocol


def screen(text, plan="RANDOMIZED"):
    info = {"allocation": plan} if plan else {}
    doc = {"abstract": text, "sections": [], "article_abstract": ""}
    trial = {"designModule": {"designInfo": info}}
    findings = allocation.checks(doc, trial)
    protocol._verify(doc, trial, findings)
    return {f["code"]: f for f in findings}


class AllocationTests(unittest.TestCase):
    def test_missing_data_and_labels_do_not_prove_assignment(self):
        for text in (
            "",
            "This was a double-blind randomized trial.",
            "We randomly assigned 53 participants.",
        ):
            out = screen(text, None)
            self.assertEqual(list(out), ["randomization", "concealment", "implementation"])
            for f in out.values():
                self.assertEqual(f["topic"], "allocation")
                self.assertEqual(f["role"], "")
                self.assertEqual(f["registry"], [])
                self.assertEqual(f["state"], "unclear")

    def test_registry_and_methods_addresses(self):
        article = {
            "sections": [
                {
                    "heading": "Allocation concealment",
                    "locator": "body/sec[2]/p[1]",
                    "text": "The allocation sequence was computer-generated. Allocation was concealed until after enrollment. Recruiters had no access to the allocation list.",
                }
            ],
            "abstract": "",
            "article_abstract": "",
        }
        trial = {"designModule": {"designInfo": {"allocation": "RANDOMIZED"}}}
        findings = allocation.checks(article, trial)
        protocol._verify(article, trial, findings)
        for f in findings:
            self.assertEqual(
                f["registry"],
                [
                    {
                        "locator": "protocolSection.designModule.designInfo.allocation",
                        "text": "RANDOMIZED",
                    }
                ],
            )
            self.assertEqual(f["publication"][0]["locator"], "body/sec[2]/p[1]")
            self.assertEqual(f["state"], "documented")

    def test_predictable_assignment_requires_review_in_a_randomized_study(self):
        for text in (
            "Patients were assigned by alternation.",
            "We assigned participants according to order of admission.",
            "We allocated participants to treatment arms according to their date of birth.",
            "Allocation was based on day of admission.",
            "Patients were allocated using the last digit of their medical record number.",
            "Treatment assignment was not random.",
            "This was a non-randomised clinical trial.",
        ):
            with self.subTest(text=text):
                result = screen(text)["randomization"]
                self.assertEqual(result["state"], "review")
                self.assertEqual(result["publication"][0]["text"], text)
                self.assertEqual(
                    screen(text, "NON_RANDOMIZED")["randomization"]["state"], "documented"
                )

    def test_sequence_custody_is_distinct_from_recruiter_access(self):
        findings = screen(
            "Statisticians generated a permuted-block randomization sequence. Assignments were concealed from investigators and participants; only pharmacies had access to the randomization sequence."
        )
        self.assertEqual(findings["randomization"]["state"], "documented")
        self.assertEqual(findings["concealment"]["state"], "documented")
        self.assertEqual(findings["implementation"]["state"], "unclear")
        self.assertIn("pharmacies", findings["implementation"]["publication"][0]["text"])

    def test_chance_method_and_inconsistent_registration(self):
        for text in (
            "We used a computer-generated randomisation schedule.",
            "Participants were assigned by a coin toss.",
            "We used a computer-generated random sequence.",
            "We assigned participants using a random number table.",
        ):
            with self.subTest(text=text):
                result = screen(text)
                self.assertEqual(result["randomization"]["state"], "documented")
                self.assertEqual(result["concealment"]["state"], "unclear")
                self.assertEqual(result["implementation"]["state"], "unclear")
                self.assertEqual(screen(text, "NON_RANDOMIZED")["randomization"]["state"], "review")

    def test_mechanism_and_gaps_are_distinct_from_intervention_masking(self):
        for text in (
            "An open-label study used central web-based randomization.",
            "Randomisation was performed centrally by telephone.",
            "Staff used sequentially numbered, opaque, sealed envelopes.",
            "The allocation list was concealed from recruiters.",
        ):
            self.assertEqual(screen(text)["concealment"]["state"], "documented")
        for text in (
            "Allocation was not concealed.",
            "The randomisation sequence was never concealed from recruiting staff.",
            "Allocation envelopes were unsealed before enrolment.",
        ):
            self.assertEqual(screen(text)["concealment"]["state"], "review")
        for text in (
            "Treatment allocation was not concealed from patients after assignment.",
            "The outcome assessors were blinded.",
            "Sealed envelopes were used.",
        ):
            self.assertEqual(screen(text)["concealment"]["state"], "unclear")

    def test_recruiter_access_and_denials(self):
        for text in (
            "Recruiters knew the next assignment.",
            "Enrolling investigators had access to the allocation sequence.",
            "The randomization list was available to staff who enrolled patients.",
        ):
            self.assertEqual(screen(text)["implementation"]["state"], "review")
        denied = "Recruiters did not have access to the allocation list."
        self.assertEqual(screen(denied)["implementation"]["state"], "documented")
        conflict = screen(denied + " Recruiters saw the next allocation.")["implementation"]
        self.assertEqual(conflict["state"], "review")
        self.assertEqual(len(conflict["publication"]), 2)

    def test_do_not_accuse_on_unrelated_negative_or_hypothetical_text(self):
        for text in (
            "Participants were not assigned by date of birth.",
            "We stratified by date of birth.",
            "Computer-generated random numbers were used for simulations.",
            "In a previous study patients were allocated by alternation.",
            "Patients would be assigned by alternation if the system failed.",
            "No patients were assigned by alternation.",
            "There was no evidence that allocation was not concealed.",
            "If recruiters knew the next assignment, selection could be biased.",
            "Recruiters never knew the next assignment.",
            "Only pharmacists had access to the randomization list.",
            "Recruiters saw the allocation sequence after database lock.",
            "Recruiters had access to the allocation list only once accrual ended.",
            "Recruiters guessed the next treatment assignment.",
        ):
            with self.subTest(text=text):
                for f in screen(text).values():
                    self.assertEqual(f["state"], "unclear")
