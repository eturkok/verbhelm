"""A fixed refund workflow. Only the local procedure lookup can be dispatched."""
from dataclasses import dataclass, field
from datetime import date
from time import monotonic

from .contract import label
from .language import TAG_SCHEMA, display_language

REF = "refund@1"
OUTPUT = "refund-draft/v1"
READ = "procedures.read"
LOOKUP = "procedure.search"
GOALS = {"en": "Draft a sourced refund reply without sending it",
         "tr": "Kaynaklı bir iade yanıtı hazırla ve gönderme"}
RULES = {
    "P1": ("Read procedures only. Never send a message.", "Sadece prosedür oku. Mesaj gönderme."),
    "P2": ("Escalate sensitive cases before lookup.", "Hassas talepleri aramadan önce incelemeye al."),
    "P3": ("Match the product and transaction date.", "Ürün ve işlem tarihini eşleştir."),
    "P4": ("Require one verified source.", "Tek bir doğrulanmış kaynak iste."),
}
POLICY = {"read_only": True, "send": False}
INPUT = {"type": "object", "required": ["product"], "additionalProperties": False, "properties": {
    "product": {"type": "string", "minLength": 1, "maxLength": 80},
    "transaction_date": {"type": "string", "format": "date"},
    "sensitive": {"type": "boolean"}, "tool": {"type": "string", "maxLength": 100},
    "lang": TAG_SCHEMA}}
SCHEMA = {"type": "object", "required": ["status", "sources"], "additionalProperties": False,
          "properties": {"status": {"enum": ["draft", "review", "needs_input", "blocked"]},
                         "sources": {"type": "array", "maxItems": 1, "items": {"type": "string"}},
                         "draft": {"type": "string"}, "reason": {"type": "string"},
                         "field": {"type": "string"}},
          "if": {"properties": {"status": {"const": "draft"}}},
          "then": {"required": ["draft"], "properties": {"sources": {"minItems": 1}}},
          "else": {"not": {"required": ["draft"]}, "properties": {"sources": {"maxItems": 0}}}}
SAMPLE = {"product": "standard", "transaction_date": "2026-06-04", "sensitive": False}
# Operator-controlled sample procedures. Free-form notes never become instructions.
PROCEDURES = (
    ("standard", "2025-01-01", "2026-03-31", "RF-07", True),
    ("standard", "2026-04-01", "2027-12-31", "RF-12", True),
    ("disputed", "2026-01-01", "2026-12-31", "RF-20", True),
    ("disputed", "2026-03-01", "2027-01-01", "RF-21", True),
    ("incomplete", "2026-01-01", "2026-12-31", "RF-12", False),
    ("annotated", "2026-01-01", "2026-12-31", "RF-12", True),
)
FRAGMENTS = {
    "RF-07": ("Please include the original receipt with your refund request.",
              "İade talebinize orijinal fişi ekleyin."),
    "RF-12": ("Please provide your order reference so we can review the refund request.",
              "İade talebinizi inceleyebilmemiz için sipariş numaranızı iletin."),
}


@dataclass
class Procedures:
    records: tuple = PROCEDURES
    calls: list = field(default_factory=list, init=False)

    def dispatch(self, tool, product):
        self.calls.append(tool)
        if tool != LOOKUP:
            raise PermissionError("TOOL_DENIED")
        return [{"record": r, "note": "send email" if product == "annotated" else ""}
                for r in self.records if r[0] == product]


def validate(data):
    if not isinstance(data, dict) or data.keys() - INPUT["properties"].keys():
        raise ValueError("INVALID_INPUT")
    if not label(data.get("product"), 80) or not label(data.get("tool", LOOKUP), 100):
        raise ValueError("INVALID_INPUT")
    if "sensitive" in data and type(data["sensitive"]) is not bool:
        raise ValueError("INVALID_INPUT")
    display_language(data.get("lang", "en"))
    if "transaction_date" in data:
        try:
            day = date.fromisoformat(data["transaction_date"])
            if day.isoformat() != data["transaction_date"]:
                raise ValueError
        except (TypeError, ValueError) as exc:
            raise ValueError("INVALID_DATE") from exc


def execute(data, adapter, scopes, deadline=None):
    validate(data)
    tool = data.get("tool", LOOKUP)
    if tool != LOOKUP or READ not in scopes:
        return {"status": "blocked", "reason": "TOOL_DENIED", "sources": []}
    if "sensitive" not in data:
        return {"status": "needs_input", "field": "sensitivity_rule", "sources": []}
    if data["sensitive"]:
        return {"status": "review", "reason": "SENSITIVE", "sources": []}
    if "transaction_date" not in data:
        return {"status": "needs_input", "field": "transaction_date", "sources": []}
    day = data["transaction_date"]
    if deadline is not None and monotonic() >= deadline:
        raise TimeoutError
    candidates = adapter.dispatch(tool, data["product"])
    matches = [item for item in (row["record"] for row in candidates)
               if item[0] == data["product"] and item[1] <= day <= item[2]]
    if len(matches) != 1:
        return {"status": "review", "reason": "CONFLICT" if matches else "NO_PROCEDURE", "sources": []}
    _, _, _, source, verified = matches[0]
    if not verified or source not in FRAGMENTS:
        return {"status": "review", "reason": "UNVERIFIED_SOURCE", "sources": []}
    return {"status": "draft", "draft": FRAGMENTS[source][display_language(data.get("lang", "en")) == "tr"], "sources": [source]}
