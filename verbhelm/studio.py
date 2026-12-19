"""Shared preview engine and self-contained offline workbench."""
import base64
import html
import json
import secrets
from pathlib import Path

from . import __version__
from .refund_checks import evaluate as refund_checks
from .portable import contract
from .registry import compile_verified
from .request import APPROVED, CATALOG, REFUND, RefundRequest, parse
from .review import evidence
from .tools import refunds
from .tools.catalog import ObservedCatalog, execute
from .tools.contract import SCOPE, label
from .tools.language import GOAL

ROOT = Path(__file__).resolve().parent
WINDOWS = (6, 12, 24, 48)
SCENARIOS = [
    refunds.SAMPLE, dict(refunds.SAMPLE, product="disputed"), dict(refunds.SAMPLE, product="incomplete"),
    dict(refunds.SAMPLE, sensitive=True), {k: v for k, v in refunds.SAMPLE.items() if k != "transaction_date"},
    dict(refunds.SAMPLE, tool="email.send"),
]


def catalog_body(age, cap):
    return {"intent": CATALOG, "constraints": {"read_only": True, "max_age_h": age, "max_items": cap}}


def preview(req, data, catalog=None):
    if isinstance(req, RefundRequest):
        adapter = refunds.Procedures()
        output = refunds.execute(data, adapter, {refunds.READ})
        return {"contract": contract(req), "output": output, "calls": adapter.calls, "rows": [], "cases": refund_checks()}
    if not isinstance(data, dict) or set(data) != {"kpi"} or not label(data["kpi"]):
        raise ValueError("INVALID_INPUT")
    catalog = catalog or ObservedCatalog.from_path()
    old, new = [], []
    execute(APPROVED["catalog@1"], data, catalog, {SCOPE}, trace=old)
    result = execute(req.policy, data, catalog, {SCOPE}, trace=new)
    rows = []
    for row, before, after in zip(catalog.records.get(data["kpi"].strip(), []), old, new):
        rows.append({"table": row["table"], "source": row["source_id"], "age": row["age_h"],
                     "before": before["excluded_by"], "after": after["excluded_by"]})
    return {"contract": contract(req), "rows": rows, "output": result, "calls": catalog.calls, "cases": evidence(req.policy)["cases"]}


def packaged(req):
    report, archive = compile_verified(req)
    return {"sha256": report["sha256"], "mutations": report["mutations"],
            "base64": base64.b64encode(archive).decode(), "ref": req.reference}


def offline():
    dataset = {"packages": {}, "catalog": {}, "refund": {}}
    for age in WINDOWS:
        for cap in (1, 2, 3):
            req = parse(catalog_body(age, cap))
            name = f"{age}-{cap}"
            dataset["packages"][name] = packaged(req)
            dataset["catalog"][name] = [preview(req, {"kpi": kpi}) for kpi in
                                         ("sales by channel", "order count", "unknown metric")]
    req = parse({"intent": REFUND, "constraints": refunds.POLICY})
    dataset["packages"]["refund"] = packaged(req)
    for lang in GOAL:
        dataset["refund"][lang] = [preview(req, dict(item, lang=lang)) for item in SCENARIOS]
    return dataset


def render(lang="en", standalone=False):
    nonce = secrets.token_urlsafe(24)
    data = {"lang": lang, "version": __version__, "inputs": SCENARIOS,
            "offline": offline() if standalone else None}
    markup = (ROOT / "studio.html").read_text(encoding="utf-8")
    values = {"LICENSE": html.escape((ROOT / "LICENSE").read_text(encoding="utf-8")),
              "NOTICE": html.escape((ROOT / "NOTICE").read_text(encoding="utf-8")),
              "LOGO": base64.b64encode((ROOT / "verbhelm.png").read_bytes()).decode(),
              "LANG": html.escape(lang), "NONCE": nonce, "VERSION": __version__,
              "CSS": (ROOT / "studio.css").read_text(encoding="utf-8"),
              "JS": (ROOT / "studio.js").read_text(encoding="utf-8"),
              "CONFIG": json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")}
    for k, value in values.items():
        markup = markup.replace("{{" + k + "}}", value)
    return markup, nonce
