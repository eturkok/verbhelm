"""One authorization and execution path shared by CLI, MCP and HTTP."""
import json
import subprocess
import time
import uuid
from dataclasses import dataclass
from typing import FrozenSet

from .bundle import check_target, definition
from .refund_checks import evaluate as refund_checks
from .registry import Registry, digest, record
from .request import APPROVED, RefundRequest, RequestProblem, parse
from .review import RULES, evidence
from .storage import Store, Unavailable
from .tools import refunds
from .tools.catalog import ObservedCatalog, execute
from .tools.contract import BINDING, SCOPE, bounded, label, validate_input

OPERATIONS = ("harness_resolve", "harness_run", "harness_status", "harness_resume", "harness_cancel")


@dataclass(frozen=True)
class Principal:
    tenant: str
    subject: str
    scopes: FrozenSet[str]


DEMO = Principal("local", "demo", frozenset({SCOPE, refunds.READ, "harness.design", "audit.read"}))
DENIED = Principal("local", "anonymous", frozenset())


def blocked(reason, **details):
    return {"status": "blocked", "reason": reason, **details}


def permission(ref):
    return refunds.READ if ref == refunds.REF else SCOPE


class Service:
    def __init__(self, database, principal=DENIED, binding=BINDING, catalog_factory=None, lang="en",
                 source="synthetic", snapshot_loader=None):
        self.lang = lang
        self.database = database
        self.store = database if isinstance(database, Store) else Store(database)
        self.principal = principal
        self.binding = binding
        self.catalog_factory = catalog_factory or ObservedCatalog.from_path
        self.source = source
        self.snapshot_loader = snapshot_loader
        self.registry = Registry(self.store, principal)

    def catalog(self):
        if self.snapshot_loader:
            return self.snapshot_loader()
        return self.catalog_factory, self.source

    @property
    def owner(self):
        return self.principal.tenant, self.principal.subject

    def call(self, operation, body):
        if operation not in OPERATIONS or not isinstance(body, dict):
            return blocked("INVALID_REQUEST")
        ref = body.get("bundle_ref")
        if operation == "harness_resolve" and (body.get("output") == refunds.OUTPUT or
                                               body.get("goal") in refunds.GOALS.values()):
            ref = refunds.REF
        if operation == "harness_status" and body.get("evidence_ref") == "ev:" + refunds.REF:
            ref = refunds.REF
        scope = permission(ref)
        if operation == "harness_status" and "job_id" in body and refunds.READ in self.principal.scopes:
            scope = refunds.READ
        if scope not in self.principal.scopes:
            return blocked("MISSING_SCOPE", decision="blocked", required_scopes=[scope],
                           next_action="request_access")
        try:
            if scope == SCOPE:
                check_target(self.binding)
            if operation == "harness_resolve":
                return self._resolve(body)
            if operation == "harness_status":
                return self._status(body)
            if operation in ("harness_resume", "harness_cancel"):
                return self._continue(operation, body)
            return self._run(body)
        except RequestProblem as exc:
            return exc.response
        except TimeoutError:
            return blocked("BUDGET_EXCEEDED")
        except (ValueError, PermissionError) as exc:
            return blocked(str(exc), decision="blocked")
        except (OSError, Unavailable, subprocess.SubprocessError):
            return {"status": "retryable", "reason": "STORE_UNAVAILABLE", "retry_after_ms": 500}

    def _resolve(self, body):
        try:
            req = parse(body, self.lang)
        except RequestProblem as exc:
            if exc.response["status"] != "needs_input":
                raise
            return self._pause(body, exc.response)
        if req.budget < 10:
            return blocked("INSUFFICIENT_BUDGET", decision="blocked", minimum_ms=10)
        ref = req.reference
        refund = isinstance(req, RefundRequest)
        if not req.approved:
            with self.store.transaction(self.owner[0]) as db:
                active, policy = self.registry.current(db)
            if policy == req.policy:
                ref = active
        profile = "snapshot" if not refund and (self.snapshot_loader or self.source != "synthetic") else "synthetic"
        result = {"bundle_ref": ref, "required_scopes": [permission(ref)], "flow": "deterministic",
                  "constraints": refunds.POLICY if refund else req.policy.document(), "profile": profile,
                  "input_schema": "refund-ticket/v1" if refund else "catalog-query/v1"}
        if ref.startswith("draft:"):
            if req.mode == "reuse_only":
                return blocked("NO_MATCH", decision="blocked")
            checks = evidence(req.policy)["cases"]
            return {**result, "decision": "build", "status": "draft", "reason": "NO_EXACT_MATCH",
                    "next_action": "review_draft", "draft": definition(req, checks)}
        return {**result, "decision": "reuse", "status": "ready", "reason": "EXACT_MATCH",
                "next_action": "harness_run", "evidence_ref": "ev:" + ref}

    def _pause(self, body, answer):
        # Only the fixed shorthand goal can reach this point. No free-form prompt is persisted.
        saved = {**body, "lang": body.get("lang", self.lang)}
        now = int(time.time())
        expires = now + 300
        with self.store.transaction(self.owner[0]) as db:
            existing = db.execute("""SELECT ticket,expires FROM pending
                WHERE tenant=? AND subject=? AND payload=? AND state='waiting' AND expires>?""",
                (*self.owner, json.dumps(saved, sort_keys=True), now)).fetchone()
            if existing:
                return {**answer, "ticket": existing[0], "expires_at": existing[1], "next_action": "harness_resume"}
            ticket = "input_" + uuid.uuid4().hex
            db.execute("""INSERT INTO pending VALUES (?,?,?,?,?,?)
                          ON CONFLICT(tenant,subject,ticket) DO NOTHING""",
                       (*self.owner, ticket, json.dumps(saved, sort_keys=True), "waiting", expires))
        return {**answer, "ticket": ticket, "expires_at": expires, "next_action": "harness_resume"}

    def _continue(self, operation, body):
        cancel = operation == "harness_cancel"
        if set(body) != ({"ticket"} if cancel else {"ticket", "answer"}) or not label(body["ticket"]):
            return blocked("INVALID_REQUEST")
        where = (*self.owner, body["ticket"])
        with self.store.transaction(self.owner[0]) as db:
            row = db.execute("""SELECT payload,state,expires FROM pending
                                 WHERE tenant=? AND subject=? AND ticket=?""", where).fetchone()
            if not row:
                return blocked("NOT_FOUND")
            if row[2] <= time.time():
                return blocked("TICKET_EXPIRED")
            if row[1] != "waiting":
                return blocked("TICKET_CLOSED")
            saved = json.loads(row[0])
            if not cancel:
                answer = body["answer"]
                if not isinstance(answer, dict) or len(answer) != 1:
                    return blocked("INVALID_ANSWER")
                try:
                    parse(saved)
                except RequestProblem as missing:
                    if set(answer) != {missing.response.get("field")}:
                        return blocked("INVALID_ANSWER")
                saved["constraints"] = {**saved.get("constraints", {}), **answer}
                try:
                    parse(saved)
                except RequestProblem as exc:
                    if exc.response["status"] != "needs_input":
                        raise
            status = "cancelled" if cancel else "resumed"
            db.execute("UPDATE pending SET state=? WHERE tenant=? AND subject=? AND ticket=?", (status, *where))
            record(db, self.principal, operation, status)
        return {"status": status, "external_effects": []} if cancel else self._resolve(saved)

    def _policy(self, db, ref):
        if ref in APPROVED:
            return APPROVED[ref]
        current, policy = self.registry.current(db)
        if ref != current or policy is None:
            raise ValueError("NOT_APPROVED")
        return policy

    def _run(self, body):
        if body.keys() - {"bundle_ref", "input", "available_ms", "request_key"}:
            return blocked("INVALID_REQUEST")
        ref = body.get("bundle_ref")
        refund = ref == refunds.REF
        if not label(ref) or not (refund or ref.startswith("catalog@")):
            return blocked("NOT_APPROVED")
        budget = body.get("available_ms", 4000)
        if not bounded(budget, 1, 60000):
            return blocked("INVALID_BUDGET")
        if budget < 10:
            return blocked("INSUFFICIENT_BUDGET", minimum_ms=10)
        deadline = time.monotonic() + budget / 1000
        data = body.get("input")
        (refunds.validate if refund else validate_input)(data)
        if refund and "lang" not in data:
            data = dict(data, lang=self.lang)
            body = dict(body, input=data)
        key = body.get("request_key")
        if "request_key" in body and not label(key, 128):
            return blocked("INVALID_REQUEST_KEY")
        key_hash = digest(key) if key is not None else None
        factory, source = (None, "synthetic") if refund else self.catalog()
        fingerprint = digest(body)
        with self.store.transaction(self.owner[0], budget / 1000) as db:
            policy = None if refund else self._policy(db, ref)
            prior = db.execute("""SELECT j.body_hash,j.response,m.source FROM jobs j
                       LEFT JOIN job_metadata m ON j.job_id=m.job_id
                       WHERE j.tenant=? AND j.subject=? AND j.request_key=?""",
                               (*self.owner, key_hash)).fetchone()
            if prior:
                if prior[0] != fingerprint or (prior[2] or "synthetic") != source:
                    return blocked("IDEMPOTENCY_CONFLICT")
                return json.loads(prior[1])
            adapter = refunds.Procedures() if refund else factory()
            scopes = self.principal.scopes
            result = (refunds.execute(data, adapter, scopes, deadline) if refund
                      else execute(policy, data, adapter, scopes, deadline=deadline))
            if result["status"] == "BUDGET_EXCEEDED" or time.monotonic() >= deadline:
                return blocked("BUDGET_EXCEEDED", calls=adapter.calls)
            denied = result["status"].lower() == "blocked"
            response = {"job_id": "job_" + uuid.uuid4().hex, "bundle_ref": ref,
                        "status": "blocked" if denied else "completed",
                        "output": result, "observed_calls": adapter.calls,
                        "external_effects": [], "evidence_ref": "ev:" + ref}
            if denied:
                response["reason"] = "TOOL_DENIED"
            db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?)",
                       (*self.owner, key_hash, fingerprint, response["job_id"], json.dumps(response)))
            db.execute("INSERT INTO job_metadata VALUES (?,?,?,?)",
                       (response["job_id"], int(time.time()), permission(ref), source))
            record(db, self.principal, "run", result["status"], ref)
            return response

    def _status(self, body):
        if set(body) == {"job_id"} and label(body["job_id"]):
            with self.store.transaction(self.owner[0]) as db:
                row = db.execute("""SELECT j.response,m.source FROM jobs j LEFT JOIN job_metadata m
                    ON m.job_id=j.job_id WHERE tenant=? AND subject=? AND j.job_id=?""",
                                 (*self.owner, body["job_id"])).fetchone()
                if not row:
                    return blocked("NOT_FOUND")
                job = json.loads(row[0])
                ref = job["bundle_ref"]
                if permission(ref) not in self.principal.scopes:
                    return blocked("MISSING_SCOPE")
                if ref != refunds.REF:
                    check_target(self.binding)
                    self._policy(db, ref)
                    if (row[1] or "synthetic") != self.catalog()[1]:
                        return blocked("SOURCE_CHANGED")
                return job
        if body.keys() - {"evidence_ref", "requirement_id"}:
            return blocked("INVALID_REQUEST")
        value = body.get("evidence_ref")
        if not label(value) or not value.startswith("ev:"):
            return blocked("NOT_FOUND")
        ref = value[3:]
        rule = body.get("requirement_id")
        rules = refunds.RULES if ref == refunds.REF else RULES
        if "requirement_id" in body and (not label(rule) or rule not in rules):
            return blocked("UNKNOWN_REQUIREMENT")
        if ref == refunds.REF:
            tests = [c for c in refund_checks() if not rule or c["requirement_id"] == rule]
            report = {"cases": tests, "total": len(tests), "passed": sum(c["passed"] for c in tests)}
        else:
            with self.store.transaction(self.owner[0]) as db:
                report = evidence(self._policy(db, ref), rule)
        return {"status": "completed", "bundle_ref": ref, "evidence": report}
