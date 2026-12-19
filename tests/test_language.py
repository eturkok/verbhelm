import json
import tempfile
import unittest
from pathlib import Path

from verbhelm.__main__ import demo
from verbhelm.mcp import Session
from verbhelm.service import DEMO, Service
from verbhelm.tools.language import GOAL


class LanguageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "language.sqlite"

    def test_english_default_and_turkish_opt_in(self):
        service = Service(self.db, DEMO)
        body = {"goal": GOAL["en"]}
        message = service.call("harness_resolve", body)
        self.assertIn("How many hours", message["question"])
        tr = service.call("harness_resolve", {**body, "lang": "tr"})
        self.assertIn("Kaç saat", tr["question"])
        self.assertEqual(message["field"], tr["field"])
        self.assertEqual(service.call("harness_resolve", {**body, "lang": "es"})["question"],
                         message["question"])
        self.assertEqual(service.call("harness_resolve", {**body, "lang": "tr-TR"})["question"],
                         tr["question"])
        self.assertEqual(service.call("harness_resolve", {**body, "lang": "en/../../"})["reason"],
                         "INVALID_LANGUAGE_TAG")
        self.assertEqual(service.call("harness_resolve", body), message)

    def test_mcp_discovery(self):
        for lang, prefix in (("en", "Find a"), ("tr", "KPI için")):
            session = Session(Service(self.db, DEMO, lang=lang))
            session.dispatch("initialize", {"protocolVersion": "2025-06-18",
                                             "clientInfo": {}, "capabilities": {}})
            session.handle({"jsonrpc": "2.0", "method": "notifications/initialized"})
            tools = session.dispatch("tools/list", {})["result"]["tools"]
            self.assertTrue(tools[0]["description"].startswith(prefix))
            result = session.dispatch("tools/call", {"name": "harness_resolve",
                                      "arguments": {"goal": GOAL[lang]}})
            question = result["result"]["structuredContent"]["question"]
            self.assertIn("Kaç saat" if lang == "tr" else "How many hours", question)

    def test_fixtures_and_demo_equivalence(self):
        en, tr = demo("en"), demo("tr")
        self.assertEqual(en.pop("kpi"), "sales by channel")
        self.assertEqual(tr.pop("kpi"), "kanal bazında satış")
        self.assertEqual(en, tr)

    def test_example_files(self):
        folder = Path(__file__).resolve().parents[1] / "examples"
        service = Service(self.db, DEMO)
        results = []
        for suffix in (".json", ".tr.json"):
            def read(stem):
                return json.loads((folder / (stem + suffix)).read_text(encoding="utf-8"))

            match = service.call("harness_resolve", read("resolve"))
            job = service.call("harness_run", read("run"))
            self.assertEqual(match["bundle_ref"], job["bundle_ref"])
            results.append((match, job["output"]))
        self.assertEqual(results[0], results[1])
