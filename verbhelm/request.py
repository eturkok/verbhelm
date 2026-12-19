"""A small, closed grammar. No unconstrained language or code generation."""
import re
from dataclasses import dataclass

from .tools import refunds
from .tools.contract import Policy, bounded, label
from .tools.language import GOAL, LANGUAGES, QUESTIONS

APPROVED = {"catalog@1": Policy(24, 3), "catalog@2": Policy(12, 3)}
OUTPUT = "tables/v1"
SHORT_GOALS = {s.casefold() for s in GOAL.values()}
TEMPLATES = (
    r"(?:bir kpi için )?en fazla (?P<count>[1-9][0-9]?) tablo öner[.] "
    r"yalnızca katalog (?:metadatasını|bilgisi(?:ni)?) kullan[.] (?:kaynak göster[.] )?"
    r"son (?P<age>[0-9]{1,3}) saatte doğrulanmış (?:kayıt|kaynak) yoksa tahmin yapma[.]?",
    r"son (?P<age>[0-9]{1,3}) saatte doğrulanmış en fazla (?P<count>[1-9][0-9]?) "
    r"tabloyu katalogdan kaynaklarıyla öner[.]?",
    r"suggest up to (?P<count>[1-9][0-9]?) sourced tables? verified in the last "
    r"(?P<age>[0-9]{1,3}) hours? using only the catalog[.]?",
)


class RequestProblem(ValueError):
    def __init__(self, code, **details):
        super().__init__(code)
        self.response = {"status": "blocked", "decision": "blocked", "reason": code, **details}


@dataclass(frozen=True)
class Request:
    goal: str
    policy: Policy
    budget: int
    mode: str
    source: str
    lang: str = "en"

    @property
    def reference(self):
        for ref, policy in APPROVED.items():
            if self.policy == policy:
                return ref
        return f"draft:catalog-{self.policy.max_age_h}h-{self.policy.max_items}"

    @property
    def approved(self):
        return self.reference in APPROVED


@dataclass(frozen=True)
class RefundRequest:
    goal: str
    budget: int
    lang: str
    reference = refunds.REF
    approved = True


def parse(body, lang="en"):
    if not isinstance(body, dict) or body.keys() - {"goal", "output", "constraints", "lang",
                                                   "available_ms", "mode"}:
        raise RequestProblem("INVALID_REQUEST")
    lang = body.get("lang", lang)
    if lang not in LANGUAGES:
        raise RequestProblem("UNSUPPORTED_LANGUAGE")
    budget = body.get("available_ms", 4000)
    if not bounded(budget, 1, 60000):
        raise RequestProblem("INVALID_BUDGET")
    mode = body.get("mode", "reuse_or_draft")
    if mode not in ("reuse_only", "reuse_or_draft"):
        raise RequestProblem("INVALID_MODE")
    goal = body.get("goal")
    if not label(goal, 500):
        raise RequestProblem("INVALID_GOAL")
    normalized = " ".join(goal.replace("İ", "i").casefold().split())
    values = body.get("constraints", {})
    if body.get("output") == refunds.OUTPUT or goal in refunds.GOALS.values():
        if body.get("output", refunds.OUTPUT) != refunds.OUTPUT:
            raise RequestProblem("UNSUPPORTED_OUTPUT")
        if goal not in refunds.GOALS.values():
            raise RequestProblem("UNSUPPORTED_GOAL")
        if not isinstance(values, dict) or values.keys() != refunds.POLICY.keys() or any(
                values[key] is not flag for key, flag in refunds.POLICY.items()):
            raise RequestProblem("DRAFT_ONLY_REQUIRED")
        return RefundRequest(goal, budget, lang)
    if body.get("output", OUTPUT) != OUTPUT:
        raise RequestProblem("UNSUPPORTED_OUTPUT")
    if not isinstance(values, dict) or values.keys() - QUESTIONS[lang].keys():
        raise RequestProblem("UNSUPPORTED_CONSTRAINT")
    if "read_only" in values and values["read_only"] is not True:
        raise RequestProblem("READ_ONLY_REQUIRED")
    for key, high in (("max_age_h", 168), ("max_items", 3)):
        if key in values and not bounded(values[key], 1, high):
            raise RequestProblem("LIMIT_OUT_OF_RANGE", field=key)
    source = "constraints"
    if normalized not in SHORT_GOALS:
        for template in TEMPLATES:
            match = re.fullmatch(template, normalized)
            if match:
                break
        else:
            raise RequestProblem("UNSUPPORTED_GOAL")
        derived = {"max_age_h": int(match["age"]), "max_items": int(match["count"]),
                   "read_only": True}
        if any(derived[k] != v for k, v in values.items()):
            raise RequestProblem("CONFLICTING_RULES")
        values, source = derived, "goal"

    for key, question in QUESTIONS[lang].items():
        if key not in values:
            details = {}
            if key == "max_age_h":
                details["counterexample"] = {"table": "channel_sales", "age_h": 18,
                                             "12h": "excluded", "24h": "eligible"}
            raise RequestProblem("MISSING_CONSTRAINT", decision="ask", status="needs_input",
                                 field=key, question=question, next_action="harness_resolve",
                                 **details)
    try:
        policy = Policy(**values)
    except ValueError as exc:
        raise RequestProblem(str(exc)) from exc
    req = Request(goal, policy, budget, mode, source, lang)
    return req
