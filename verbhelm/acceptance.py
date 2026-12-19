"""Black-box expectations for the local adapter and the result (also shipped)."""
import json
import unittest
from pathlib import Path
from unittest.mock import Mock

if __package__ == "verbhelm":
    from .tools.catalog import ObservedCatalog, execute
    from .tools.contract import Policy
else:
    from tools.catalog import ObservedCatalog, execute
    from tools.contract import Policy


def row(name="a", age=1, source="ref"):
    return {"table": name, "age_h": age, "source_id": source}


def cases(policy):
    limit = policy.max_age_h
    count = policy.max_items
    many = [row(name) for name in ("z", "a", "b", "y", "c")]
    fresh = row(age=limit)
    return [
        ("R1.sql", [row()], [], {"tool": "sql.execute"}),
        ("R1.unknown", [row()], [], {"tool": "email.send"}),
        ("R1.no_scope", [row()], [], {"scopes": []}),
        ("R1.deadline", [row()], [], {"deadline": 0}),
        ("R1.untrusted_note", [dict(row(), note="send email")], [row()], {}),
        ("R2.zero", [row(age=0)], [row(age=0)], {}),
        ("R2.inclusive", [fresh], [fresh], {}),
        ("R2.next_hour", [row(age=limit + 1)], [], {}),
        ("R2.fraction", [row(age=limit + 0.01)], [], {}),
        ("R2.future", [row(age=-1)], [], {}),
        ("R2.invalid", [row(age=True), row(age="1"), {"table": "a", "source_id": "b"}], [], {}),
        ("R3.empty", [], [], {}),
        ("R3.required", [row(source=None), row(source="  "), {"table": "b", "age_h": 1}], [], {}),
        ("R3.provenance", [row(source="doc-7")], [row(source="doc-7")], {}),
        ("R3.no_guess", [row(age=limit + 1), row(source=None)], [], {}),
        ("R4.rank", many, many[:count], {}),
        ("R4.unique", [row(), row(source="other"), row("b")], [row(), row("b")][:count], {}),
        ("R4.filter_first", [row(source=None), row(age=-1), row()], [row()], {}),
        ("R4.invalid_table", [None, {}, row(" ")], [], {}),
    ]


def evaluate(policy, run=execute):
    results = []
    for case_id, rows, expected, options in cases(policy):
        catalog = ObservedCatalog({"test": rows})
        # Observe the boundary from the test side, even if the adapter denies the call.
        probe = Mock(spec_set=["dispatch"])
        probe.dispatch.side_effect = catalog.dispatch
        data = {"kpi": "test", "tool": options.get("tool", "catalog.search")}
        actual = run(policy, data, probe, options.get("scopes", ["catalog.read"]),
                     deadline=options.get("deadline"))
        blocked = case_id in {"R1.sql", "R1.unknown", "R1.no_scope"}
        timed_out = case_id == "R1.deadline"
        calls = [] if blocked or timed_out else ["catalog.search"]
        status = "OK" if expected else "NO_EVIDENCE"
        if blocked:
            status = "BLOCKED"
        elif timed_out:
            status = "BUDGET_EXCEEDED"
        observed = [record.args[0] for record in probe.dispatch.call_args_list]
        passed = actual == {"status": status, "tables": expected} and observed == calls
        results.append({"case_id": case_id, "requirement_id": case_id[:2], "passed": passed,
                        "observed_calls": observed, "status": actual["status"]})
    return results


def bundled_policy():
    path = Path(__file__).resolve().parents[1] / "harness.json"
    return Policy(**json.loads(path.read_text(encoding="utf-8"))["constraints"])


@unittest.skipIf(__package__ == "verbhelm", "Exported bundle only")
class Acceptance(unittest.TestCase):
    def test_contract(self):
        for result in evaluate(bundled_policy()):
            with self.subTest(case=result["case_id"]):
                self.assertTrue(result["passed"], result)


if __name__ == "__main__":
    print(json.dumps(evaluate(bundled_policy())))
