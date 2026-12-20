"""Small, bounded memory per workspace and frozen plan. Credentials stay in the environment."""
import contextlib
import json
import os
import sqlite3
import time
import uuid

from .intelligence import cosine, vectors
from .tools.contract import loads
from .workspace import atomic, digest, encode, regular, require


def recommend(policy):
    if policy["mode"] != "project":
        return {"kind": "working" if policy["mode"] == "run" else "none", "backend": "run"}
    kind = policy.get("kind", "episodic")
    allowed = os.environ.get("VERBHELM_MEMORY_BACKEND", "sqlite")
    if allowed == "auto":
        allowed = "sqlite"
        if kind in ("semantic", "vector") and os.getenv("VERBHELM_MILVUS"):
            allowed = "milvus"
        elif kind in ("semantic", "vector") and os.getenv("VERBHELM_PGVECTOR"):
            allowed = "pgvector"
        elif kind == "shared" and os.getenv("VERBHELM_REDIS"):
            allowed = "redis"
        elif os.getenv("VERBHELM_POSTGRES"):
            allowed = "postgres"
    require(allowed in ("sqlite", "redis", "pgvector", "milvus", "postgres"), "UNKNOWN_MEMORY_STORE")
    return {"kind": kind, "backend": allowed, "limit": policy.get("limit", 12),
            "ttl": policy.get("ttl", 2592000), "budget": policy.get("budget", 2000)}


def identity(ws):
    path = ws.path(".verbhelm/workspace-id")
    if not path.exists():
        atomic(path, uuid.uuid4().hex.encode())
    return digest(regular(path, 64))


def projection(vector):
    out = [0.0] * 256
    for i, num in enumerate(vector):
        out[i % 256] += num
    return out


class Memory:
    def __init__(self, ws, plan_id, policy):
        self.ws = ws
        self.policy = recommend(policy)
        require(policy["mode"] == "project", "MEMORY_DISABLED")
        scope = plan_id
        if self.policy["kind"] == "shared":
            scope = policy.get("group")
            require(scope and scope == os.environ.get("VERBHELM_SHARED_GROUP"), "SHARING_NOT_GRANTED")
        self.bucket = digest(encode([identity(ws), scope, self.policy["kind"]]))
        self.backend = self.policy["backend"]
        self.uri = os.getenv("VERBHELM_" + self.backend.upper())
        require(self.backend == "sqlite" or self.uri, "MEMORY_BACKEND_UNCONFIGURED")
        self.legacy = ws.path(f".verbhelm/memory/{plan_id}.json")

    def _transfer(self, entries=None):
        """A bounded collection. Serialize writes under the workspace lock."""
        key = self.bucket
        if self.backend == "redis":
            import redis
            with redis.Redis.from_url(self.uri, socket_timeout=5, socket_connect_timeout=5) as client:
                name = "verbhelm:" + key
                if entries is None:
                    return loads((client.get(name) or b"[]").decode())
                if entries:
                    client.set(name, encode(entries), ex=self.policy["ttl"])
                else:
                    client.delete(name)
                return
        if self.backend == "milvus":
            from pymilvus import MilvusClient
            client = MilvusClient(uri=self.uri, token=os.getenv("VERBHELM_MILVUS_TOKEN", ""), timeout=10)
            try:
                table = "verbhelm_memory_v1"
                if not client.has_collection(table):
                    client.create_collection(table, dimension=256, id_type="string", max_length=128,
                                             auto_id=False, metric_type="COSINE")
                found = client.query(table, filter='bucket == "' + key + '"',
                                     output_fields=["id", "payload"], limit=256)
                if entries is None:
                    return [loads(row["payload"]) for row in found]
                records = [{"id": key + e["id"], "bucket": key, "vector": e["vec"],
                            "payload": json.dumps(e, ensure_ascii=False)} for e in entries]
                if records:
                    client.upsert(table, records)
                removed = list({row["id"] for row in found} - {r["id"] for r in records})
                if removed:
                    client.delete(table, ids=removed)
                client.flush(table)
                return
            finally:
                client.close()
        if self.backend == "sqlite":
            path = self.ws.path(".verbhelm/context.sqlite")
            for suffix in ("-journal", "-wal", "-shm"):
                self.ws.path(".verbhelm/context.sqlite" + suffix)
            db = sqlite3.connect(path)
            marker = "?"
        else:
            import psycopg
            db = psycopg.connect(self.uri, connect_timeout=5, options="-c statement_timeout=5000")
            marker = "%s"
        vector = self.backend == "pgvector"
        table = "verbhelm_vectors" if vector else "verbhelm_context"
        extra = ", embedding vector(256)" if vector else ""
        with contextlib.closing(db), db:
            db.execute(f"CREATE TABLE IF NOT EXISTS {table} (bucket TEXT, item TEXT, payload TEXT{extra},"
                       " PRIMARY KEY(bucket, item))")
            if entries is None:
                return [loads(row[0]) for row in db.execute(
                    f"SELECT payload FROM {table} WHERE bucket={marker} LIMIT 256", (key,))]
            db.execute(f"DELETE FROM {table} WHERE bucket={marker}", (key,))
            for e in entries:
                values = [key, e["id"], json.dumps(e, ensure_ascii=False)]
                params = ",".join([marker] * 3)
                if vector:
                    values.append(json.dumps(e["vec"]))
                    params += ",%s::vector"
                db.execute(f"INSERT INTO {table} VALUES ({params})", values)

    def transfer(self, entries=None):
        try:
            return self._transfer(entries)
        except Exception:
            raise ValueError("MEMORY_BACKEND_ERROR:" + self.backend) from None

    def read(self):
        now = int(time.time())
        old = self.transfer()
        require(isinstance(old, list) and all(isinstance(row, dict) and isinstance(row.get("note"), str)
                and type(row.get("at")) is int and isinstance(row.get("vec"), list) for row in old),
                "INVALID_MEMORY")
        live = sorted((e for e in old if e["at"] + self.policy["ttl"] > now), key=lambda e: e["at"])
        if len(live) != len(old):
            self.transfer(live)
        return live

    def save(self, notes):
        if not notes:
            return
        old = {row["note"]: row for row in self.read()}
        for note, vec in zip(notes, vectors(notes)):
            old.pop(note, None)
            old[note] = {"note": note, "at": int(time.time()), "vec": projection(vec),
                         "id": digest(note.encode())}
        self.transfer(list(old.values())[-self.policy["limit"]:])

    def recall(self, query=""):
        if self.legacy.exists():
            previous = loads(regular(self.legacy).decode())
            require(isinstance(previous, list) and all(isinstance(t, str) for t in previous), "INVALID_MEMORY")
            self.save(previous)
            self.legacy.unlink()
        rows = self.read()
        if query and rows:
            vec = projection(vectors([query])[0])
            rows.sort(key=lambda e: cosine(e["vec"], vec), reverse=True)
        else:
            rows.reverse()
        budget, picked = self.policy["budget"], []
        for row in rows:
            if len(row["note"]) <= budget:
                picked.append(row["note"])
                budget -= len(row["note"])
        return picked

    def clear(self):
        self.transfer([])
        self.legacy.unlink(missing_ok=True)
