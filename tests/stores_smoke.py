"""Integration test for each explicitly provisioned context store."""
import os
import sys
import tempfile
from pathlib import Path

from verbhelm.memory import Memory
from verbhelm.workspace import Workspace


def probe(backend):
    with tempfile.TemporaryDirectory() as tmp:
        ws = Workspace(Path(tmp), "generic")
        os.environ["VERBHELM_MEMORY_BACKEND"] = backend
        if backend == "milvus":
            os.environ["VERBHELM_MILVUS"] = str(Path(tmp, "notes.db"))
        policy = {"mode": "project", "kind": "semantic", "limit": 2}
        with ws.lock():
            first = Memory(ws, "one", policy)
            first.save(["early", "orders", "products"])
            assert first.recall("products")[0] == "products"
            assert sorted(first.recall()) == ["orders", "products"]
            assert Memory(ws, "two", policy).recall() == []
            first.clear()
            assert first.recall() == []
            print(backend, "passed")


if __name__ == "__main__":
    for name in sys.argv[1:]:
        probe(name)
