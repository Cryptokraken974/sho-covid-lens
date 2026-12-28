import json
import unittest

from lens import build, rules


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(build.DATA.read_text(encoding="utf-8"))
        self.report = build.project(self.data)
        self.cases = {case["id"]: case for case in self.report["cases"]}

    def evaluate(self, key, *, docs=None, results=None):
        case = self.cases[key]
        return rules.evaluate(case["rule"], case["claim"]["id"],
                              case["sources"] if docs is None else docs,
                              case["results"] if results is None else results)

    def test_public_contract_and_reproducibility(self):
        self.assertEqual(self.report, build.project(self.data))
        self.assertEqual(self.report["schema"], "covid-lens/review-v1")
        self.assertEqual(self.report["ruleset"], rules.VERSION)
        self.assertEqual({m["id"] for m in self.report["methods"]}, set(rules.METHODS))
        self.assertRegex(self.report["input_sha256"], r"^[a-f0-9]{64}$")
        self.assertNotIn('"expected":', json.dumps(self.report))
        self.assertEqual({k: c["state"] for k, c in self.cases.items()}, {
            "activ-6": "corrected", "recovery": "review", "orchid": "review",
            "boulware": "outside_scope", "gautret": "excluded", "mehra": "excluded",
        })
        for case in self.cases.values():
            dates = [d["published_on"] for d in case["sources"]]
            self.assertEqual(dates, sorted(dates))
            self.assertEqual(case["claim"]["id"], case["comparison"]["claim_id"])
            self.assertEqual(case["study"]["id"], case["comparison"]["study_id"])

    def test_projection_orders_versions_and_keeps_raw_percentages(self):
        self.data["results"].reverse()
        next(r for r in self.data["results"] if r["id"] == "orchid-final")["treatment_pct"] = 10.5
        report = build.project(self.data)
        self.assertNotEqual(report["input_sha256"], self.report["input_sha256"])
        cases = {c["id"]: c for c in report["cases"]}
        self.assertEqual(cases["recovery"]["results"], self.cases["recovery"]["results"])
        result = cases["orchid"]["results"][0]
        self.assertEqual(result["treatment_pct"], 10.5)
        self.assertEqual(result["checks"], [
            {"arm": "treatment", "computed": 10.4, "state": "review"},
            {"arm": "control", "computed": 10.6, "state": "matched"},
        ])

    def test_expected_is_an_assertion_and_prose_is_not_evidence(self):
        case = next(c for c in self.data["cases"] if c["id"] == "orchid")
        case.update(title="Excluded", summary="Corrected", explanation="Clear")
        case["expected"] = "excluded"
        with self.assertRaisesRegex(ValueError, "orchid: expected excluded, observed review"):
            build.project(self.data)
        case["expected"] = "review"
        result = next(r for r in self.data["results"] if r["id"] == "orchid-final")
        result.update(randomized_treatment_n=241, randomized_control_n=236)
        with self.assertRaisesRegex(ValueError, "orchid: expected review, observed clear"):
            build.project(self.data)

    def test_percentage_ties_zero_and_missing_inputs(self):
        row = dict(treatment_n=16, treatment_events=1, treatment_pct=6.3,
                   control_n=16, control_events=0, control_pct=0)
        self.assertEqual(rules.percentages(row), [
            {"arm": "treatment", "computed": 6.3, "state": "matched"},
            {"arm": "control", "computed": 0.0, "state": "matched"},
        ])
        row.update(treatment_events=None, control_pct=None)
        self.assertEqual(rules.percentages(row), [
            {"arm": "treatment", "computed": None, "state": "unassessed"},
            {"arm": "control", "computed": 0.0, "state": "unassessed"},
        ])

    def test_notices_must_match_action_and_report_status(self):
        for key in ("activ-6", "gautret", "mehra"):
            with self.subTest(case=key):
                docs = self.cases[key]["sources"]
                reports = [d for d in docs if d["role"] == "report"]
                self.assertEqual(self.evaluate(key, docs=reports), "unassessed")
                notice = next(d for d in docs if d["role"] == "notice")
                self.assertEqual(self.evaluate(key, docs=reports + [dict(notice, kind="protocol")]), "unassessed")
                reports[-1]["status"] = "current"
                self.assertEqual(self.evaluate(key), "unassessed")

    def test_notice_for_another_report_cannot_trigger_a_decision(self):
        for key in ("activ-6", "gautret", "mehra"):
            with self.subTest(case=key):
                notice = next(d for d in self.cases[key]["sources"] if d["role"] == "notice")
                notice["notice_for_id"] = "orchid-final"
                self.assertEqual(self.evaluate(key), "unassessed")
        bad = next(d for d in self.data["documents"] if d["id"] == "activ-notice")
        bad["notice_for_id"] = "orchid-final"
        with self.assertRaisesRegex(ValueError, "invalid notice target"):
            build.project(self.data)

    def test_version_checks_require_both_results_and_explicit_lineage(self):
        for key in ("activ-6", "recovery"):
            with self.subTest(case=key):
                case = self.cases[key]
                self.assertEqual(self.evaluate(key, results=case["results"][1:]), "unassessed")
                self.assertEqual(self.evaluate(key, results=case["results"][::-1]), "unassessed")
                for doc in case["sources"]:
                    doc["supersedes_id"] = None
                self.assertEqual(self.evaluate(key), "unassessed")

    def test_correction_requires_changed_total(self):
        old, new = self.cases["activ-6"]["results"]
        new.update(treatment_n=old["treatment_n"], control_n=old["control_n"])
        self.assertEqual(self.evaluate("activ-6"), "clear")

    def test_follow_up_needs_later_cutoff_and_complete_counts(self):
        old, new = self.cases["recovery"]["results"]
        for change in ({"cutoff": None}, {"cutoff": old["cutoff"]}, {"control_events": None}):
            with self.subTest(change=change):
                self.assertEqual(self.evaluate("recovery", results=[old, dict(new, **change)]), "unassessed")
        new.update(treatment_events=old["treatment_events"])
        self.assertEqual(self.evaluate("recovery"), "review")
        new.update(control_events=old["control_events"])
        self.assertEqual(self.evaluate("recovery"), "clear")

    def test_denominators_need_both_randomized_counts(self):
        row = self.cases["orchid"]["results"][0]
        row["randomized_treatment_n"] = row["treatment_n"]
        self.assertEqual(self.evaluate("orchid"), "review")
        row["randomized_control_n"] = None
        self.assertEqual(self.evaluate("orchid"), "unassessed")

    def test_eligibility_uses_question_and_unknown_rules_fail(self):
        self.assertEqual(rules.evaluate("ELIGIBILITY", "hcq-mortality", [], []), "clear")
        with self.assertRaisesRegex(ValueError, "Unknown rule"):
            rules.evaluate("UNSUPPORTED", "hcq-mortality", [], [])
