"""A small transactional store. The service never accepts SQL from requests."""
import sqlite3
import threading
import time
from contextlib import contextmanager

TABLES = (
    """CREATE TABLE IF NOT EXISTS jobs (
        tenant TEXT, subject TEXT, request_key TEXT, body_hash TEXT,
        job_id TEXT PRIMARY KEY, response TEXT NOT NULL,
        UNIQUE(tenant, subject, request_key))""",
    """CREATE TABLE IF NOT EXISTS pending (
        tenant TEXT, subject TEXT, ticket TEXT, payload TEXT NOT NULL,
        state TEXT NOT NULL, expires BIGINT NOT NULL, PRIMARY KEY(tenant,subject,ticket))""",
    """CREATE TABLE IF NOT EXISTS revisions (
        tenant TEXT, ref TEXT, owner TEXT NOT NULL, created BIGINT NOT NULL,
        payload TEXT NOT NULL, checksum TEXT NOT NULL, reviewed_by TEXT,
        active INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(tenant,ref))""",
    "CREATE INDEX IF NOT EXISTS pending_by_owner ON pending(tenant,subject,state,expires)",
    """CREATE UNIQUE INDEX IF NOT EXISTS one_current ON revisions(tenant) WHERE active=1""",
    """CREATE TABLE IF NOT EXISTS events (
        event_id TEXT PRIMARY KEY, tenant TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL,
        outcome TEXT NOT NULL, ref TEXT, at_ms BIGINT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS audit_by_tenant ON events(tenant,at_ms)",
    """CREATE TABLE IF NOT EXISTS job_metadata (
        job_id TEXT PRIMARY KEY, created BIGINT NOT NULL, scope TEXT NOT NULL, source TEXT NOT NULL)""",
)


class Unavailable(Exception):
    pass


class Connection:
    def __init__(self, raw, remote):
        self.raw = raw
        self.remote = remote

    def execute(self, query, params=()):
        sql = query.replace("?", "%s") if self.remote else query
        return self.raw.execute(sql, params)


class Store:
    def __init__(self, location):
        self.location = location
        self.remote = str(location).startswith(("postgresql://", "postgres://"))
        self._ready = False
        self._lock = threading.Lock()

    @contextmanager
    def transaction(self, tenant, timeout=4):
        driver = sqlite3
        if self.remote:
            import psycopg
            driver = psycopg
        try:
            if self.remote:
                raw = driver.connect(self.location, connect_timeout=max(2, int(timeout)))
            else:
                raw = driver.connect(self.location, timeout=timeout)
            try:
                db = Connection(raw, self.remote)
                if self.remote:
                    db.execute("SELECT set_config('statement_timeout', ?, true)",
                               (str(max(1, int(timeout * 1000))),))
                if not self._ready:
                    with self._lock:
                        if not self._ready:
                            if self.remote:
                                db.execute("SELECT pg_advisory_xact_lock(82417127)")
                            for statement in TABLES:
                                db.execute(statement)
                            raw.commit()
                            self._ready = True
                if self.remote:
                    db.execute("SELECT set_config('statement_timeout', ?, true)",
                               (str(max(1, int(timeout * 1000))),))
                    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(?, 0))", (tenant,))
                else:
                    db.execute("BEGIN IMMEDIATE")
                yield db
                raw.commit()
            finally:
                raw.close()
        except driver.Error as exc:
            raise Unavailable from exc

    def prune(self, tenant, days):
        if type(days) is not int or not 1 <= days <= 36500:
            raise ValueError("INVALID_RETENTION")
        since = int(time.time()) - days * 86400
        with self.transaction(tenant) as db:
            db.execute("DELETE FROM pending WHERE tenant=? AND expires<?", (tenant, int(time.time())))
            db.execute("DELETE FROM events WHERE tenant=? AND at_ms<?", (tenant, since * 1000))
            db.execute("""DELETE FROM jobs WHERE tenant=? AND job_id IN
                        (SELECT job_id FROM job_metadata WHERE created<?)""", (tenant, since))
            db.execute("""DELETE FROM job_metadata WHERE created<? AND NOT EXISTS
                          (SELECT 1 FROM jobs j WHERE j.job_id=job_metadata.job_id)""", (since,))
