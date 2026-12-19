"""Small synchronous MCP stdio endpoint, no network listener."""
import json
import sys

from . import __version__
from .request import INTENTS
from .tools import refunds
from .tools.language import TAG_SCHEMA
from .tools.contract import INPUT_SCHEMA, loads

PROTOCOL = "2025-06-18"
BUDGET = {"type": "integer", "minimum": 1, "maximum": 60000}
TEXT = {"type": "string", "minLength": 1}
TOOLS = [
    {
        "name": "harness_resolve",
        "description": "Find a read-only harness using intent catalog.search or refund.draft and explicit constraints. Optional localized descriptions never set policy. Legacy goal templates are supported.",
        "inputSchema": {
            "type": "object", "additionalProperties": False,
            "oneOf": [{"required": ["intent"]},
                      {"required": ["goal"], "not": {"required": ["description"]}}],
            "properties": {
                "lang": TAG_SCHEMA,
                "intent": {"enum": list(INTENTS)},
                "description": {"type": "string", "maxLength": 1600},
                "goal": {**TEXT, "maxLength": 500}, "output": {"enum": ["tables/v1", refunds.OUTPUT]},
                "constraints": {"type": "object", "additionalProperties": False, "properties": {
                    "max_age_h": {"type": "integer", "minimum": 1, "maximum": 168},
                    "max_items": {"type": "integer", "minimum": 1, "maximum": 3},
                    "read_only": {"const": True}, "send": {"const": False}}},
                "available_ms": BUDGET, "mode": {"enum": ["reuse_only", "reuse_or_draft"]},
            },
        },
    },
    {
        "name": "harness_run",
        "description": "Run an approved catalog lookup or refund draft. Reuse request_key for retries.",
        "inputSchema": {
            "type": "object", "additionalProperties": False, "required": ["bundle_ref", "input"],
            "properties": {"bundle_ref": TEXT, "input": {"oneOf": [INPUT_SCHEMA, refunds.INPUT]}, "available_ms": BUDGET,
                           "request_key": {**TEXT, "maxLength": 128}},
        },
    },
    {
        "name": "harness_status",
        "description": "Read one job, or inspect acceptance evidence by reference and optional rule.",
        "inputSchema": {
            "type": "object", "additionalProperties": False,
            "properties": {"job_id": TEXT, "evidence_ref": TEXT,
                           "requirement_id": {"enum": ["R1", "R2", "R3", "R4", *refunds.RULES]}},
            "oneOf": [{"required": ["job_id"], "not": {"required": ["requirement_id"]}},
                      {"required": ["evidence_ref"], "not": {"required": ["job_id"]}}],
        },
    },
    {"name": "harness_resume", "description": "Answer the one outstanding policy question.",
     "inputSchema": {"type": "object", "additionalProperties": False, "required": ["ticket", "answer"],
                     "properties": {"ticket": TEXT, "answer": {"type": "object", "minProperties": 1,
                     "maxProperties": 1, "additionalProperties": False, "properties": {
                         "max_age_h": {"type": "integer", "minimum": 1, "maximum": 168},
                         "max_items": {"type": "integer", "minimum": 1, "maximum": 3},
                         "read_only": {"const": True}}}}}},
    {"name": "harness_cancel", "description": "Close a waiting clarification. Completed jobs stay unchanged.",
     "inputSchema": {"type": "object", "additionalProperties": False, "required": ["ticket"],
                     "properties": {"ticket": TEXT}}},
]


def error(code, message):
    return {"error": {"code": code, "message": message}}


TR_DESCRIPTIONS = {
    "harness_resume": "Bekleyen kural sorusunu yanıtla.",
    "harness_cancel": "Bekleyen soruyu iptal et. Tamamlanan işler korunur.",
    "harness_resolve": "KPI için catalog.search veya iade taslağı için refund.draft ve açık kısıtlarla eşleştir.",
    "harness_run": "Onaylı yerel katalog örneğini çalıştır. Tekrar için aynı request_key değerini kullan.",
    "harness_status": "Kayıtlı işi veya kural kimliğine göre kabul testi sonuçlarını getir.",
}


class Session:
    def __init__(self, service):
        self.service = service
        self.phase = "new"

    def handle(self, request):
        if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or not isinstance(
                request.get("method"), str):
            return {"jsonrpc": "2.0", "id": None, **error(-32600, "Invalid request")}
        method = request["method"]
        if "id" not in request:
            if method == "notifications/initialized" and self.phase == "starting":
                self.phase = "ready"
            return None
        if type(request["id"]) not in (int, str):
            return {"jsonrpc": "2.0", "id": None, **error(-32600, "Invalid id")}
        return {"jsonrpc": "2.0", "id": request["id"],
                **self.dispatch(method, request.get("params", {}))}

    def dispatch(self, method, params):
        if not isinstance(params, dict):
            return error(-32602, "Invalid params")
        if method == "ping":
            return {"result": {}}
        if method == "initialize" and self.phase == "new":
            if not (isinstance(params.get("protocolVersion"), str)
                    and isinstance(params.get("clientInfo"), dict)
                    and isinstance(params.get("capabilities"), dict)):
                return error(-32602, "Invalid initialization")
            self.phase = "starting"
            return {"result": {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}},
                               "serverInfo": {"name": "verbhelm", "version": __version__}}}
        if self.phase != "ready":
            return error(-32002, "Initialize first")
        if method == "tools/list":
            tools = TOOLS
            if self.service.lang == "tr":
                tools = [dict(t, description=TR_DESCRIPTIONS[t["name"]]) for t in TOOLS]
            return {"result": {"tools": tools}}
        if method != "tools/call":
            return error(-32601, "Method not found")
        name = params.get("name")
        args = params.get("arguments", {})
        if name not in [t["name"] for t in TOOLS] or not isinstance(args, dict):
            return error(-32602, "Invalid tool or arguments")
        result = self.service.call(name, args)
        return {"result": {"content": [{"type": "text", "text": json.dumps(result)}],
                           "structuredContent": result,
                           "isError": result["status"] in ("blocked", "retryable")}}


def serve(service):
    session = Session(service)
    stream = sys.stdin.buffer
    while True:
        line = stream.readline(65537)
        if not line:
            break
        try:
            if len(line) > 65536:
                while line and not line.endswith(b"\n"):
                    line = stream.readline(65537)
                raise ValueError("too long")
            result = session.handle(loads(line.decode("utf-8")))
        except (ValueError, RecursionError):
            result = {"jsonrpc": "2.0", "id": None, **error(-32700, "Parse error")}
        if result is not None:
            print(json.dumps(result, allow_nan=False), flush=True)
