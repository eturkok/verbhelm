import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from verbhelm.factory import Factory
from verbhelm.intelligence import resolve
from tests.test_factory import example


class Product(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.factory = Factory(self.root)
        self.brief = example()
        self.d = self.brief["design"]

    def call(self, action, **kwargs):
        return self.factory.call("factory_" + action, kwargs)

    def install(self, brief=None):
        plan = self.call("plan", **(brief or self.brief))
        self.assertEqual("planned", plan["status"], plan)
        installed = self.call("install", plan=plan["plan"])
        self.assertEqual(installed["status"], "installed", installed)
        return installed

    def test_unicode_queries_and_cost_aware_ranking(self):
        self.factory.registry = True
        spec = dict(name="orders", arguments=["id"], provider="crm", capability="müşteri",
                    effect="read", reliability=95, cost=1)
        with patch("verbhelm.factory.metadata", return_value=[]) as fetch:
            out = self.call("discover", goal="Müşteri taleplerini incele", search="müşteri talebi",
                            inventory=[dict(spec, name="slow", cost=90), spec])
            urls = [c.args[0] for c in fetch.call_args_list]
            self.assertTrue(any("m%C3%BC%C5%9Fteri%20talebi" in url for url in urls))
            self.assertEqual(out["ranked"][0]["id"], "orders")
            self.assertEqual(self.call("discover", goal="文書", search="資料")["status"], "discovered")

    def test_cross_host_capabilities(self):
        name = "filesystem.read_text_file"
        self.assertEqual(resolve(self.d, [name]), {"read_file": name})
        with self.assertRaisesRegex(ValueError, "AMBIGUOUS"):
            resolve(self.d, [name, "read_text_file"])
        self.d["tools"][0].update(capability="file.read.text", scope="workspace", arguments=["path"])
        spec = dict(name=name, arguments=["path"], scope="workspace", provider="fs", effect="read",
                    capability="file.read.text")
        self.assertEqual(resolve(self.d, [name], [spec])["read_file"], name)
        for bad in [dict(spec, scope="global"), dict(spec, arguments=["url"]), dict(spec, effect="external")]:
            with self.assertRaisesRegex(ValueError, "MISSING_TOOL"):
                resolve(self.d, [name], [bad])

    def test_host_sampling_replans_on_invalid_output(self):
        args = dict(goal=self.d["goal"], available=self.brief["available"])
        self.assertEqual(self.call("create", **args)["status"], "needs_design")
        attempts = iter([{}, self.d])
        self.factory.sample = lambda *_: next(attempts)
        result = self.call("create", **args)
        self.assertEqual(result["proposal"]["attempts"], 2)
        self.assertEqual(self.call("install", plan=result["plan"])["status"], "installed")

    def test_model_response_cannot_override_policy(self):
        bad = copy.deepcopy(self.d)
        bad["memory"]["mode"] = "project"
        with patch("verbhelm.intelligence.configured", return_value=True), \
                patch("verbhelm.intelligence.generate", return_value=(bad, 60)):
            result = self.call("create", goal=self.d["goal"], available=["read_file"])
            self.assertEqual(result["reason"], "MEMORY_CONSENT_REQUIRED")
