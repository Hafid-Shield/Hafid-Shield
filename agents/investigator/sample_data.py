"""Adapt the original test data to the same contract used by Shield."""
import json

from contract import VERSION
from storage import ROOT


def fixture_messages():
    scope = {"application": "enterprise-it", "company": "novalume"}
    source = json.loads((ROOT / "fixtures/rules.json").read_text(encoding="utf-8"))
    for rule in source["rules"] + source["historical_revisions"]:
        definition = {key: value for key, value in rule.items()
                      if key not in ("id", "version", "label", "samples", "adjustable")}
        parameters = {"limit": rule["check"]["value"]} if rule.get("adjustable") else {}
        if parameters:
            definition["check"] = {key: value for key, value in rule["check"].items() if key != "value"}
            definition["check"]["parameter"] = "limit"
        yield {"schema_version": VERSION, "type": "rule", "scope": scope, "rule": {
            "id": rule["id"], "version": rule["version"], "title": rule["label"],
            "definition": definition, "parameters": parameters, "editable": list(parameters),
        }}
    fixtures = json.loads((ROOT / "fixtures/incidents.json").read_text(encoding="utf-8"))
    for case in fixtures:
        yield {"schema_version": VERSION, "type": "case", "scope": scope, "case": {
            "id": case["id"], "revision": 1, "service": case["service"], "action": case["action"],
            "decision": case["decision"], "summary": case["summary"],
            "evaluations": [{"rule_id": case["rule"], "version": case["version"],
                             "result": case["decision"], "decisive": case["decision"] == "block"}],
            "evidence": [{"id": "observed-facts", "data": case["facts"]}],
        }}
