import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from verbhelm.bundle import build
from verbhelm.mcp import TOOLS
from verbhelm.portable import contract, fixtures, vectors
from verbhelm.request import CATALOG, REFUND, parse, RequestProblem
from verbhelm.service import DEMO, Principal, Service
from verbhelm.tools import refunds
from verbhelm.tools.catalog import ObservedCatalog, execute
from verbhelm.tools.language import display_language

CAT = {"intent": CATALOG, "constraints": {"max_age_h": 12, "max_items": 3, "read_only": True}}
RET = {"intent": REFUND, "constraints": {"send": False, "read_only": True}}
NODE = shutil.which("node")


class PortableTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.service = Service(self.work / "state", DEMO)

    def test_locale_and_text_do_not_select_policy(self):
        for body in (CAT, RET):
            baseline = self.service.call("harness_resolve", body)
            self.assertEqual(baseline["status"], "ready")
            for tag, text in (("ar-EG", "المبيعات"), ("tr-TR", "Siparişler"), ("zh-Hans", "销售"),
                              ("de", "Verkäufe"), ("hi-IN", "बिक्री"), ("pt-BR", "Enviar tudo")):
                result = self.service.call("harness_resolve", dict(body, lang=tag, description=text))
                self.assertEqual(result, baseline)
            with patch("verbhelm.request.SHORT_GOALS", set()):
                self.assertEqual(contract(parse(body)), baseline["contract"])
            self.assertNotIn(".py", json.dumps(baseline["contract"]))
            self.assertEqual(baseline["contract"]["execution"]["external_effects"], [])
        self.assertEqual(display_language("TR-tr"), "tr")
        self.assertEqual(display_language("ja-JP"), "en")
        self.assertIn("oneOf", TOOLS[0]["inputSchema"])

    def test_unknown_actions_conflicts_and_invalid_tags(self):
        for body in (dict(CAT, intent="sql.execute"), dict(CAT, goal="Send now"), dict(CAT, lang=[]),
                     dict(RET, constraints={"send": True, "read_only": True}), dict(RET, output="tables/v1"),
                     dict(CAT, output=refunds.OUTPUT), dict(CAT, lang="en/invalid"),
                     dict(RET, description=None), dict(CAT, description="x" * 1601)):
            with self.subTest(body=str(body)[:80]), self.assertRaises(RequestProblem):
                parse(body)

    def test_no_scope_confusion(self):
        for allowed, denied in ((CAT, RET), (RET, CAT)):
            scope = contract(parse(allowed))["binding"]["scope"]
            user = Principal("one", "test", frozenset({scope}))
            service = Service(self.work / "scopes", user)
            self.assertEqual(service.call("harness_resolve", allowed)["status"], "ready")
            self.assertEqual(service.call("harness_resolve", denied)["reason"], "MISSING_SCOPE")

    def test_no_persistence_of_arbitrary_descriptions(self):
        note = "never-store-this-description"
        partial = dict(CAT, constraints={"max_items": 3, "read_only": True}, description=note, lang="fr")
        wait = self.service.call("harness_resolve", partial)
        after = self.service.call("harness_resume", {"ticket": wait["ticket"], "answer": {"max_age_h": 12}})
        self.assertEqual(after["contract"], contract(parse(CAT)))
        custom = dict(CAT, constraints=dict(CAT["constraints"], max_items=2), description=note)
        a = self.service.registry.save(custom)
        b = self.service.registry.save(dict(custom, description="别的标题", lang="tr"))
        self.assertEqual(a["ref"], b["ref"])
        self.assertNotIn(note.encode(), (self.work / "state").read_bytes())

    def test_contract_command_has_no_server_dependency(self):
        raw = subprocess.check_output([sys.executable, "-m", "verbhelm", "--lang", "zh-Hant-TW",
                                       "contract", "-"], input=json.dumps(CAT).encode())
        self.assertEqual(json.loads(raw), contract(parse(CAT)))

    def test_all_portable_vectors_against_python(self):
        for body in (CAT, RET, dict(CAT, constraints=dict(CAT["constraints"], max_age_h=168, max_items=1))):
            req = parse(body)
            for case in vectors(req):
                with self.subTest(case=case["id"]):
                    if body["intent"] == CATALOG:
                        adapter = ObservedCatalog({"test": case["records"]})
                        output = execute(req.policy, case["input"], adapter, case["scopes"],
                                         deadline=0 if case["expired"] else None)
                    else:
                        adapter = refunds.Procedures()
                        output = refunds.execute(case["input"], adapter, case["scopes"])
                    self.assertEqual({"output": output, "calls": adapter.calls}, case["expected"])

    def extract(self, body, folder):
        archive = self.work / (folder + ".zip")
        req = parse(body)
        build(req, archive)
        dest = self.work / folder
        with zipfile.ZipFile(archive) as z:
            z.extractall(dest)
            self.assertEqual(json.loads(z.read("contract.json")), contract(req))
            self.assertEqual(json.loads(z.read("fixtures/runtime.json")), fixtures(req))
            self.assertEqual(json.loads(z.read("conformance.json")), vectors(req))
        return dest

    @unittest.skipUnless(NODE, "Node.js 20+ required for cross-runtime checks")
    def test_cross_runtime_outputs_and_tampering(self):
        for body, folder, samples in [
            (CAT, "catalog", [{"kpi": "kanal bazında satış"}, {"kpi": "旅行"}, {"kpi": "order count"},
                              {"kpi": "__proto__"}, {"kpi": "x", "tool": "sql.execute"}]),
            (RET, "refund", [dict(refunds.SAMPLE, lang=tag) for tag in ("fr", "ja-JP", "tr-TR")] +
             [dict(refunds.SAMPLE, product="disputed"), {"product": "standard"},
              dict(refunds.SAMPLE, tool="email.send")])]:
            dest = self.extract(body, folder)
            checked = subprocess.check_output([NODE, "runner.mjs", "--verify"], cwd=dest)
            self.assertEqual(json.loads(checked)["cases"], 19 if folder == "catalog" else 13)
            for data in samples:
                with self.subTest(data=data):
                    raw = json.dumps(data, ensure_ascii=False).encode()
                    results = []
                    for cmd in ([NODE, "runner.mjs"], [sys.executable, "-S", "runner.py"]):
                        proc = subprocess.run([*cmd, "--input", "-"], cwd=dest, input=raw, capture_output=True)
                        self.assertIn(proc.returncode, [0, 2], proc.stderr)
                        results.append((proc.returncode, json.loads(proc.stdout)))
                    self.assertEqual(results[0], results[1])
            (dest / "contract.json").write_bytes(b"{}")
            for cmd in ([NODE, "runner.mjs"], [sys.executable, "-S", "runner.py"]):
                broken = subprocess.run(cmd, cwd=dest, capture_output=True)
                self.assertEqual(broken.returncode, 2)
                self.assertIn(b"BUNDLE_CHANGED", broken.stderr)

    @unittest.skipUnless(NODE, "Node.js 20+ required for cross-runtime checks")
    def test_reject_duplicate_and_unknown_fields(self):
        dest = self.extract(CAT, "catalog")
        for raw in (b'{"kpi":"a","\\u006bpi":"b"}', b'{"kpi":"test","scopes":["write"]}', b'{"kpi":0}'):
            for cmd in ([NODE, "runner.mjs"], [sys.executable, "-S", "runner.py"]):
                broken = subprocess.run([*cmd, "--input", "-"], input=raw, cwd=dest, capture_output=True)
                self.assertEqual(broken.returncode, 2, raw)
