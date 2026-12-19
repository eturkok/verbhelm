import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from verbhelm.mcp import Session
from verbhelm.service import DEMO, Service


class TransportTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "test.sqlite"

    def cli(self, *args, stdin="", code=0):
        proc = subprocess.run([sys.executable, "-m", "verbhelm", "--state", str(self.db), *args],
                              input=stdin, text=True, capture_output=True, timeout=15)
        self.assertEqual(proc.returncode, code, proc.stderr)
        return proc.stdout

    def test_cli_denies_and_prompts(self):
        out = self.cli("resolve", "examples/resolve.json", code=2)
        self.assertEqual(json.loads(out)["reason"], "MISSING_SCOPE")
        out = self.cli("--demo", "resolve", "--goal", "", code=2)
        self.assertEqual(json.loads(out)["reason"], "INVALID_GOAL")
        out = self.cli("--demo", "resolve", "--goal", "KPI için kaynaklı tablo öner", code=2)
        self.assertEqual(json.loads(out)["status"], "needs_input")

    def test_replay_across_processes(self):
        job = json.loads(self.cli("--demo", "run", "examples/run.json"))
        out = self.cli("--demo", "status", "-", stdin=json.dumps({"job_id": job["job_id"]}))
        self.assertEqual(json.loads(out), job)

    def test_bad_rpc_does_not_crash_process(self):
        data = 'bad json\n[]\n' + 'a' * 70000 + '\n{"jsonrpc":"2.0","id":1,"method":"ping"}\n'
        out = self.cli("--demo", "mcp", stdin=data)
        lines = [json.loads(line) for line in out.splitlines()]
        self.assertEqual([x["error"]["code"] for x in lines[:-1]], [-32700, -32600, -32700])
        self.assertEqual(lines[-1]["result"], {})

    def test_session_state(self):
        session = Session(Service(self.db, DEMO))

        def send(method, params=None, notify=False):
            request = {"jsonrpc": "2.0", "method": method, "params": params or {}}
            if not notify:
                request["id"] = 1
            return session.handle(request)

        self.assertEqual(send("tools/list")["error"]["code"], -32002)
        send("initialize", {"capabilities": {}, "clientInfo": {"name": "tester", "version": "1"},
                            "protocolVersion": "2025-06-18"})
        self.assertEqual(send("tools/list")["error"]["code"], -32002)
        self.assertIsNone(send("notifications/initialized", notify=True))
        self.assertEqual(len(send("tools/list")["result"]["tools"]), 5)
        self.assertEqual(send("tools/call", {"name": "sql"})["error"]["code"], -32602)
        result = send("tools/call", {"name": "harness_run", "arguments": {"scopes": ["*"]}})
        self.assertTrue(result["result"]["isError"])
        self.assertFalse(self.db.exists())

    def test_real_client_and_cli_match(self):
        proc = subprocess.run([sys.executable, "examples/mcp_client.py", "--state", str(self.db)], capture_output=True,
                              check=True, timeout=15)
        client = json.loads(proc.stdout)
        request = json.loads(self.cli("--demo", "resolve", "examples/resolve.json"))
        self.assertEqual(client["match"], request)
        job = json.loads(self.cli("--demo", "run", "examples/run.json"))
        self.assertEqual(client["job"], job)
        self.assertEqual(client["job"]["observed_calls"], ["catalog.search"])
