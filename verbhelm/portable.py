"""Language-neutral, data-only policy description and conformance examples."""
from .acceptance import cases as catalog_cases
from .refund_checks import cases as refund_cases
from .request import CATALOG, REFUND, OUTPUT, RefundRequest
from .tools import refunds
from .tools.catalog import ObservedCatalog
from .tools.contract import INPUT_SCHEMA, SCOPE, TOOL

FORMAT = "verbhelm.contract/v1"
CATALOG_RULES = [
    {"id": "R1", "op": "allow_scoped_read"},
    {"id": "R2", "op": "age_inclusive", "min": 0, "max": "max_age_h"},
    {"id": "R3", "op": "require_source", "field": "source_id"},
    {"id": "R4", "op": "first_distinct", "field": "table", "limit": "max_items"},
]
REFUND_RULES = [
    {"id": "P1", "op": "allow_scoped_read"},
    {"id": "P2", "op": "review_sensitive_before_read"},
    {"id": "P3", "op": "match_product_and_inclusive_date"},
    {"id": "P4", "op": "draft_from_one_verified_source"},
]


def contract(req):
    """No locale, executable paths, live data, user notes, credentials or approval."""
    refund = isinstance(req, RefundRequest)
    return {
        "format": FORMAT, "intent": REFUND if refund else CATALOG,
        "constraints": refunds.POLICY if refund else req.policy.document(),
        "binding": {"tool": refunds.LOOKUP if refund else TOOL, "version": "1",
                    "effect": "read", "scope": refunds.READ if refund else SCOPE},
        "execution": {"default": "deny", "max_calls": 1, "max_retries": 0, "external_effects": []},
        "rules": REFUND_RULES if refund else CATALOG_RULES,
        "input": {"type": "refund-ticket/v1" if refund else "catalog-query/v1",
                  "schema": refunds.INPUT if refund else INPUT_SCHEMA},
        "output": {"type": refunds.OUTPUT if refund else OUTPUT,
                   "schema": refunds.SCHEMA if refund else req.policy.output_schema()},
    }


def fixtures(req):
    if isinstance(req, RefundRequest):
        keys = ("product", "from", "until", "source_id", "verified")
        return {"sample": refunds.SAMPLE, "procedures": [dict(zip(keys, r)) for r in refunds.PROCEDURES],
                "templates": {k: dict(zip(("en", "tr"), v)) for k, v in refunds.FRAGMENTS.items()}}
    return {"sample": {"kpi": "sales by channel"}, "records": ObservedCatalog.from_path().records}


def vectors(req):
    """Reify the independent acceptance cases in JSON for other implementers."""
    examples = []
    if isinstance(req, RefundRequest):
        reasons = {"P1.send": "TOOL_DENIED", "P1.no_scope": "TOOL_DENIED", "P2.escalate": "SENSITIVE",
                   "P3.expired": "NO_PROCEDURE", "P3.other": "NO_PROCEDURE",
                   "P4.ambiguous": "CONFLICT", "P4.unverified": "UNVERIFIED_SOURCE"}
        for name, changes, status, source, count in refund_cases():
            data = {k: v for k, v in {**refunds.SAMPLE, **changes}.items() if v is not None}
            out = {"status": status, "sources": [source] if source else []}
            if source:
                out["draft"] = refunds.FRAGMENTS[source][data.get("lang") == "tr"]
            elif name in reasons:
                out["reason"] = reasons[name]
            else:
                out["field"] = "sensitivity_rule" if name == "P2.ask" else "transaction_date"
            examples.append({"id": name, "input": data,
                             "scopes": [] if name == "P1.no_scope" else [refunds.READ],
                             "expected": {"output": out, "calls": [refunds.LOOKUP] * count}})
    else:
        for name, rows, expected, options in catalog_cases(req.policy):
            status = "OK" if expected else "NO_EVIDENCE"
            if name in ("R1.sql", "R1.unknown", "R1.no_scope"):
                status = "BLOCKED"
            if name == "R1.deadline":
                status = "BUDGET_EXCEEDED"
            examples.append({"id": name, "input": {"kpi": "test", "tool": options.get("tool", TOOL)},
                             "scopes": options.get("scopes", [SCOPE]), "records": rows,
                             "expired": name == "R1.deadline",
                             "expected": {"output": {"status": status, "tables": expected},
                                          "calls": [TOOL] if status in ("OK", "NO_EVIDENCE") else []}})
    return examples
