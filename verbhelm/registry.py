"""Immutable verified drafts and atomic, independently reviewed activation."""
import hashlib
import json
import tempfile
import time
import uuid
from pathlib import Path

from . import __version__
from .bundle import FILES, ROOT, build
from .request import CATALOG, Request, parse
from .tools.contract import label


def digest(body):
    content = json.dumps(body, sort_keys=True, allow_nan=False).encode()
    return hashlib.sha256(content).hexdigest()


def runtime():
    return digest([__version__, *[hashlib.sha256((ROOT / source).read_bytes()).hexdigest()
                                 for source in sorted([*FILES.values(), "runner.mjs", "portable.py"])]])


def record(db, user, action, outcome, ref=None):
    db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?)",
               (uuid.uuid4().hex, user.tenant, user.subject, action, outcome, ref, time.time_ns() // 1000000))


def compile_verified(req):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "bundle.zip"
        info = build(req, path)
        return info, path.read_bytes()


class Registry:
    def __init__(self, store, principal):
        self.store, self.user = store, principal

    def current(self, db):
        row = db.execute("""SELECT ref,payload FROM revisions
                            WHERE tenant=? AND active=1 AND reviewed_by IS NOT NULL""",
                         (self.user.tenant,)).fetchone()
        if not row:
            return None, None
        payload = json.loads(row[1])
        if payload["runtime"] != runtime():
            return row[0], None
        return row[0], parse(payload["request"]).policy

    def list(self):
        with self.store.transaction(self.user.tenant) as db:
            rows = db.execute("""SELECT ref,owner,created,payload,checksum,reviewed_by,active
                FROM revisions WHERE tenant=? ORDER BY active DESC,created DESC,ref LIMIT 100""",
                              (self.user.tenant,)).fetchall()
        return [{"ref": ref, "author": author, "created": ts, "constraints": parse(json.loads(body)["request"]).policy.document(),
                 "sha256": checksum, "reviewer": approver, "active": bool(active)}
                for ref, author, ts, body, checksum, approver, active in rows]

    def save(self, body):
        if "harness.design" not in self.user.scopes or "catalog.read" not in self.user.scopes:
            raise PermissionError("MISSING_SCOPE")
        req = parse(body)
        if not isinstance(req, Request) or req.approved:
            raise ValueError("ALREADY_REGISTERED")
        # Normalize to the machine policy before review. Never retain task prose.
        body = {"intent": CATALOG, "constraints": req.policy.document()}
        info, _ = compile_verified(parse(body))
        checksum = info["sha256"]
        ref = "catalog@" + checksum[:24]
        with self.store.transaction(self.user.tenant) as db:
            db.execute("""INSERT INTO revisions (tenant,ref,owner,created,payload,checksum)
                       VALUES (?,?,?,?,?,?) ON CONFLICT(tenant,ref) DO NOTHING""",
                       (self.user.tenant, ref, self.user.subject, int(time.time()), json.dumps({"runtime": runtime(), "request": body}), checksum))
            db.execute("""UPDATE revisions SET created=? WHERE tenant=? AND ref=? AND owner=?
                       AND reviewed_by IS NULL""", (int(time.time()), self.user.tenant, ref, self.user.subject))
            record(db, self.user, "save", "verified", ref)
        return {"status": "verified", "ref": ref, "sha256": checksum, "passed": info["passed"],
                "mutations": info["mutations"]}

    def activate(self, body):
        if "harness.review" not in self.user.scopes or "catalog.read" not in self.user.scopes:
            raise PermissionError("MISSING_SCOPE")
        if set(body) != {"ref", "sha256", "previous"} or not label(body["ref"]) or not label(body["sha256"]):
            raise ValueError("INVALID_REQUEST")
        user, ref = self.user, body["ref"]
        with self.store.transaction(user.tenant) as db:
            row = db.execute("""SELECT owner,payload,checksum,created,reviewed_by
                                FROM revisions WHERE tenant=? AND ref=?""", (user.tenant, ref)).fetchone()
        if not row:
            raise ValueError("NOT_FOUND")
        if row[0] == user.subject:
            raise PermissionError("SELF_APPROVAL_DENIED")
        if row[2] != body["sha256"]:
            raise ValueError("CHECKSUM_MISMATCH")
        info, _ = compile_verified(parse(json.loads(row[1])["request"]))
        if info["sha256"] != row[2]:
            raise ValueError("REBUILD_REQUIRED")
        with self.store.transaction(user.tenant) as db:
            previous = self.current(db)[0]
            if previous != body["previous"]:
                raise ValueError("REVISION_CONFLICT")
            if not row[4] and time.time() > row[3] + 86400:
                raise ValueError("REVIEW_EXPIRED")
            db.execute("UPDATE revisions SET active=0 WHERE tenant=?", (user.tenant,))
            db.execute("UPDATE revisions SET active=1, reviewed_by=? WHERE tenant=? AND ref=?",
                       (user.subject, user.tenant, ref))
            record(db, user, "restore" if row[4] else "approve", "active", ref)
        return {"status": "active", "ref": ref, "previous": previous}

    def events(self):
        if "audit.read" not in self.user.scopes:
            raise PermissionError("MISSING_SCOPE")
        with self.store.transaction(self.user.tenant) as db:
            rows = db.execute("""SELECT event_id,actor,action,outcome,ref,at_ms FROM events
                                 WHERE tenant=? ORDER BY at_ms DESC LIMIT 100""",
                              (self.user.tenant,)).fetchall()
        return [dict(zip(("id", "actor", "action", "outcome", "ref", "at_ms"), r)) for r in rows]
