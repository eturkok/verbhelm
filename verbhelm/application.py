"""HTTP application logic, testable without a network or framework."""
import os
import subprocess
import threading

from .gateway import authenticate, identities, proposal, snapshot
from .registry import record
from .request import RefundRequest, RequestProblem, parse
from .service import Service, blocked
from .storage import Store, Unavailable
from .studio import packaged, preview
from .tools import refunds
from .tools.contract import SCOPE

ROUTES = ("resolve", "run", "status", "resume", "cancel", "preview", "export", "save",
          "activate", "registry", "audit", "propose", "session")


class Application:
    def __init__(self, database, keys_file, catalog_dir=None):
        self.store = Store(database)
        self.keys = keys_file
        self.directory = catalog_dir
        self.workers = threading.BoundedSemaphore(2)
        identities(self.keys)

    def ready(self):
        identities(self.keys)
        with self.store.transaction("readiness") as db:
            db.execute("SELECT 1")

    def handle(self, action, data, header):
        try:
            user = authenticate(self.keys, header)
            if not user:
                return 401, blocked("UNAUTHENTICATED")
            if action not in ROUTES or not isinstance(data, dict):
                return 400, blocked("INVALID_REQUEST")
            loader = (lambda: snapshot(self.directory, user.tenant)) if self.directory else None
            service = Service(self.store, user, snapshot_loader=loader)
            if action in ("save", "activate", "export", "propose"):
                if not self.workers.acquire(blocking=False):
                    return 429, {"status": "retryable", "reason": "CAPACITY", "retry_after_ms": 1000}
                try:
                    result = self.dispatch(action, data, service)
                finally:
                    self.workers.release()
            else:
                result = self.dispatch(action, data, service)
            if action not in ("run", "save", "activate", "resume", "cancel", "session", "registry", "audit", "status") or result.get("status") == "blocked":
                with self.store.transaction(user.tenant) as db:
                    record(db, user, action, result.get("status", "completed"))
            if result.get("status") == "retryable":
                return 503, result
            if result.get("status") == "blocked":
                reason = result["reason"]
                status = 403 if reason in ("TOOL_DENIED", "MISSING_SCOPE", "NOT_APPROVED") else 422
                if reason in ("IDEMPOTENCY_CONFLICT", "TICKET_CLOSED", "SOURCE_CHANGED"):
                    status = 409
                return (404 if reason == "NOT_FOUND" else status), result
            return 200, result
        except RequestProblem as exc:
            return (200 if exc.response["status"] == "needs_input" else 422), exc.response
        except PermissionError as exc:
            return 403, blocked("SELF_APPROVAL_DENIED" if str(exc) == "SELF_APPROVAL_DENIED" else "MISSING_SCOPE")
        except (ValueError, TypeError, RecursionError) as exc:
            code = str(exc)
            if not code.isascii() or not code.replace("_", "").isalpha() or not code.isupper():
                code = "INVALID_INPUT"
            if code == "NOT_FOUND":
                return 404, blocked(code)
            return (409 if code in ("REVISION_CONFLICT", "CHECKSUM_MISMATCH", "REBUILD_REQUIRED",
                                    "REVIEW_EXPIRED") else 422), blocked(code)
        except (OSError, Unavailable, subprocess.SubprocessError):
            return 503, {"status": "retryable", "reason": "DEPENDENCY_UNAVAILABLE"}

    def dispatch(self, action, data, service):
        user = service.principal
        if action in ("resolve", "run", "status", "resume", "cancel"):
            return service.call("harness_" + action, data)
        if action in ("registry", "audit", "session") and data:
            raise ValueError("INVALID_REQUEST")
        if action == "session":
            return {"tenant": user.tenant, "subject": user.subject, "scopes": sorted(user.scopes),
                    "source": "snapshot" if self.directory else "synthetic",
                    "model": bool(os.getenv("VERBHELM_MODEL_URL") and "model.propose" in user.scopes)}
        if action == "registry":
            if SCOPE not in user.scopes:
                raise PermissionError
            return {"items": service.registry.list()}
        if action == "audit":
            return {"items": service.registry.events()}
        if action == "save":
            return service.registry.save(data)
        if action == "activate":
            return service.registry.activate(data)
        if action == "propose":
            if "model.propose" not in user.scopes:
                raise PermissionError
            if data.keys() - {"prompt", "lang"}:
                raise ValueError("INVALID_REQUEST")
            return proposal(data.get("prompt"), data.get("lang", "en"))
        if action == "preview" and set(data) != {"request", "input"}:
            raise ValueError("INVALID_REQUEST")
        req = parse(data.get("request") if action == "preview" else data)
        scope = refunds.READ if isinstance(req, RefundRequest) else SCOPE
        if scope not in user.scopes:
            raise PermissionError
        if action == "preview":
            return preview(req, data["input"], None if isinstance(req, RefundRequest) else service.catalog()[0]())
        if "harness.design" not in user.scopes:
            raise PermissionError
        return packaged(req)
