"""The local CLI and stdio server share one authority and execution path."""
import hashlib
import json
import sqlite3
import time
import uuid
from contextlib import closing
from dataclasses import dataclass
from typing import FrozenSet

from .bundle import check_target, definition
from .request import APPROVED, RequestProblem, parse
from .review import RULES, evidence
from .tools.catalog import ObservedCatalog, execute
from .tools.contract import BINDING, SCOPE, bounded, label, validate_input

OPERATIONS = ("harness_resolve", "harness_run", "harness_status")


@dataclass(frozen=True)
class Principal:
    tenant: str
    subject: str
    scopes: FrozenSet[str]


DEMO = Principal("local", "demo", frozenset({SCOPE}))
DENIED = Principal("local", "anonymous", frozenset())


def digest(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True, allow_nan=False).encode()).hexdigest()


def blocked(reason, **details):
    return {"status": "blocked", "reason": reason, **details}


class Service:
    def __init__(self, database, principal=DENIED, binding=BINDING, catalog_factory=None, lang="en"):
        self.lang = lang
        self.database = database
        self.principal = principal
        self.binding = binding
        self.catalog_factory = catalog_factory or ObservedCatalog.from_path

    def call(self, operation, body):
        if operation not in OPERATIONS or not isinstance(body, dict):
            return blocked("INVALID_REQUEST")
        if SCOPE not in self.principal.scopes:
            return blocked("MISSING_SCOPE", decision="blocked", required_scopes=[SCOPE],
                           next_action="request_access")
        try:
            check_target(self.binding)
            if operation == "harness_resolve":
                return self._resolve(body)
            if operation == "harness_status":
                return self._status(body)
            return self._run(body)
        except RequestProblem as exc:
            return exc.response
        except ValueError as exc:
            return blocked(str(exc), decision="blocked")
        except (OSError, sqlite3.Error):
            return {"status": "retryable", "reason": "LOCAL_STORE_UNAVAILABLE",
                    "retry_after_ms": 500}

    def _resolve(self, body):
        req = parse(body, self.lang)
        if req.budget < 10:
            return blocked("INSUFFICIENT_BUDGET", decision="blocked", minimum_ms=10)
        ref = req.reference
        result = {"bundle_ref": ref, "required_scopes": [SCOPE], "flow": "deterministic",
                  "constraints": req.policy.document(), "profile": "synthetic",
                  "input_schema": "catalog-query/v1"}
        if not req.approved:
            checks = evidence(req.policy)["cases"]
            return {**result, "decision": "build", "status": "draft", "reason": "NO_EXACT_MATCH",
                    "next_action": "review_draft", "draft": definition(req, checks)}
        return {**result, "decision": "reuse", "status": "ready",
                "reason": "EXACT_MATCH", "next_action": "harness_run",
                "evidence_ref": "ev:" + ref}

    def connect(self, timeout=1.0):
        db = sqlite3.connect(self.database, timeout=timeout)
        try:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                tenant TEXT, subject TEXT, request_key TEXT, body_hash TEXT,
                job_id TEXT PRIMARY KEY, response TEXT NOT NULL,
                UNIQUE(tenant,subject,request_key))""")
        except Exception:
            db.close()
            raise
        return db

    @property
    def owner(self):
        return (self.principal.tenant, self.principal.subject)

    def _run(self, body):
        if body.keys() - {"bundle_ref", "input", "available_ms", "request_key"}:
            return blocked("INVALID_REQUEST")
        ref = body.get("bundle_ref")
        if not label(ref) or ref not in APPROVED:
            return blocked("NOT_APPROVED")
        budget = body.get("available_ms", 4000)
        if not bounded(budget, 1, 60000):
            return blocked("INVALID_BUDGET")
        if budget < 10:
            return blocked("INSUFFICIENT_BUDGET", minimum_ms=10)
        deadline = time.monotonic() + budget / 1000
        validate_input(body.get("input"))
        key = body.get("request_key")
        if "request_key" in body and not label(key, 128):
            return blocked("INVALID_REQUEST_KEY")
        key_hash = digest(key) if key is not None else None
        fingerprint = digest(body)
        with closing(self.connect(timeout=budget / 1000)) as db, db:
            # Serialize check + dispatch + insert for a given local database.
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute(
                "SELECT body_hash,response FROM jobs WHERE tenant=? AND subject=? AND request_key=?",
                (*self.owner, key_hash),
            ).fetchone()
            if prior:
                if prior[0] != fingerprint:
                    return blocked("IDEMPOTENCY_CONFLICT")
                return json.loads(prior[1])
            catalog = self.catalog_factory()
            result = execute(APPROVED[ref], body["input"], catalog, self.principal.scopes,
                             deadline=deadline)
            if result["status"] == "BUDGET_EXCEEDED":
                return blocked("BUDGET_EXCEEDED", calls=catalog.calls)
            response = {"job_id": "job_" + uuid.uuid4().hex, "bundle_ref": ref,
                        "status": "blocked" if result["status"] == "BLOCKED" else "completed",
                        "output": result, "observed_calls": catalog.calls,
                        "external_effects": [], "evidence_ref": "ev:" + ref}
            if response["status"] == "blocked":
                response["reason"] = "TOOL_DENIED"
            db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?)",
                       (*self.owner, key_hash, fingerprint, response["job_id"], json.dumps(response)))
            return response

    def _status(self, body):
        if set(body) == {"job_id"} and label(body["job_id"]):
            with closing(self.connect()) as db:
                row = db.execute("SELECT response FROM jobs WHERE tenant=? AND subject=? AND job_id=?",
                                 (*self.owner, body["job_id"])).fetchone()
            return json.loads(row[0]) if row else blocked("NOT_FOUND")
        if body.keys() - {"evidence_ref", "requirement_id"}:
            return blocked("INVALID_REQUEST")
        ref = body.get("evidence_ref")
        if not label(ref) or not ref.startswith("ev:") or ref[3:] not in APPROVED:
            return blocked("NOT_FOUND")
        rule = body.get("requirement_id")
        if "requirement_id" in body and (not label(rule) or rule not in RULES):
            return blocked("UNKNOWN_REQUIREMENT")
        return {"status": "completed", "bundle_ref": ref[3:],
                "evidence": evidence(APPROVED[ref[3:]], rule)}
