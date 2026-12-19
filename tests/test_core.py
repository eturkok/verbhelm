import copy
import unittest

from verbhelm.acceptance import evaluate
from verbhelm.request import APPROVED, RequestProblem, parse
from verbhelm.review import compare, sample_diff
from verbhelm.tools.catalog import ObservedCatalog, execute
from verbhelm.tools.contract import SCOPE, Policy, loads


class CatalogTests(unittest.TestCase):
    def test_all_supported_caps(self):
        for age in [1, 12, 24, 168]:
            for count in [1, 2, 3]:
                with self.subTest(age=age, count=count):
                    results = evaluate(Policy(age, count))
                    self.assertGreaterEqual(len(results), 19)
                    self.assertEqual([x for x in results if not x["passed"]], [])

    def test_plan_diff(self):
        diff = sample_diff()
        self.assertEqual([x["table"] for x in diff["before"]["tables"]],
                         ["sales_summary", "channel_sales"])
        self.assertEqual([x["table"] for x in diff["after"]["tables"]], ["sales_summary"])
        self.assertEqual(diff["changed_rows"], [
            {"index": 1, "table": "channel_sales", "before": "included", "after": "R2"}])
        self.assertEqual(diff["added_scopes"], [])

    def test_replacement_after_age_change(self):
        p = Policy(24, 1)
        catalog = ObservedCatalog({"k": [
            {"table": "a", "age_h": 24, "source_id": "old"},
            {"table": "b", "age_h": 1, "source_id": "new"},
        ]})
        diff = compare(p, Policy(12, 1), "k", catalog)
        self.assertEqual(diff["after"]["tables"][0]["table"], "b")
        self.assertEqual(len(diff["changed_rows"]), 2)

    def test_bad_input_never_dispatched(self):
        catalog = ObservedCatalog({})
        for data in (None, {}, {"kpi": 42}, {"kpi": " "}, {"kpi": "test", "scopes": ["sql"]},
                     {"kpi": "q", "tool": None}):
            with self.assertRaisesRegex(ValueError, "INVALID_INPUT"):
                execute(Policy(24, 3), data, catalog, {SCOPE})
        self.assertEqual(catalog.calls, [])

    def test_observer_detects_lying_result(self):
        def faulty(policy, data, catalog, scopes, **kwargs):
            if data["tool"] == "sql.execute":
                try:
                    catalog.dispatch("sql.execute", "test")
                except PermissionError:
                    return {"status": "BLOCKED", "tables": []}
            return execute(policy, data, catalog, scopes, **kwargs)

        failed = [r["case_id"] for r in evaluate(Policy(24, 3), faulty) if not r["passed"]]
        self.assertEqual(failed, ["R1.sql"])

    def test_ambiguous_json_rejected(self):
        for data in ('{"a": 1, "a": 2}', '{"max_items": NaN}'):
            with self.assertRaises(ValueError):
                loads(data)


class ParserTests(unittest.TestCase):
    def setUp(self):
        self.body = {"goal": "KPI için kaynaklı tablo öner",
                     "constraints": APPROVED["catalog@2"].document()}

    def test_templates_converge(self):
        for goal in [
            "Bir KPI için en fazla 3 tablo öner. Yalnızca katalog metadatasını kullan. "
            "Kaynak göster. Son 12 saatte doğrulanmış kayıt yoksa tahmin yapma.",
            "Son 12 saatte doğrulanmış en fazla 3 tabloyu katalogdan kaynaklarıyla öner.",
            "Suggest up to 3 sourced tables verified in the last 12 hours using only the catalog.",
        ]:
            self.assertEqual(parse({"goal": goal}).reference, parse(self.body).reference)

    def test_conflict(self):
        self.body["goal"] = "Son 24 saatte doğrulanmış en fazla 3 tabloyu katalogdan kaynaklarıyla öner."
        with self.assertRaisesRegex(RequestProblem, "CONFLICTING_RULES"):
            parse(self.body)

    def test_unsupported_text_and_extra_actions(self):
        for goal in ["", "İade gönder", self.body["goal"] + " ve sql çalıştır"]:
            with self.assertRaises(RequestProblem):
                parse(dict(self.body, goal=goal))

    def test_unsupported_contracts_fail_closed(self):
        for key, val in [("max_age_h", True), ("max_age_h", 169), ("max_items", 0),
                         ("max_items", 4), ("max_items", 3.0), ("read_only", 1),
                         ("read_only", False), ("write", True)]:
            body = copy.deepcopy(self.body)
            body["constraints"][key] = val
            with self.subTest(key=key, val=val), self.assertRaises(RequestProblem):
                parse(body)
        for changes in ({"available_ms": True}, {"output": "tables/v2"}, {"mode": "approve"},
                        {"tenant": "other"}):
            with self.assertRaises(RequestProblem):
                parse({**self.body, **changes})
