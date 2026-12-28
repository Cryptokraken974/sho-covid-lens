"""Offline tests for local AI passage selection and independent verification."""

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lens import archive, integrity_ai as ai


PLAN = dict(filename="Prot_000.pdf", page=7, text="Patients will remain blinded to assignment.")
PAPER = "Patients were unblinded before outcome assessment."
CHECKS = [dict(topic="masking", plans=[PLAN])]
MODEL = dict(name=ai.MODEL, digest="a" * 64)
TAGS = dict(models=[MODEL])


def answer(**patient):
    rows = {
        role: dict(plan=0, planned="unknown", paper=0, reported="unknown", timing="unclear")
        for role in ai.ROLES
    }
    rows["patient"].update(patient)
    return rows


def response(**overrides):
    data = answer(plan=1, planned="masked", paper=1, reported="aware", timing="before_outcome")
    return (
        dict(model=ai.MODEL, done=True, done_reason="stop", message=dict(content=json.dumps(data)))
        | overrides
    )


class PassageTests(unittest.TestCase):
    def test_only_selected_excerpts_reach_the_prompt(self):
        doc = dict(
            abstract=PAPER.lower(),
            sections=[
                dict(heading="Blinding", locator="p. 7", text=PAPER),
                dict(heading="Discussion", locator="p. 8", text="Investigators were unblinded."),
                dict(
                    heading="Methods",
                    locator="p. 5",
                    text="Other trials masked participants. Patients wore surgical masks. "
                    "Patients were masked using cloth masks. The trial was double-blind.",
                ),
            ],
        )
        checks = CHECKS * 2 + [dict(topic="allocation", plans=[dict(text="Concealed sequence.")])]
        pool = ai.passages(doc, checks)
        self.assertEqual(pool, dict(plan=[PLAN], paper=[dict(locator="p. 7", text=PAPER)]))
        body = ai._body(pool)
        content = json.loads(body["messages"][-1]["content"])
        self.assertEqual(
            content, dict(plan=[dict(id=1, text=PLAN["text"])], paper=[dict(id=1, text=PAPER)])
        )
        schema = body["format"]
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(set(schema["required"]), set(ai.ROLES))
        role = schema["properties"]["patient"]
        self.assertFalse(role["additionalProperties"])
        for source in ("plan", "paper"):
            self.assertEqual(role["properties"][source]["enum"], [0, 1])

    def test_bounds_apply_separately_and_preserve_verbatim_text(self):
        for size in (0, 450):
            entries = [
                dict(text=f"Patients were blinded in arm {i} " + "x" * size + ".")
                for i in range(25)
            ]
            doc = dict(abstract=" ".join(e["text"] for e in entries))
            pool = ai.passages(doc, [dict(topic="masking", plans=entries)])
            for source, budget in (("paper", 5300), ("plan", 4200)):
                texts = [e["text"] for e in pool[source]]
                self.assertEqual(texts, [e["text"] for e in entries[: len(texts)]])
                self.assertLessEqual(sum(map(len, texts)), budget)
                self.assertEqual(len(texts), 18 if not size else budget // len(entries[0]["text"]))

    def test_rejects_invented_roles_fields_labels_and_passage_ids(self):
        pool = ai.passages(dict(abstract=PAPER), CHECKS)
        missing = answer()
        del missing["care"]
        for invalid in (
            None,
            missing,
            answer() | {"new_role": {}},
            answer(quote="Invented evidence."),
            answer(planned="aware"),
            answer(reported="fraud"),
            answer(timing="early"),
            answer(plan=True),
            answer(plan=2),
            answer(paper=-1),
            answer(paper=1.0),
            answer(paper="1"),
        ):
            with self.subTest(data=invalid), self.assertRaises(ValueError):
                ai.validate(invalid, pool)

    def test_unsupported_disclosures_drop_only_the_affected_evidence(self):
        for text in (
            "Assessors were unblinded before outcome assessment.",
            "Patients were informed of possible side effects before treatment assignment.",
            "Patients provided informed consent before randomization.",
            "Patients were aware of their symptoms.",
            "Patients were blinded while assessors knew their assignments.",
            "Patients were told about the allocation sequence before randomization.",
            "We examined whether patients knew their treatment assignment.",
            "Patients were unblinded in a medical emergency.",
            "Patients were unaware of the allocation.",
            "Patients were not informed of treatment assignment.",
            "Patients could be unblinded if medically necessary.",
            "Patients correctly guessed which treatment they were given and reported being aware.",
            "The pharmacist knew which treatment patients received.",
            "The monitoring committee knew the treatment assignment of patients.",
        ):
            with self.subTest(text=text):
                pool = ai.passages(dict(abstract=text), CHECKS)
                data = answer(
                    plan=1, planned="masked", paper=1, reported="aware", timing="before_outcome"
                )
                rows, skipped = ai.validate(data, pool)
                self.assertEqual(skipped, 1)
                expected = answer(plan=1, planned="masked")["patient"]
                self.assertIn(dict(expected, code="mask-patient"), rows)

    def test_role_specific_timing_and_plan_can_be_verified_together(self):
        publication = "The outcome assessors were told the treatment assignments before they scored the primary outcome."
        plan = "Outcome assessors and participants will be blinded to the treatment assignments until the last outcome review."
        pool = ai.passages(
            dict(abstract=publication), [dict(topic="masking", plans=[dict(PLAN, text=plan)])]
        )
        data = answer(plan=1, planned="masked")
        data["assessor"].update(
            plan=1, planned="masked", paper=1, reported="aware", timing="before_outcome"
        )
        rows, skipped = ai.validate(data, pool)
        self.assertEqual(skipped, 0)
        for role in ("patient", "assessor"):
            self.assertIn(dict(data[role], code="mask-" + role), rows)

    def test_plan_polarity_and_conditional_exceptions_need_support(self):
        for text, accepted in (
            ("Patients will be blinded to treatment.", "masked"),
            ("Patients will have access to their treatment assignment.", "access"),
            ("Patients may be unblinded in an emergency.", "exception"),
            ("Patients were enrolled in a double-blind trial.", "unknown"),
            ("Patients will not be blinded.", "unknown"),
            ("No patients will be blinded.", "unknown"),
            ("Patients will be informed about potential adverse events.", "unknown"),
        ):
            pool = dict(plan=[dict(PLAN, text=text)], paper=[])
            for label in ("masked", "access", "exception"):
                with self.subTest(text=text, label=label):
                    rows, skipped = ai.validate(answer(plan=1, planned=label), pool)
                    self.assertEqual(skipped, int(label != accepted))
                    expected = answer(plan=1, planned=label) if label == accepted else answer()
                    self.assertIn(dict(expected["patient"], code="mask-patient"), rows)

    def test_outcome_assessment_in_a_timing_phrase_does_not_name_an_assessor(self):
        pool = ai.passages(dict(abstract=PAPER), CHECKS)
        data = answer(paper=1, reported="aware", timing="before_outcome")
        data["assessor"].update(data["patient"])
        rows, skipped = ai.validate(data, pool)
        self.assertEqual(skipped, 1)
        self.assertIn(dict(answer()["assessor"], code="mask-assessor"), rows)

    def test_unsupported_timing_is_removed_without_erasing_the_disclosure(self):
        for wording, supported in (
            ("before assessment", "before_outcome"),
            ("during endpoint scoring", "before_outcome"),
            ("after the final assessment", "after_assessment"),
            ("after outcomes were assessed", "after_assessment"),
            ("after randomization", "unclear"),
            ("after one assessment but before the final assessment", "unclear"),
            ("", "unclear"),
        ):
            pool = ai.passages(dict(abstract=f"Patients knew their assignment {wording}."), [])
            for timing in ai.TIMING:
                with self.subTest(text=wording, timing=timing):
                    data = answer(paper=1, reported="aware", timing=timing)
                    rows, _ = ai.validate(data, pool)
                    checked = timing if timing == supported else "unclear"
                    self.assertIn(dict(data["patient"], code="mask-patient", timing=checked), rows)

    def test_unsupported_plan_and_non_disclosure_timing_are_removed(self):
        pool = ai.passages(dict(abstract="Patients were unaware of treatment assignment."), CHECKS)
        data = answer(paper=1, reported="masked", timing="before_outcome")
        data["assessor"].update(plan=1, planned="masked")
        rows, skipped = ai.validate(data, pool)
        self.assertEqual(skipped, 1)
        self.assertIn(dict(answer()["assessor"], code="mask-assessor"), rows)
        expected = answer(paper=1, reported="masked")["patient"]
        self.assertIn(dict(expected, code="mask-patient"), rows)

    def test_no_citation_and_unknown_label_cannot_yield_a_lead(self):
        pool = ai.passages(dict(abstract=PAPER), CHECKS)
        data = answer(plan=1, reported="aware", timing="before_outcome")
        rows, skipped = ai.validate(data, pool)
        self.assertEqual(skipped, 2)
        self.assertIn(dict(answer()["patient"], code="mask-patient"), rows)


class TransportTests(unittest.TestCase):
    @patch.object(ai.request, "build_opener")
    def test_chat_stays_on_loopback_without_proxies_or_redirects(self, opener):
        client = opener.return_value
        client.open.return_value = BytesIO(b'{"done":true}')
        self.assertEqual(ai._local("chat", {"model": ai.MODEL}), {"done": True})
        proxy, redirects = opener.call_args.args
        self.assertEqual(proxy.proxies, {})
        self.assertIsNone(
            redirects.redirect_request(None, None, 302, "", {}, "https://example.org")
        )
        req = client.open.call_args.args[0]
        self.assertEqual(req.full_url, "http://127.0.0.1:11434/api/chat")
        self.assertEqual(json.loads(req.data), {"model": ai.MODEL})

    @patch.object(ai.request, "build_opener")
    def test_unavailable_or_malformed_local_responses_fail_without_fallback(self, opener):
        client = opener.return_value
        client.open.side_effect = [OSError(), BytesIO(b"malformed"), BytesIO(b"[]")]
        for _ in range(3):
            with self.assertRaises(ValueError):
                ai._local("tags")
        self.assertEqual(client.open.call_count, 3)


class LocalReviewTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(archive, "store_dir", return_value=Path(directory)))
        self.enterContext(
            patch.object(archive, "connection", side_effect=AssertionError("Database"))
        )
        self.enterContext(
            patch.object(ai.request, "build_opener", side_effect=AssertionError("Network"))
        )
        self.local = self.enterContext(patch.object(ai, "_local"))

    def test_records_sources_model_and_hash_of_actual_request(self):
        self.local.side_effect = [TAGS, response(), TAGS]
        result = ai.review(dict(abstract=PAPER), CHECKS)
        self.assertEqual([c.args[0] for c in self.local.call_args_list], ["tags", "chat", "tags"])
        body = self.local.call_args_list[1].args[1]
        self.assertEqual(result["prompt_sha256"], sha256(archive.encode(body).encode()).hexdigest())
        self.assertEqual(result["model"], ai.MODEL)
        self.assertEqual(result["digest"], MODEL["digest"])
        self.assertEqual(result["inputs"]["paper"], [dict(locator="abstract", text=PAPER)])
        self.assertEqual(result["inputs"]["plan"], [PLAN])
        self.assertEqual(result["discarded"], 0)
        expected = answer(
            plan=1, planned="masked", paper=1, reported="aware", timing="before_outcome"
        )
        self.assertIn(dict(expected["patient"], code="mask-patient"), result["leads"])

    def test_rejects_missing_remote_or_unidentifiable_model_before_chat(self):
        for models in (
            [],
            None,
            [None],
            [dict(MODEL, digest=None)],
            [dict(MODEL, name="other")],
            [dict(MODEL, digest="bad")],
            [dict(MODEL, remote_model="remote")],
            [dict(MODEL, remote_host="remote")],
        ):
            with self.subTest(models=models), self.assertRaises(ValueError):
                self.local.reset_mock()
                self.local.return_value = dict(models=models)
                ai.review({}, [])
            self.local.assert_called_once_with("tags")

    def test_model_change_incomplete_or_invalid_response_cannot_be_saved(self):
        for reply, tags in (
            (response(), dict(models=[dict(MODEL, digest="b" * 64)])),
            (response(model="other"), TAGS),
            (response(done=False), TAGS),
            (response(done="true"), TAGS),
            (response(done_reason="length"), TAGS),
            (response(message={}), TAGS),
            (response(message=dict(content="invalid JSON")), TAGS),
            (response(message=dict(content="{}")), TAGS),
        ):
            with self.subTest(reply=reply, tags=tags), self.assertRaises(ValueError):
                self.local.side_effect = [TAGS, reply, tags]
                ai.review(dict(abstract=PAPER), CHECKS)

    def test_busy_reviewer_never_contacts_model(self):
        with (
            patch.object(ai.fcntl, "flock", side_effect=BlockingIOError),
            self.assertRaises(ValueError),
        ):
            ai.review({}, [])
        self.local.assert_not_called()
