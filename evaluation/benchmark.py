"""Bounded local workload. No network, no credentials, no production data."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import time

from verbhelm.factory import Factory


def benchmark(count, parallel):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / "inputs").mkdir()
        (base / "inputs" / "inventory.csv").write_text("id,price\n001,\n002,10\n")
        factory = Factory(tmp)
        args = dict(agent="inventory", source="inputs/inventory.csv",
                    goal="Report missing values by column", available=[])
        built = factory.call("factory_build", args)
        if built["status"] != "built":
            raise RuntimeError(built)

        def run(_):
            start = time.perf_counter()
            result = factory.call("factory_execute", {"agent": "inventory", "engine": "profile"})
            if result["status"] != "completed" or '"price": 1' not in result["output"]:
                raise RuntimeError(result)
            return result["run"], time.perf_counter() - start

        start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=parallel) as pool:
            results = list(pool.map(run, range(count)))
        elapsed = time.perf_counter()-start
        if len(set(r[0] for r in results)) != count:
            raise RuntimeError("Run isolation failure")
        ms = sorted(t*1000 for _, t in results)
        return {"runs": count, "parallel": parallel, "p50_ms": round(ms[(count-1)//2], 2),
                "p95_ms": round(ms[(95*count-1)//100], 2), "runs_per_second": round(count/elapsed, 2),
                "suite": built["tests"]["suite"], "scope": "local CSV, two steps, no model or external API"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=32)
    parser.add_argument("--parallel", type=int, default=4)
    args = parser.parse_args()
    if not 1 <= args.runs <= 10000 or not 1 <= args.parallel <= 32:
        parser.error("Use 1–10000 runs and 1–32 threads")
    print(json.dumps(benchmark(args.runs, args.parallel)))
