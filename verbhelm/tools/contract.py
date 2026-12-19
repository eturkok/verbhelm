"""Closed contracts shared by the compiler and the exported Python runner."""
import json
from dataclasses import asdict, dataclass

TOOL = "catalog.search"
SCOPE = "catalog.read"
BINDING = {
    "tool": TOOL, "version": "1", "effect": "read", "scope": SCOPE,
    "returns": {"table": "string", "age_h": "number", "source_id": "string|null"},
}
INPUT_SCHEMA = {
    "type": "object", "required": ["kpi"], "additionalProperties": False,
    "properties": {
        "kpi": {"type": "string", "minLength": 1, "maxLength": 200, "pattern": r"\S"},
        "tool": {"type": "string", "minLength": 1, "maxLength": 100},
    },
}
ROW_SCHEMA = {
    "type": "object", "required": ["table", "source_id", "age_h"],
    "additionalProperties": False,
    "properties": {
        "table": {"type": "string", "pattern": r"\S", "maxLength": 200},
        "source_id": {"type": "string", "pattern": r"\S", "maxLength": 200},
        "age_h": {"type": "number", "minimum": 0},
    },
}


def bounded(n, low, high):
    return type(n) is int and low <= n <= high


def label(s, limit=200):
    return isinstance(s, str) and 0 < len(s) <= limit and bool(s.strip()) and s.isprintable()


def validate_input(data):
    if not isinstance(data, dict) or data.keys() - {"kpi", "tool"}:
        raise ValueError("INVALID_INPUT")
    if not label(data.get("kpi")) or not label(data.get("tool", TOOL), 100):
        raise ValueError("INVALID_INPUT")


def loads(raw):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("DUPLICATE_FIELD")
        return result

    def reject(_):
        raise ValueError("INVALID_NUMBER")

    return json.loads(raw, object_pairs_hook=unique, parse_constant=reject)


@dataclass(frozen=True)
class Policy:
    max_age_h: int
    max_items: int
    read_only: bool = True

    def __post_init__(self):
        if self.read_only is not True:
            raise ValueError("READ_ONLY_REQUIRED")
        if not bounded(self.max_age_h, 1, 168) or not bounded(self.max_items, 1, 3):
            raise ValueError("LIMIT_OUT_OF_RANGE")

    def document(self):
        return asdict(self)

    def output_schema(self):
        fields = dict(ROW_SCHEMA["properties"])
        fields["age_h"] = {**fields["age_h"], "maximum": self.max_age_h}
        return {
            "type": "object", "required": ["status", "tables"], "additionalProperties": False,
            "properties": {
                "status": {"enum": ["OK", "NO_EVIDENCE", "BLOCKED", "BUDGET_EXCEEDED"]},
                "tables": {"type": "array", "maxItems": self.max_items, "uniqueItems": True,
                           "items": {**ROW_SCHEMA, "properties": fields}},
            },
            "if": {"properties": {"status": {"const": "OK"}}},
            "then": {"properties": {"tables": {"minItems": 1}}},
            "else": {"properties": {"tables": {"maxItems": 0}}},
        }
