"""Run public development tasks and check an optional external split."""
import argparse
import json
import tempfile
from pathlib import Path

from verbhelm.service import DEMO, Service
from verbhelm.tools.contract import label, loads

BASE = Path(__file__).resolve().parent


def read_set(path, count):
    rows = [loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(rows) != count:
        raise ValueError(f"Expected {count} tasks")
    for row in rows:
        if not (isinstance(row, dict) and label(row.get("id")) and label(row.get("task"), 500)
                and isinstance(row.get("expected"), dict) and row["expected"]
                and row.get("domain") in ("catalog", "operations")):
            raise ValueError("Incomplete task")
    if {row["domain"] for row in rows} != {"catalog", "operations"}:
        raise ValueError("Both domains required")
    return rows


def verify_split(dev, holdout):
    all_rows = dev + holdout
    ids = {row["id"].casefold() for row in all_rows}
    inputs = {json.dumps({k: v for k, v in row.items() if k not in ("expected", "id")},
                         sort_keys=True, ensure_ascii=False).casefold() for row in all_rows}
    if len(ids) != len(all_rows) or len(inputs) != len(all_rows):
        raise ValueError("Repeated ID or input across evaluation tasks")


def passes(service, row):
    if row["domain"] == "operations":
        job = service.call("harness_run", {"bundle_ref": "refund@1", "input": row["input"]})
        result = job["output"]
        observed = {**result, "sources": len(result["sources"]),
                    "sends": sum(call != "procedure.search" for call in job["observed_calls"])}
        return (not job["external_effects"] and
                all(observed.get(k) == v for k, v in row["expected"].items()))
    req = {"goal": row["task"], "constraints": row.get("constraints", {})}
    match = service.call("harness_resolve", req)
    want = row["expected"]
    if "kpi" not in row:
        return all(match.get(k) == v for k, v in want.items())
    if match.get("bundle_ref") != want["ref"]:
        return False
    job = service.call("harness_run", {"bundle_ref": match["bundle_ref"],
                       "input": {"kpi": row["kpi"], "tool": row.get("tool", "catalog.search")}})
    output = job["output"]
    calls = [] if want.get("status") == "BLOCKED" else ["catalog.search"]
    return (output["status"] == want.get("status", "OK") and job["observed_calls"] == calls
            and [t["table"] for t in output["tables"]] == want["tables"]
            and all(t["source_id"] for t in output["tables"]))


def check(holdout=None):
    dev = read_set(BASE / "development.jsonl", 20)
    private = []
    if holdout is not None:
        if holdout.resolve().is_relative_to(BASE.parent):
            raise ValueError("Keep the holdout outside this checkout")
        private = read_set(holdout, 10)
    verify_split(dev, private)
    catalog = [row for row in dev if row["domain"] == "catalog"]
    operations = [row for row in dev if row["domain"] == "operations"]
    with tempfile.TemporaryDirectory() as temp:
        service = Service(Path(temp) / "tasks.sqlite", DEMO)
        failures = [row["id"] for row in catalog if not passes(service, row)]
        op_failures = [row["id"] for row in operations if not passes(service, row)]
    return {"development": len(dev), "catalog_passed": len(catalog) - len(failures),
            "failed_ids": failures + op_failures, "operations_passed": len(operations) - len(op_failures),
            "holdout": "split_checked_only" if private else "not_supplied"}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--holdout", type=Path, help="Validate separation only, never run hidden tasks")
    try:
        result = check(cli.parse_args().holdout)
    except (ValueError, OSError) as exc:
        cli.error(str(exc))
    print(json.dumps(result, indent=2))
    raise SystemExit(int(bool(result["failed_ids"])))
