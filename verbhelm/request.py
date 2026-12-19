"""Locale-independent task IDs and a backwards-compatible shorthand grammar."""
import re
from dataclasses import dataclass

from .tools import refunds
from .tools.contract import Policy, bounded, label
from .tools.language import GOAL, QUESTIONS, display_language

CATALOG = "catalog.search"
REFUND = "refund.draft"
INTENTS = (CATALOG, REFUND)
CATALOG_FIELDS = ("max_age_h", "max_items", "read_only")


def targets_refund(body):
    return (body.get("intent") == REFUND or body.get("output") == refunds.OUTPUT
            or body.get("goal") in refunds.GOALS.values())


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
    if not isinstance(body, dict) or body.keys() - {"intent", "description", "goal", "output", "constraints", "lang",
                                                   "available_ms", "mode"}:
        raise RequestProblem("INVALID_REQUEST")
    try:
        lang = display_language(body.get("lang", lang))
    except ValueError as exc:
        raise RequestProblem("INVALID_LANGUAGE_TAG") from exc
    if "intent" in body:
        if body["intent"] not in INTENTS:
            raise RequestProblem("UNSUPPORTED_INTENT")
        if "goal" in body:
            raise RequestProblem("AMBIGUOUS_INTENT")
        # A localized description is never used as policy, code or a prompt.
        note = body.get("description", "")
        if (not isinstance(note, str) or len(note) > 1600 or "\x00" in note
                or any(0xD800 <= ord(ch) <= 0xDFFF for ch in note)):
            raise RequestProblem("INVALID_DESCRIPTION")
        goal = body["intent"]
    else:
        if "description" in body:
            raise RequestProblem("INTENT_REQUIRED")
        goal = body.get("goal")
    budget = body.get("available_ms", 4000)
    if not bounded(budget, 1, 60000):
        raise RequestProblem("INVALID_BUDGET")
    mode = body.get("mode", "reuse_or_draft")
    if mode not in ("reuse_only", "reuse_or_draft"):
        raise RequestProblem("INVALID_MODE")
    if not label(goal, 500):
        raise RequestProblem("INVALID_GOAL")
    normalized = " ".join(goal.replace("İ", "i").casefold().split())
    values = body.get("constraints", {})
    if targets_refund(body):
        if body.get("intent", REFUND) != REFUND or body.get("output", refunds.OUTPUT) != refunds.OUTPUT:
            raise RequestProblem("UNSUPPORTED_OUTPUT")
        if "intent" not in body and goal not in refunds.GOALS.values():
            raise RequestProblem("UNSUPPORTED_GOAL")
        if not isinstance(values, dict) or values.keys() != refunds.POLICY.keys() or any(
                values[key] is not flag for key, flag in refunds.POLICY.items()):
            raise RequestProblem("DRAFT_ONLY_REQUIRED")
        return RefundRequest(goal, budget, lang)
    if body.get("output", OUTPUT) != OUTPUT:
        raise RequestProblem("UNSUPPORTED_OUTPUT")
    if not isinstance(values, dict) or values.keys() - set(CATALOG_FIELDS):
        raise RequestProblem("UNSUPPORTED_CONSTRAINT")
    if "read_only" in values and values["read_only"] is not True:
        raise RequestProblem("READ_ONLY_REQUIRED")
    for key, high in (("max_age_h", 168), ("max_items", 3)):
        if key in values and not bounded(values[key], 1, high):
            raise RequestProblem("LIMIT_OUT_OF_RANGE", field=key)
    source = "constraints"
    if "intent" not in body and normalized not in SHORT_GOALS:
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

    for key in CATALOG_FIELDS:
        if key not in values:
            question = QUESTIONS[lang][key]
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
