import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from verbhelm.factory import Factory
from verbhelm.mcp import MODERN, PREFIX, Session
from verbhelm.workspace import HOSTS, Workspace, config


def example():
    return json.loads(Path("examples/factory.json").read_text(encoding="utf-8"))


class FactoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.factory = Factory(self.root)
        self.agent = "release-brief"
        self.brief = example()
        self.design = self.brief["design"]

    def call(self, action, **args):
        return self.factory.call("factory_" + action, args)

    def install(self):
        plan = self.call("plan", **self.brief)
        self.assertEqual(plan["status"], "planned", plan)
        out = self.call("install", plan=plan["plan"])
        self.assertEqual(out["status"], "installed", out)
        return out

    def start(self):
        state = self.call("start", agent=self.agent, available=["read_file"])
        if state["status"] == "ready":
            (self.root / "CHANGELOG.md").write_text("# 2.1")
            self.observed = self.call("invoke", run=state["run"], step="select")["sha256"]
        return state

    def advance(self, run, step="select", **changes):
        body = {"step": step, "run": run, "used": ["read_file"] if step == "select" else [],
                "evidence": '{"source":"release notes"}', "passed": True}
        body.update(changes)
        if step == "select" and hasattr(self, "observed"):
            value = json.loads(body["evidence"])
            if isinstance(value, dict):
                body["evidence"] = json.dumps(dict(value, sha256=self.observed))
        return self.call("advance", **body)

    def test_stdio_end_to_end(self):
        result = subprocess.check_output([sys.executable, "examples/factory_client.py"], timeout=20)
        report = json.loads(result)
        self.assertEqual(report["status"], "completed")
        self.assertIn("CHANGELOG.md:2", report["output"])

    def test_hosts_preview_idempotency_and_schemas(self):
        for host, (folder, settings) in HOSTS.items():
            if host == "codex" and sys.version_info < (3, 11):
                continue
            with self.subTest(host=host):
                root = self.root / (host + " sample")
                root.mkdir()
                ws = Workspace(root, host)
                preview = ws.connect("en", preview=True)
                self.assertEqual(list(root.iterdir()), [])
                self.assertEqual(preview["changed"], ws.connect("en")["changed"])
                self.assertEqual(ws.connect("en")["changed"], [])
                self.assertTrue((root / folder / "verbhelm/SKILL.md").is_file())
                cfg = config((root / settings).read_bytes(), host == "codex")
                entry = cfg["mcp_servers" if host == "codex" else "mcpServers"]["verbhelm"]
                self.assertEqual(entry["command"], "verbhelm")
                self.assertEqual(entry["args"], ["factory", "serve", "--host", host, "--workspace", str(root)])
                if host == "vscode":
                    self.assertEqual(entry["type"], "stdio")
                if host == "copilot":
                    self.assertEqual(entry["type"], "local")
                self.assertEqual(preview["manual_mcp_import"], host in ("antigravity", "generic"))
                factory = Factory(root, host)
                plan = factory.call("factory_plan", self.brief)
                result = factory.call("factory_install", {"plan": plan["plan"]})
                self.assertTrue((root / folder / self.agent / "SKILL.md").exists())
                self.assertTrue(result["skill"].startswith(folder))

    def test_merge_preserves_other_servers_without_disclosing_secrets(self):
        settings = self.root / ".mcp.json"
        existing = {"private": {"command": "never-run-this", "env": {"KEY": "do-not-print"}}}
        settings.write_text(json.dumps({"mcpServers": existing}))
        ws = Workspace(self.root, "claude")
        result = ws.connect("en")
        inventory = ws.inventory()
        self.assertNotIn("do-not-print", str([result, inventory]))
        self.assertEqual(json.loads(settings.read_text())["mcpServers"]["private"], existing["private"])
        self.assertIn("private", {s["name"] for s in inventory["servers"]})
        ws.connect("en", server="approved", url="https://example.org/mcp")
        with self.assertRaisesRegex(ValueError, "CONFLICT"):
            ws.connect("en", server="approved", url="https://other.example.org/mcp")
        for bad in ("http://example.org", "https://me:x@example.org", "https://example.org?key=x"):
            with self.assertRaises(ValueError):
                ws.connect("en", server="unsafe", url=bad)

    def test_no_silent_config_replacement(self):
        ws = Workspace(self.root, "claude")
        path = self.root / ".mcp.json"
        for raw in ('{"mcpServers":{"verbhelm":{}}}', '{"a":1,"a":2}', '/* comment */{}', '[]'):
            path.write_text(raw)
            with self.assertRaises(ValueError):
                ws.connect("en")
            self.assertEqual(path.read_text(), raw)
            self.assertFalse((self.root / ws.skills).exists())

    def test_discovery_no_network_by_default_and_registry_opt_in(self):
        with patch("verbhelm.factory.urllib.request.build_opener") as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = b'{"servers":[{"server":{"name":"abc","args":["never"]}}]}'
            result = self.call("discover", goal="要約", search="github")
            self.assertEqual(result["registry"]["status"], "disabled")
            opener.assert_not_called()
            self.factory.registry = True
            reg = self.call("discover", goal="private request", search="github")["registry"]
            self.assertEqual(reg["candidates"], [{"name": "abc"}])
            urls = [c.args[0].full_url for c in opener.return_value.open.call_args_list]
            self.assertEqual(len(urls), 3)
            url = next(u for u in urls if "registry.modelcontextprotocol.io" in u)
            self.assertTrue(url.startswith("https://registry.modelcontextprotocol.io/"))
            self.assertNotIn("private", url)
            self.assertEqual(self.call("discover", goal="test", search="../x")["status"], "blocked")
            response.read.return_value = b" " * 524289
            self.assertEqual(self.call("discover", goal="x", search="git")["registry"]["status"], "unavailable")

    def test_catalog_candidates_never_supply_a_download_or_executable(self):
        self.factory.registry = True
        with patch("verbhelm.factory.metadata") as fetch:
            fetch.return_value = [{"type": "dir", "name": "pdf", "sha": "a"*40, "url": "file:///tmp"},
                                  {"type": "dir", "name": "../pdf", "sha": "b"*40}]
            result = self.call("discover", goal="Summarize", search="pdf")
            self.assertEqual(len(result["skill_catalogs"]), 2)
            for catalog in result["skill_catalogs"]:
                self.assertEqual(len(catalog["candidates"]), 1)
                self.assertTrue(catalog["candidates"][0]["source"].startswith("https://github.com/"))
            self.assertEqual(list(self.root.iterdir()), [])

    def test_no_catalog_or_language_dependency_and_safe_diagram(self):
        self.design.update(agent="meteorology", goal="気象データを集計する", trigger="Hava tahminini incele")
        self.design["steps"][0]["title"] = 'مرحبا 東京"] --> X["sneaky'
        built = self.install()
        self.assertIn("東京", built["flow"])
        self.assertNotIn('X["', built["flow"])
        self.assertIn("気象", (self.root / built["skill"]).read_text(encoding="utf-8"))
        self.assertEqual(self.install(), built)
        with zipfile.ZipFile(self.root / built["package"]) as z:
            self.assertIsNone(z.testzip())
            self.assertIn("meteorology/FLOW.md", z.namelist())
            self.assertTrue(all(p.startswith("meteorology/") for p in z.namelist()))
            self.assertNotIn(str(self.root).encode(), z.read("meteorology/plan.json"))

    def test_unknown_secret_missing_unused_cyclic_and_disconnected_designs(self):
        for modify in (
            lambda d: d.update(agent="../escape"),
            lambda d: d.update(extra="unexpected"),
            lambda d: d.update(goal="password=abcdefgh"),
            lambda d: d["steps"][0].update(after=["compose"]),
            lambda d: d["steps"][0].update(after=["zzz"]),
            lambda d: d["steps"][1].update(skill="unknown"),
            lambda d: d["steps"][1].update(id="select"),
            lambda d: d["steps"][-1].update(after=["risks"]),
            lambda d: d["steps"][0].update(tools=[]),
            lambda d: d["research"][1].update(area="skills"),
            lambda d: d["research"][0].update(source="https://example.org?key=private"),
            lambda d: d["tools"][0].update(effect="arbitrary"),
        ):
            args = example()
            modify(args["design"])
            self.assertEqual(self.call("plan", **args)["status"], "blocked")
        self.assertEqual(self.call("plan", design=self.design, available=[])["reason"], "MISSING_TOOL:read_file")
        self.assertEqual(self.call("install", plan="0"*64, workspace="/")["status"], "blocked")

    def test_plan_edit_and_skill_drift(self):
        token = self.call("plan", **self.brief)["plan"]
        path = self.root / f".verbhelm/plans/{token}.json"
        original = path.read_bytes()
        path.write_bytes(original.replace(b"release-brief", b"wrong"))
        self.assertEqual(self.call("install", plan=token)["status"], "blocked")
        path.write_bytes(original)
        out = self.install()
        (self.root / out["skill"]).write_text("user-edited")
        self.assertEqual(self.call("verify", agent=self.agent)["status"], "blocked")
        self.assertEqual(self.call("install", plan=token)["status"], "blocked")
        self.assertEqual((self.root / out["skill"]).read_text(), "user-edited")

    def test_pin_and_package_drift(self):
        ref = ".agents/skills/another/SKILL.md"
        path = self.root / ref
        path.parent.mkdir(parents=True)
        path.write_text("approved")
        self.design["skills"][0]["reuse"] = ref
        out = self.install()
        path.write_text("modified")
        self.assertEqual(self.start()["status"], "blocked")
        path.write_text("approved")
        (self.root / out["package"]).write_bytes(b"changed")
        self.assertEqual(self.start()["reason"], "PACKAGE_DRIFT")

    @unittest.skipIf(os.name == "nt", "requires symlinks")
    def test_symlink_escape(self):
        (self.root / ".agents").symlink_to(self.root.parent, target_is_directory=True)
        plan = self.call("plan", **self.brief)
        self.assertEqual(self.call("install", plan=plan["plan"])["reason"], "UNSAFE_PATH")

    def test_concurrent_dag_restart_receipts_and_memory(self):
        self.design["memory"]["mode"] = "project"
        self.install()
        self.assertEqual(self.call("start", agent=self.agent, available=[])["status"], "blocked")
        run = self.start()["run"]
        self.assertEqual(self.advance(run, "risks")["reason"], "DEPENDENCY_PENDING")
        self.assertEqual(self.advance(run, passed=False)["reason"], "CHECK_FAILED")
        self.assertEqual(self.advance(run, used=["other"])["reason"], "TOOL_SET_MISMATCH")
        self.assertEqual(self.advance(run, evidence="[]")["reason"], "OBJECT_EVIDENCE_REQUIRED")
        self.assertEqual(self.advance(run, note="release 2.1")["memory"], ["release 2.1"])
        self.factory = Factory(self.root)
        self.assertEqual(len(self.call("status", run=run)["ready"]), 2)
        self.assertEqual(self.advance(run, note="release 2.1")["status"], "ready")
        self.assertEqual(self.advance(run, note="conflict")["reason"], "REPLAY_CONFLICT")
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            replies = list(pool.map(lambda k: self.advance(run, k), ["risks", "changes"]))
        self.assertEqual([r["status"] for r in replies], ["ready"] * 2)
        result = self.advance(run, "compose", evidence="the user-visible draft")
        self.assertEqual(result["status"], "completed")
        self.assertEqual(len(result["proof"]), 4)
        self.assertNotIn("user-visible", (self.root / f".verbhelm/runs/{run}.json").read_text())
        self.assertEqual(self.start()["memory"], ["release 2.1"])
        self.factory.forget(self.agent)
        self.assertEqual(self.start()["memory"], [])

    def test_no_memory_approval_file_and_https(self):
        self.design["memory"]["mode"] = "none"
        self.design["tools"][0].update(effect="external", provider="remote")
        for key in ("source", "operation"):
            del self.design["steps"][0][key]
        self.design["steps"][0]["evidence"] = "file"
        self.design["steps"][1]["evidence"] = "https"
        self.install()
        result = self.start()
        run = result["run"]
        self.assertEqual(result["status"], "awaiting_approval")
        self.assertEqual(self.advance(run)["reason"], "APPROVAL_REQUIRED")
        self.assertEqual(self.call("approve", run=run, step="select")["status"], "blocked")
        self.factory.approve(run, "select")
        self.assertEqual(self.advance(run, note="no")["reason"], "MEMORY_DISABLED")
        self.assertEqual(self.advance(run, evidence="../outside")["reason"], "UNSAFE_PATH")
        (self.root / "test.md").write_text("verified")
        self.assertEqual(self.advance(run, evidence="test.md")["status"], "ready")
        self.assertEqual(self.advance(run, "changes", evidence="http://example.org")["status"], "blocked")
        self.assertEqual(self.advance(run, "changes", evidence="https://example.org")["status"], "ready")

    def test_import_across_hosts_and_reject_bad_digest(self):
        result = self.install()
        archive = self.root / result["package"]
        new = self.root / "new"
        new.mkdir()
        factory = Factory(new, "claude")
        with self.assertRaisesRegex(ValueError, "DIGEST"):
            factory.import_skill(archive, "0" * 64)
        installed = factory.import_skill(archive, result["sha256"])
        self.assertTrue(installed["skill"].startswith(".claude/skills/"))
        self.assertEqual(installed["sha256"], result["sha256"])
        import hashlib
        with zipfile.ZipFile(archive, "a") as z:
            z.writestr("../junk", b"junk")
        with self.assertRaisesRegex(ValueError, "NON_CANONICAL_PACKAGE"):
            factory.import_skill(archive, hashlib.sha256(archive.read_bytes()).hexdigest())
        self.assertFalse((new / "junk").exists())

    def test_executable_evidence_rules(self):
        self.design["steps"][0]["fields"] = ["source", "version"]
        self.design["steps"][3]["contains"] = ["Migration"]
        self.install()
        run = self.start()["run"]
        self.assertEqual(self.advance(run)["reason"], "MISSING_EVIDENCE_FIELD")
        self.advance(run, evidence='{"source":"notes","version":"2.1"}')
        self.advance(run, "risks")
        self.advance(run, "changes")
        self.assertEqual(self.advance(run, "compose")["reason"], "MISSING_REQUIRED_TEXT")
        self.assertEqual(self.advance(run, "compose", evidence="Migration unknown")["status"], "completed")

    def test_stateless_and_legacy_mcp(self):
        session = Session(self.factory)
        meta = {PREFIX + "protocolVersion": MODERN, PREFIX + "clientInfo": {"name": "test", "version": "1"},
                PREFIX + "clientCapabilities": {}}
        for method in ("server/discover", "tools/list"):
            result = session.dispatch(method, {"_meta": meta})["result"]
            self.assertEqual(result["resultType"], "complete")
        self.assertIn("factory_plan", {t["name"] for t in result["tools"]})
        self.assertEqual(session.dispatch("tools/list", {})["error"]["code"], -32002)
        meta[PREFIX + "protocolVersion"] = "2099-01-01"
        self.assertEqual(session.dispatch("tools/list", {"_meta": meta})["error"]["code"], -32022)
        self.assertEqual(session.dispatch("initialize", {"capabilities": {}, "clientInfo": {},
                         "protocolVersion": "2025-11-25"})["result"]["protocolVersion"], "2025-11-25")
