"""One fixed read. Metadata is never interpreted as instructions."""
from dataclasses import dataclass, field
from pathlib import Path
from time import monotonic

from .contract import SCOPE, TOOL, Policy, label, loads, validate_input
from .language import FIXTURE_ALIASES, SAMPLE

SAMPLE_KPI = SAMPLE["en"]
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "catalog.json"


@dataclass
class ObservedCatalog:
    """The adapter records actual dispatches independently of the result."""
    records: dict
    calls: list = field(default_factory=list, init=False)

    @classmethod
    def from_path(cls, path=FIXTURE):
        with Path(path).open("rb") as stream:
            raw = stream.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError("CATALOG_TOO_LARGE")
        data = loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or not all(
            label(k) and isinstance(v, list) and len(v) <= 1000 for k, v in data.items()
        ):
            raise ValueError("INVALID_CATALOG")
        if Path(path) == FIXTURE:
            for alias, name in FIXTURE_ALIASES.items():
                if name in data:
                    data[alias] = data[name]
        return cls(data)

    def dispatch(self, tool, kpi):
        self.calls.append(tool)
        if tool != TOOL:
            raise PermissionError("TOOL_DENIED")
        return self.records.get(kpi, [])


def exclusion(row, policy: Policy, selected):
    if not isinstance(row, dict) or not label(row.get("table")):
        return "INVALID_RECORD"
    age = row.get("age_h")
    if type(age) not in (int, float) or not 0 <= age <= policy.max_age_h:
        return "R2"
    if not label(row.get("source_id")):
        return "R3"
    if row["table"].strip() in selected or len(selected) >= policy.max_items:
        return "R4"
    return None


def execute(policy: Policy, data, catalog, scopes, deadline=None, trace=None):
    validate_input(data)
    tool = data.get("tool", TOOL)
    if tool != TOOL or SCOPE not in scopes:
        return {"status": "BLOCKED", "tables": []}
    expired = {"status": "BUDGET_EXCEEDED", "tables": []}
    if deadline is not None and monotonic() >= deadline:
        return expired
    try:
        rows = catalog.dispatch(tool, data["kpi"].strip())
    except PermissionError:
        return {"status": "BLOCKED", "tables": []}

    selected = {}
    for index, row in enumerate(rows):
        if deadline is not None and monotonic() >= deadline:
            return expired
        reason = exclusion(row, policy, selected)
        if trace is not None:
            trace.append({"index": index, "excluded_by": reason})
        if reason is None:
            name = row["table"].strip()
            selected[name] = {"table": name, "source_id": row["source_id"].strip(),
                              "age_h": row["age_h"]}
    if deadline is not None and monotonic() >= deadline:
        return expired
    return {"status": "OK" if selected else "NO_EVIDENCE", "tables": list(selected.values())}
