"""Evidence about the same input, stable across executions."""
from .acceptance import evaluate
from .request import APPROVED
from .tools.catalog import SAMPLE_KPI, ObservedCatalog, execute
from .tools.contract import SCOPE

RULES = {
    "R1": ("Catalog read only", "tools/catalog.py:execute"),
    "R2": ("Verification age is within the inclusive window", "tools/catalog.py:exclusion"),
    "R3": ("Require a source for each table, abstain if none remain", "tools/catalog.py:exclusion"),
    "R4": ("Return the first eligible distinct tables in catalog order", "tools/catalog.py:exclusion"),
}


def evidence(policy, requirement_id=None):
    checks = evaluate(policy)
    if requirement_id is not None:
        if requirement_id not in RULES:
            raise ValueError("UNKNOWN_REQUIREMENT")
        checks = [c for c in checks if c["requirement_id"] == requirement_id]
    return {"passed": sum(c["passed"] for c in checks), "total": len(checks), "cases": checks}


def compare(before, after, kpi=SAMPLE_KPI, catalog=None):
    catalog = catalog or ObservedCatalog.from_path()
    traces = [[], []]
    outputs = [execute(p, {"kpi": kpi}, catalog, {SCOPE}, trace=t)
               for p, t in zip((before, after), traces)]
    changes = []
    for row, old, new in zip(catalog.records.get(kpi.strip(), []), *traces):
        left, right = old["excluded_by"], new["excluded_by"]
        if left != right:
            changes.append({"index": old["index"], "table": row.get("table"),
                            "before": left or "included", "after": right or "included"})
    return {"before": {"constraints": before.document(), **outputs[0]},
            "after": {"constraints": after.document(), **outputs[1]},
            "changed_rows": changes, "added_scopes": [], "removed_scopes": []}


def sample_diff():
    return compare(APPROVED["catalog@1"], APPROVED["catalog@2"])
