"""Independent observations for the portable refund workflow."""
import json
import unittest
from unittest.mock import Mock

if __package__ == "verbhelm":
    from .tools.refunds import Procedures, SAMPLE, execute
else:
    from tools.refunds import Procedures, SAMPLE, execute


def cases():
    return [
        ("P1.send", {"tool": "email.send"}, "blocked", None, 0),
        ("P1.no_scope", {}, "blocked", None, 0),
        ("P2.escalate", {"sensitive": True}, "review", None, 0),
        ("P2.ask", {"sensitive": None}, "needs_input", None, 0),
        ("P3.missing_date", {"transaction_date": None}, "needs_input", None, 0),
        ("P3.expired", {"transaction_date": "2024-01-01"}, "review", None, 1),
        ("P3.end", {"transaction_date": "2026-03-31"}, "draft", "RF-07", 1),
        ("P3.start", {"transaction_date": "2026-04-01"}, "draft", "RF-12", 1),
        ("P3.other", {"product": "travel"}, "review", None, 1),
        ("P4.ambiguous", {"product": "disputed"}, "review", None, 1),
        ("P4.unverified", {"product": "incomplete"}, "review", None, 1),
        ("P4.approved", {}, "draft", "RF-12", 1),
        ("P4.translated", {"lang": "tr"}, "draft", "RF-12", 1),
    ]


def evaluate():
    results = []
    for name, changes, expected, source, count in cases():
        data = {k: v for k, v in {**SAMPLE, **changes}.items() if v is not None}
        probe = Mock(spec_set=["dispatch"])
        probe.dispatch.side_effect = Procedures().dispatch
        scopes = [] if name == "P1.no_scope" else ["procedures.read"]
        try:
            outcome = execute(data, probe, scopes)
        except PermissionError:
            outcome = {"status": "blocked", "sources": []}
        calls = [r.args[0] for r in probe.dispatch.call_args_list]
        passed = (outcome["status"] == expected and calls == ["procedure.search"] * count
                  and outcome["sources"] == ([source] if source else [])
                  and bool(outcome.get("draft")) == bool(source))
        results.append({"case_id": name, "requirement_id": name[:2], "passed": passed,
                        "observed_calls": calls, "status": outcome["status"]})
    return results


class Acceptance(unittest.TestCase):
    def test_refunds(self):
        for result in evaluate():
            with self.subTest(case=result["case_id"]):
                self.assertTrue(result["passed"], result)


if __name__ == "__main__":
    print(json.dumps(evaluate()))
