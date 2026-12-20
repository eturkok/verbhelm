"""Small synchronous MCP stdio endpoint, no network listener."""
import json
import sys

from . import __version__
from .request import INTENTS
from .tools import refunds
from .tools.language import TAG_SCHEMA
from .tools.contract import INPUT_SCHEMA, loads

PROTOCOL = "2025-06-18"
MODERN = "2026-07-28"
LEGACY = ("2025-11-25", PROTOCOL, "2025-03-26", "2024-11-05")
PREFIX = "io.modelcontextprotocol/"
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
        meta = params.get("_meta", {})
        if not isinstance(meta, dict):
            return error(-32602, "Invalid metadata")
        modern = PREFIX + "protocolVersion" in meta
        info = {"name": "verbhelm", "version": __version__}
        guide = getattr(self.service, "instructions", "")
        if modern:
            version = meta[PREFIX + "protocolVersion"]
            if version != MODERN:
                return {"error": {"code": -32022, "message": "Unsupported protocol version",
                                  "data": {"supported": [MODERN, *LEGACY], "requested": version}}}
            if not all(isinstance(meta.get(PREFIX + k), dict) for k in ("clientInfo", "clientCapabilities")):
                return error(-32602, "Missing client metadata")
            if method == "server/discover":
                return {"result": {"resultType": "complete", "supportedVersions": [MODERN, *LEGACY],
                                   "_meta": {PREFIX + "serverInfo": info}, "capabilities": {"tools": {}},
                                   "instructions": guide}}
        extra = {"resultType": "complete", "_meta": {PREFIX + "serverInfo": info}} if modern else {}
        if method == "ping":
            return {"result": extra}
        if not modern and method == "initialize" and self.phase == "new":
            if not (isinstance(params.get("protocolVersion"), str)
                    and isinstance(params.get("clientInfo"), dict)
                    and isinstance(params.get("capabilities"), dict)):
                return error(-32602, "Invalid initialization")
            if hasattr(self.service, "sample_client") and "sampling" in params["capabilities"]:
                self.service.sample = self.service.sample_client
            self.phase = "starting"
            version = params["protocolVersion"]
            return {"result": {"protocolVersion": version if version in LEGACY else LEGACY[0],
                               "capabilities": {"tools": {}}, "serverInfo": info, "instructions": guide}}
        if not modern and self.phase != "ready":
            return error(-32002, "Initialize first")
        tools = getattr(self.service, "tools", TOOLS)
        if method == "tools/list":
            if tools is TOOLS and self.service.lang == "tr":
                tools = [dict(t, description=TR_DESCRIPTIONS[t["name"]]) for t in TOOLS]
            return {"result": {**extra, "tools": tools}}
        if method != "tools/call":
            return error(-32601, "Method not found")
        name = params.get("name")
        args = params.get("arguments", {})
        if name not in [t["name"] for t in tools] or not isinstance(args, dict):
            return error(-32602, "Invalid tool or arguments")
        result = self.service.call(name, args)
        return {"result": {**extra, "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                           "structuredContent": result,
                           "isError": result["status"] in ("blocked", "retryable", "failed")}}


def serve(service):
    session = Session(service)
    stream = sys.stdin.buffer

    def sample(prompt, context):
        import uuid
        ident = "sample-" + uuid.uuid4().hex
        print(json.dumps({"jsonrpc": "2.0", "id": ident, "method": "sampling/createMessage",
                          "params": {"messages": [{"role": "user", "content": {"type": "text",
                                     "text": json.dumps(context, ensure_ascii=False)}}],
                                     "systemPrompt": prompt, "includeContext": "none", "maxTokens": 4096}}),
              flush=True)
        for _ in range(32):
            line = stream.readline(262145)
            if not line or len(line) > 262144:
                break
            reply = loads(line.decode())
            if not isinstance(reply, dict):
                break
            if reply.get("method") == "ping":
                print(json.dumps(session.handle(reply)), flush=True)
                continue
            if reply.get("id") == ident and "method" not in reply:
                try:
                    return loads(reply["result"]["content"]["text"])
                except (TypeError, KeyError):
                    break
            if "id" in reply:
                print(json.dumps({"jsonrpc": "2.0", "id": reply["id"],
                                  **error(-32000, "Sampling in progress")}), flush=True)
        raise ValueError("SAMPLING_DENIED")

    if hasattr(service, "tools"):
        service.sample_client = sample
    limit = 262144 if hasattr(service, "tools") else 65536
    while True:
        line = stream.readline(limit + 1)
        if not line:
            break
        try:
            if len(line) > limit:
                while line and not line.endswith(b"\n"):
                    line = stream.readline(limit + 1)
                raise ValueError("too long")
            result = session.handle(loads(line.decode("utf-8")))
        except (ValueError, RecursionError):
            result = {"jsonrpc": "2.0", "id": None, **error(-32700, "Parse error")}
        if result is not None:
            print(json.dumps(result, allow_nan=False), flush=True)
