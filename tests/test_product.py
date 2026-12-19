import base64
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from verbhelm.application import Application
from verbhelm.bootstrap import provision
from verbhelm.gateway import authenticate, identities, proposal, snapshot
from verbhelm.service import DEMO, Service
from verbhelm.studio import catalog_body, render
from verbhelm.tools import refunds

REFUND = {"goal": refunds.GOALS["en"], "constraints": refunds.POLICY}
RUN = {"bundle_ref": "catalog@2", "input": {"kpi": "sales by channel"}, "request_key": "try-1"}
TICKET = {"bundle_ref": "refund@1", "input": refunds.SAMPLE}


class Fixture(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.keys = self.root / "access" / "keys.json"
        self.tokens = provision(self.keys.parent)
        self.engine = Application(self.root / "db.sqlite", self.keys)

    def change(self, index=0, **fields):
        rows = json.loads(self.keys.read_text())
        rows[index].update(fields)
        self.keys.write_text(json.dumps(rows))

    def send(self, action, body=None, actor="author", expect=200):
        status, data = self.engine.handle(action, {} if body is None else body, "Bearer " + self.tokens[actor])
        self.assertEqual(status, expect, str(data)[:160])
        return data


class AccessTests(Fixture):
    def test_keys_rotate_expire_and_are_never_persisted_as_plaintext(self):
        self.assertNotIn(self.tokens["author"], self.keys.read_text())
        self.assertEqual(self.send("session")["tenant"], "pilot")
        self.assertIsNone(authenticate(self.keys, "Bearer short"))
        self.change(expires_at=int(time.time()) - 1)
        self.send("session", expect=401)
        with self.assertRaises(FileExistsError):
            provision(self.keys.parent)
        self.change(scopes=["root"])
        with self.assertRaises(ValueError):
            identities(self.keys)

    def test_cross_subject_and_scope_revocation(self):
        result = self.send("run", TICKET)
        status = {"job_id": result["job_id"]}
        self.assertEqual(self.send("status", status), result)
        self.send("status", status, "reviewer", 404)
        self.change(scopes=["catalog.read"])
        self.send("status", status, expect=403)
        self.send("run", TICKET, expect=403)
        self.send("preview", {"request": REFUND, "input": refunds.SAMPLE}, expect=403)
        self.send("audit", expect=403)
        self.send("propose", {"prompt": "example"}, expect=403)

    def test_ticket_is_private_single_use_and_retryable_after_cancel(self):
        body = catalog_body(12, 3)
        del body["constraints"]["max_age_h"]
        prompt = self.send("resolve", body)
        self.assertEqual(prompt["field"], "max_age_h")
        ticket = {"ticket": prompt["ticket"]}
        self.send("cancel", ticket, "reviewer", 404)
        self.send("resume", dict(ticket, answer={"read_only": True}), expect=422)
        self.send("resume", dict(ticket, answer={"max_age_h": -1}), expect=422)
        self.assertEqual(self.send("resume", dict(ticket, answer={"max_age_h": 12}))["bundle_ref"], "catalog@2")
        self.send("cancel", ticket, expect=409)
        second = self.send("resolve", body)
        self.assertNotEqual(second["ticket"], ticket["ticket"])
        self.assertEqual(self.send("cancel", {"ticket": second["ticket"]})["status"], "cancelled")
        third = self.send("resolve", body)
        with patch("time.time", return_value=third["expires_at"] + 1):
            self.assertEqual(self.send("cancel", {"ticket": third["ticket"]}, expect=422)["reason"], "TICKET_EXPIRED")

    def test_catalog_review_is_independent_atomic_and_reversible(self):
        policy = catalog_body(6, 2)
        self.send("save", policy, "reviewer", 403)
        self.change(scopes=["catalog.read", "harness.design", "harness.review", "audit.read"])
        draft = self.send("save", policy)
        active = {"previous": None, "ref": draft["ref"], "sha256": draft["sha256"]}
        self.send("run", dict(RUN, bundle_ref=draft["ref"]), expect=403)
        self.assertEqual(self.send("activate", active, expect=403)["reason"], "SELF_APPROVAL_DENIED")
        self.send("activate", dict(active, sha256="other"), "reviewer", 409)
        self.change(1, tenant="elsewhere")
        self.send("activate", active, "reviewer", 404)
        self.assertEqual(self.send("registry", actor="reviewer")["items"], [])
        self.change(1, tenant="pilot")
        self.send("activate", active, "reviewer")
        self.assertEqual(self.send("resolve", dict(policy, mode="reuse_only"))["bundle_ref"], draft["ref"])
        job = self.send("run", dict(RUN, bundle_ref=draft["ref"]))
        second = self.send("save", catalog_body(48, 1))
        switch = {"previous": None, "ref": second["ref"], "sha256": second["sha256"]}
        self.assertEqual(self.send("activate", switch, "reviewer", 409)["reason"], "REVISION_CONFLICT")
        self.send("activate", dict(switch, previous=draft["ref"]), "reviewer")
        self.send("status", {"job_id": job["job_id"]}, expect=403)
        self.send("activate", dict(active, previous=second["ref"]), "reviewer")
        self.assertEqual(self.send("status", {"job_id": job["job_id"]}), job)
        self.assertEqual([x["ref"] for x in self.send("registry")["items"] if x["active"]], [draft["ref"]])
        with patch("verbhelm.registry.runtime", return_value="different"):
            self.send("run", dict(RUN, bundle_ref=draft["ref"]), expect=403)
        events = self.send("audit")["items"]
        self.assertIn("restore", [e["action"] for e in events])
        self.assertNotIn("sales by channel", json.dumps(events))
        self.assertNotIn(self.tokens["author"], json.dumps(events))

    def test_expired_review_and_capacity(self):
        draft = self.send("save", catalog_body(8, 2))
        with self.engine.store.transaction("pilot") as db:
            db.execute("UPDATE revisions SET created=0 WHERE tenant=?", ("pilot",))
        data = {"previous": None, "sha256": draft["sha256"], "ref": draft["ref"]}
        self.assertEqual(self.send("activate", data, "reviewer", 409)["reason"], "REVIEW_EXPIRED")
        with self.engine.workers, self.engine.workers:
            self.send("export", REFUND, expect=429)
            self.send("session")

    def test_retention_is_tenant_scoped(self):
        a = self.send("run", RUN)
        self.change(tenant="another")
        b = self.send("run", RUN)
        with self.assertRaises(ValueError):
            self.engine.store.prune("pilot", 0)
        with patch("time.time", return_value=time.time() + 172800):
            self.engine.store.prune("pilot", 1)
        self.assertEqual(self.send("status", {"job_id": b["job_id"]}), b)
        self.change(tenant="pilot")
        self.send("status", {"job_id": a["job_id"]}, expect=404)


class Integrations(Fixture):
    def test_snapshot_is_fail_closed_and_does_not_block_refunds(self):
        self.engine.directory = self.root
        self.send("run", RUN, expect=503)
        job = self.send("run", TICKET)
        self.assertEqual(self.send("status", {"job_id": job["job_id"]}), job)
        self.assertEqual(self.send("resolve", catalog_body(12, 3))["profile"], "snapshot")
        path = self.root / "pilot.json"
        now = datetime.now(timezone.utc)
        def write(hours):
            rows = [{"table": "pilot_table", "source_id": "A", "verified_at": (now - timedelta(hours=hours)).isoformat()}]
            path.write_text(json.dumps({"version": "catalog.snapshot/v1", "records": {"sales by channel": rows}}))
        write(1)
        job = self.send("run", RUN)
        self.assertEqual(job["output"]["tables"][0]["table"], "pilot_table")
        write(15)
        self.send("status", {"job_id": job["job_id"]}, expect=409)
        self.send("run", RUN, expect=409)
        result = self.send("preview", {"request": catalog_body(12, 3), "input": RUN["input"]})
        self.assertEqual(result["rows"][0]["after"], "R2")
        self.assertIsNone(result["rows"][0]["before"])
        write(-1)
        self.assertEqual(self.send("run", dict(RUN, request_key="fresh"))["output"]["status"], "NO_EVIDENCE")
        path.write_text('{"version":"future","records":{}}')
        self.send("run", RUN, expect=422)
        with self.assertRaises(ValueError):
            snapshot(self.root, "../pilot")

    @patch.dict(os.environ, {"VERBHELM_MODEL_URL": "https://model.invalid/v1/chat/completions",
                             "VERBHELM_MODEL": "local", "VERBHELM_MODEL_TOKEN": "fixture-only"})
    @patch("verbhelm.gateway.http.client.HTTPSConnection")
    def test_model_proposes_only(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        def message(data, **values):
            response.read.return_value = json.dumps({"choices": [{"message": dict(
                content=json.dumps(data), **values)}]}).encode()
        message({"domain": "catalog", "max_age_h": 9, "max_items": 1})
        self.change(scopes=["model.propose"])
        suggested = self.send("propose", {"prompt": "Find one recent table."})
        self.assertEqual(suggested["next_action"], "human_review")
        self.assertEqual(suggested["request"]["constraints"], catalog_body(9, 1)["constraints"])
        payload = connection.return_value.request.call_args.kwargs["body"]
        for private in ("pilot", "fixture-only", self.tokens["author"]):
            self.assertNotIn(private, payload)
        message({"domain": "refund"}, tool_calls=[{"name": "send"}])
        self.send("propose", {"prompt": "Do it"}, expect=422)
        message({"domain": "catalog", "max_age_h": None, "max_items": 3})
        self.assertEqual(self.send("propose", {"prompt": "Recent tables"})["field"], "max_age_h")
        message({"domain": "catalog", "max_age_h": 12, "max_items": 1, "send": True})
        self.send("propose", {"prompt": "One table"}, expect=422)
        with patch.dict(os.environ, {"VERBHELM_MODEL_URL": "http://model.invalid/chat/completions"}):
            with self.assertRaisesRegex(ValueError, "MODEL_DISABLED"):
                proposal("One table")

    def test_refund_export_runs_offline_in_a_clean_directory(self):
        package = self.send("export", REFUND)
        raw = base64.b64decode(package["base64"], validate=True)
        self.assertEqual(hashlib.sha256(raw).hexdigest(), package["sha256"])
        self.assertEqual(set(package["mutations"]), set(refunds.RULES))
        work = self.root / "isolated"
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            self.assertNotIn("tools/catalog.py", archive.namelist())
            for name in ("LICENSE", "NOTICE"):
                root = Path(__file__).resolve().parents[1]
                self.assertEqual(archive.read(name), (root / name).read_bytes())
            archive.extractall(work)
        for args, phrase in (([], "Please"), (["--lang", "tr"], "İade")):
            result = subprocess.check_output([sys.executable, "-S", "runner.py", *args], cwd=work)
            self.assertIn(phrase, json.loads(result)["draft"])
        evidence = self.send("status", {"evidence_ref": "ev:refund@1"})["evidence"]
        self.assertEqual((evidence["passed"], evidence["total"]), (13, 13))
        self.assertEqual(self.send("run", dict(TICKET, input=dict(refunds.SAMPLE, tool="email.send")),
                                   expect=403)["observed_calls"], [])
        tr = Service(self.engine.store, DEMO, lang="tr").call("harness_run", TICKET)
        self.assertIn("İade", tr["output"]["draft"])

    def test_scoped_preview_and_input_contract(self):
        self.send("resolve", dict(REFUND, constraints={"read_only": True, "send": True}), expect=422)
        self.send("run", dict(TICKET, input=dict(refunds.SAMPLE, transaction_date="2026-02-30")), expect=422)
        self.send("run", dict(TICKET, input=dict(refunds.SAMPLE, sensitive=0)), expect=422)
        self.send("preview", {"request": catalog_body(12, 3), "input": {"kpi": "x", "tool": "sql"}}, expect=422)
        self.assertEqual(self.send("preview", {"request": REFUND, "input": dict(refunds.SAMPLE, sensitive=True)})["calls"], [])
        self.send("run", dict(TICKET, subject="reviewer"), expect=422)

    def test_studio_is_self_contained(self):
        html, nonce = render()
        self.assertIn('lang="en"', html)
        self.assertIn(f'nonce="{nonce}"', html)
        self.assertIn("data:image/png;base64,", html)
        self.assertNotIn(self.tokens["author"], html)
        self.assertNotIn("localStorage", html)
        self.assertNotEqual(nonce, render("tr")[1])


@unittest.skipUnless(os.getenv("VERBHELM_TEST_POSTGRES"), "Requires a disposable PostgreSQL database")
class Postgres(Fixture):
    def test_multiconnection_retries_and_review(self):
        dsn = os.environ["VERBHELM_TEST_POSTGRES"]
        tenant = uuid.uuid4().hex
        self.change(tenant=tenant)
        self.change(1, tenant=tenant)
        self.engine = Application(dsn, self.keys)
        def invoke(_):
            app = Application(dsn, self.keys)
            code, data = app.handle("run", RUN, "Bearer " + self.tokens["author"])
            self.assertEqual(code, 200, str(data))
            return data["job_id"]
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(invoke, range(8)))
        self.assertEqual(len(set(results)), 1)
        self.assertEqual(self.send("status", {"job_id": results[0]})["job_id"], results[0])
        draft = self.send("save", catalog_body(36, 2))
        self.send("activate", {"previous": None, "ref": draft["ref"], "sha256": draft["sha256"]}, "reviewer")
        self.assertEqual(self.send("resolve", catalog_body(36, 2))["bundle_ref"], draft["ref"])
        self.engine.store.prune(tenant, 30)
