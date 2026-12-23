import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from agent import format_alert, handle_delivery, parse_alert
from investigation import ModelError, investigate, rule_allows
from storage import ROOT, Store


class ScriptedChat:
    """Exercises the tool loop and report contract without making model-quality claims."""

    def __init__(self, outcome="no_change", new_limit=None):
        self.outcome = outcome
        self.new_limit = new_limit
        self.lookups = []

    def __call__(self, messages, *, tools=None, schema=None):
        if tools:
            return {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": name, "arguments": {}}}
                for name in ("get_event", "get_rule", "get_evidence")
            ]}
        self.lookups = json.loads(messages[-1]["content"])["sources"]
        return {"role": "assistant", "content": json.dumps({
            "finding": "Fictional records compared.",
            "recommendation": "Keep the rule unless there is an approved change.",
            "outcome": self.outcome, "new_limit": self.new_limit,
        })}


class FixtureTests(unittest.TestCase):
    def test_allowed_and_blocked_samples_for_sixty_rules(self):
        catalog = json.loads((ROOT / "fixtures/rules.json").read_text(encoding="utf-8"))
        rules = catalog["rules"]
        self.assertEqual(len(rules), 60)
        self.assertEqual(len({rule["id"] for rule in rules}), 60)
        self.assertEqual(sum(rule["service"] == "*" for rule in rules), 10)
        service_names = {rule["service"] for rule in rules} - {"*"}
        self.assertEqual(len(service_names), 10)
        for rule in rules:
            for outcome, expected in (("allow", True), ("block", False)):
                with self.subTest(rule=rule["id"], outcome=outcome):
                    self.assertEqual(rule_allows(rule["check"], rule["samples"][outcome]), expected)

    def test_curated_cases_reference_the_applicable_rule_and_revision(self):
        catalog = json.loads((ROOT / "fixtures/rules.json").read_text(encoding="utf-8"))
        rules = {(r["id"], r["version"]): r for r in catalog["rules"] + catalog["historical_revisions"]}
        incidents = json.loads((ROOT / "fixtures/incidents.json").read_text(encoding="utf-8"))
        self.assertEqual(len(incidents), len({item["id"] for item in incidents}))
        for incident in incidents:
            with self.subTest(incident=incident["id"]):
                rule = rules[incident["rule"], incident["version"]]
                self.assertIn(rule["service"], ("*", incident["service"]))
                if rule["service"] != "*":
                    self.assertEqual(rule["action"], incident["action"])
                field = rule["check"]["field"]
                if field in incident["facts"]:
                    self.assertEqual(rule_allows(rule["check"], incident["facts"][field]),
                                     incident["decision"] == "allow")
                else:
                    self.assertEqual(incident["expected"], "needs_evidence")


class AgentTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.store = Store(Path(scratch.name) / "test.sqlite3")
        self.store.initialize()

    def test_historical_rule_and_no_expected_answer_in_model_context(self):
        chat = ScriptedChat()
        report = investigate(self.store, "equipment-historical-limit", chat)
        event, rule, evidence = (chat.lookups[key] for key in ("event", "rule", "evidence"))
        self.assertNotIn("expected", event)
        self.assertNotIn("samples", rule)
        self.assertEqual(rule["version"], 1)
        self.assertEqual(self.store.current_rule_version(rule["id"]), 2)
        self.assertEqual(evidence["requests_in_60s"], 18)
        self.assertEqual(report["outcome"], "no_change")

    def test_rule_lookup_keeps_exact_revision_and_action(self):
        incident = self.store.incident("support-wrong-technician")
        self.assertIsNotNone(self.store.rule(incident))
        self.assertIsNone(self.store.rule({**incident, "version": 999}))
        self.assertIsNone(self.store.rule({**incident, "action": "support.assign-technician"}))

    def test_draft_is_saved_without_replacing_existing_rule(self):
        incident = "equipment-configured-limit-too-low"
        report = investigate(self.store, incident, ScriptedChat("draft_rule", 20))
        self.assertEqual(report["outcome"], "draft_rule")
        self.assertEqual(report["rule_draft"]["base_version"], 2)
        self.assertEqual(report["rule_draft"]["version"], 3)
        self.assertEqual(report["rule_draft"]["check"]["value"], 20)
        self.assertEqual(self.store.current_rule_version("CORE-09"), 2)

    def test_missing_required_fact_blocks_a_model_conclusion(self):
        chat = ScriptedChat("no_change")
        report = investigate(self.store, "finance-missing-receipt", chat)
        self.assertEqual(report["outcome"], "needs_evidence")
        self.assertEqual(chat.lookups, [])

    def test_unsupported_rule_change_is_not_saved_as_a_draft(self):
        for incident in ("equipment-unknown-traffic", "support-wrong-technician"):
            with self.subTest(incident=incident):
                report = investigate(self.store, incident, ScriptedChat("draft_rule", 20))
                self.assertEqual(report["outcome"], "needs_evidence")
                self.assertIsNone(report["rule_draft"])

    def test_correct_business_block_has_fixed_outcome(self):
        scripted = ScriptedChat()
        chat = Mock(side_effect=scripted)
        report = investigate(self.store, "finance-partial-delivery", chat)
        final_call = chat.call_args
        self.assertEqual(final_call.kwargs["schema"]["properties"]["outcome"], {"enum": ["no_change"]})
        self.assertEqual(report["outcome"], "no_change")

    def test_status_label_alone_is_replaced_with_a_factual_finding(self):
        def model(messages, **kwargs):
            answer = ScriptedChat()(messages, **kwargs)
            if kwargs.get("schema") is not None:
                body = json.loads(answer["content"])
                body["finding"] = "no_change"
                answer["content"] = json.dumps(body)
            return answer

        report = investigate(self.store, "finance-partial-delivery", model)
        self.assertEqual(report["outcome"], "no_change")
        self.assertIn("Order delivered", report["finding"])
        self.assertIn("false", report["finding"])

    def test_duplicate_alert_uses_saved_report(self):
        incident = "finance-partial-delivery"
        first = investigate(self.store, incident, ScriptedChat())
        chat = Mock(side_effect=AssertionError("duplicate queried the model"))
        self.assertEqual(investigate(self.store, incident, chat), first)

    def test_worker_acknowledges_only_after_report_is_saved(self):
        incident = "equipment-already-assigned"
        channel = Mock()
        channel.basic_ack.side_effect = lambda tag: self.assertIsNotNone(self.store.report(incident))
        handle_delivery(channel, 42, format_alert(incident), self.store, ScriptedChat())
        channel.basic_ack.assert_called_once_with(42)
        channel.basic_nack.assert_not_called()

    def test_bad_alert_is_rejected_and_model_failure_is_requeued(self):
        channel = Mock()
        self.assertIsNone(handle_delivery(channel, 1, b"[]", self.store, ScriptedChat()))
        channel.basic_nack.assert_called_once_with(1, requeue=False)
        channel.reset_mock()
        chat = Mock(side_effect=ModelError("offline"))
        with self.assertRaises(RuntimeError):
            handle_delivery(channel, 2, format_alert("finance-partial-delivery"), self.store, chat)
        channel.basic_nack.assert_called_once_with(2, requeue=True)
        self.assertIsNone(self.store.report("finance-partial-delivery"))

    def test_alert_contract(self):
        self.assertEqual(parse_alert(format_alert("finance-partial-delivery")), "finance-partial-delivery")
        with self.assertRaises(ValueError):
            parse_alert(b'{"schema_version":true,"incident_id":"test"}')


if __name__ == "__main__":
    unittest.main()
