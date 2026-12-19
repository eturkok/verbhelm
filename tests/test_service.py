import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path

from verbhelm.service import DEMO, Principal, Service
from verbhelm.tools.catalog import ObservedCatalog
from verbhelm.tools.contract import BINDING

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class ServiceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "store.sqlite"
        self.catalog = ObservedCatalog.from_path()
        self.service = Service(self.path, DEMO, catalog_factory=lambda: self.catalog)
        self.request = json.loads((EXAMPLES / "resolve.json").read_text(encoding="utf-8"))
        self.body = json.loads((EXAMPLES / "run.json").read_text(encoding="utf-8"))

    def test_resolve_is_read_only(self):
        result = self.service.call("harness_resolve", self.request)
        self.assertEqual(result["decision"], "reuse")
        self.assertEqual(result["bundle_ref"], "catalog@2")
        self.assertEqual(self.catalog.calls, [])
        self.assertFalse(self.path.exists())

    def test_draft_is_not_authority(self):
        self.request["constraints"]["max_age_h"] = 8
        result = self.service.call("harness_resolve", self.request)
        self.assertEqual(result["status"], "draft")
        self.assertEqual(result["draft"]["constraints"]["max_age_h"], 8)
        self.body["bundle_ref"] = result["bundle_ref"]
        self.assertEqual(self.service.call("harness_run", self.body)["reason"], "NOT_APPROVED")
        self.request["mode"] = "reuse_only"
        self.assertEqual(self.service.call("harness_resolve", self.request)["reason"], "NO_MATCH")
        self.assertEqual(self.catalog.calls, [])

    def test_missing_age_then_resolve(self):
        del self.request["constraints"]["max_age_h"]
        result = self.service.call("harness_resolve", self.request)
        self.assertEqual(result["status"], "needs_input")
        self.assertEqual(result["field"], "max_age_h")
        self.assertEqual(result["counterexample"]["age_h"], 18)
        self.request["constraints"]["max_age_h"] = 24
        self.assertEqual(self.service.call("harness_resolve", self.request)["bundle_ref"], "catalog@1")

    def test_status_by_rule(self):
        result = self.service.call("harness_status", {"evidence_ref": "ev:catalog@2",
                                                      "requirement_id": "R2"})
        evidence = result["evidence"]
        self.assertGreater(evidence["passed"], 0)
        self.assertEqual({case["requirement_id"] for case in evidence["cases"]}, {"R2"})

    def test_default_denial_and_revalidation(self):
        denied = Service(self.path)
        self.assertEqual(denied.call("harness_resolve", self.request)["reason"], "MISSING_SCOPE")
        job = self.service.call("harness_run", self.body)
        denied = Service(self.path, Principal(DEMO.tenant, DEMO.subject, frozenset()))
        self.assertEqual(denied.call("harness_run", self.body)["reason"], "MISSING_SCOPE")
        self.assertEqual(denied.call("harness_status", {"job_id": job["job_id"]})["reason"],
                         "MISSING_SCOPE")

    def test_no_impersonation_or_permission_override(self):
        for field in ("scopes", "tenant", "subject", "approved", "binding"):
            result = self.service.call("harness_run", {**self.body, field: True})
            self.assertEqual(result["reason"], "INVALID_REQUEST")
        self.assertEqual(self.catalog.calls, [])

    def test_denied_sql(self):
        self.body["input"]["tool"] = "sql.execute"
        result = self.service.call("harness_run", self.body)
        self.assertEqual(result["reason"], "TOOL_DENIED")
        self.assertEqual(result["observed_calls"], [])
        self.assertEqual(self.catalog.calls, [])

    def test_isolation(self):
        job = self.service.call("harness_run", self.body)
        for tenant, sub in (("other", DEMO.subject), (DEMO.tenant, "other")):
            other = Service(self.path, Principal(tenant, sub, DEMO.scopes))
            result = other.call("harness_status", {"job_id": job["job_id"]})
            self.assertEqual(result["reason"], "NOT_FOUND")
            self.assertNotEqual(other.call("harness_run", self.body)["job_id"], job["job_id"])

    def test_persistent_idempotency_and_conflict(self):
        job = self.service.call("harness_run", self.body)
        other = Service(self.path, DEMO)
        self.assertEqual(other.call("harness_run", self.body), job)
        self.assertEqual(other.call("harness_status", {"job_id": job["job_id"]}), job)
        self.body["input"]["kpi"] = "private text"
        self.assertEqual(other.call("harness_run", self.body)["reason"], "IDEMPOTENCY_CONFLICT")
        self.assertEqual(self.catalog.calls, ["catalog.search"])

    def test_concurrent_retries(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            jobs = list(pool.map(lambda _: self.service.call("harness_run", self.body), range(12)))
        self.assertEqual(len({j["job_id"] for j in jobs}), 1)
        self.assertEqual(self.catalog.calls, ["catalog.search"])

    def test_absent_key_does_not_deduplicate(self):
        del self.body["request_key"]
        self.body["input"]["kpi"] = "unlisted query"
        a = self.service.call("harness_run", self.body)
        b = self.service.call("harness_run", self.body)
        self.assertEqual(a["output"]["status"], "NO_EVIDENCE")
        self.assertNotEqual(a["job_id"], b["job_id"])
        self.assertNotIn(b"unlisted query", self.path.read_bytes())

    def test_budget_before_dispatch(self):
        self.body["available_ms"] = 1
        self.assertEqual(self.service.call("harness_run", self.body)["reason"], "INSUFFICIENT_BUDGET")
        self.assertEqual(self.catalog.calls, [])

    def test_binding_drift_before_replay(self):
        job = self.service.call("harness_run", self.body)
        self.assertEqual(job["status"], "completed")
        binding = deepcopy(BINDING)
        del binding["returns"]["source_id"]
        other = Service(self.path, DEMO, binding)
        result = other.call("harness_run", self.body)
        self.assertIn("INCOMPATIBLE_BINDING", result["reason"])
        self.assertEqual(self.catalog.calls, ["catalog.search"])
