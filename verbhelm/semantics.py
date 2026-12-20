"""Bounded, source-derived final answers. Never use a model score as proof of facts."""
import json
import re
import unicodedata
from collections import Counter

from .tools.contract import loads
from .workspace import digest, require


NUMBERS = dict(zip("one two three four five six seven eight nine ten eleven twelve".split(), range(1, 13)))
NUMBERS.update(zip("bir iki üç dört beş altı yedi sekiz dokuz on".split(), range(1, 11)))


def infer(goal, operation):
    """Recognize narrowly scoped requests. Explicit contracts work in every language."""
    normalized = unicodedata.normalize("NFKC", goal).casefold().replace("\u0307", "")
    words = re.findall(r"[^\W_]+", normalized)
    if operation == "csv" and ({"missing", "eksik", "boş"} & set(words)):
        vocabulary = set(("report profile identify find count show list give me the number of all by for in per "
                          "how many does have are there each column columns inventory data file csv values cells missing counts blanks "
                          "tablodaki her sütun sütunda sütuna sütunlara göre bazında eksik boş veri verileri "
                          "değer değerleri hücre hücreleri sayısını sayılarını raporla listele say bul belirle "
                          "göster dosyasındaki dosyada kaç tane var").split())
        if set(words) <= vocabulary:
            return {"kind": "csv_missing"}
    if operation not in (None, "text") or not re.search(r"\b(summari[sz]\w*|summary|özet\w*)\b", normalized):
        return None
    if re.search(r"\b(?:at most|at least|up to|en az|en fazla|without|no|avoid|not|instead|olmadan)\b", normalized):
        return None
    match = re.search(r"\b(\w+)[ -]+(?:short |brief |concise |kısa )?(?:bullets?\b|madde\w*)", normalized)
    if match:
        value = match[1]
        count = int(value) if value.isdecimal() else NUMBERS.get(value)
        if count is not None:
            require(1 <= count <= 12, "UNSUPPORTED_BULLET_COUNT")
            return {"kind": "extractive_bullets", "count": count}
    return None


def check_summary(goal, data, answer):
    """Reject a whole-source echo even for free-form summary tasks without a bullet count."""
    if not re.search(r"\b(summari[sz]\w*|summary|özet\w*)\b", goal.casefold()):
        return
    def tokens(s):
        return re.findall(r"\w+", unicodedata.normalize("NFKC", s).casefold())
    original = tokens(data)
    require(not original or tokens(answer) != original, "SUMMARY_COPIED_INPUT")


def contract(plan):
    """Resolve at runtime as well, so existing signed agent archives need no rewriting."""
    design = plan["design"]
    steps = design["steps"]
    final = next(s for s in steps if s["id"] == plan["levels"][-1][0])
    sources = [s for s in steps if "source" in s]
    operation = sources[0]["operation"] if len(sources) == 1 else None
    spec = design.get("output_contract")
    if not spec and (len(sources) > 1 or "source" in final or final["evidence"] != "text" or final["tools"]):
        return None
    inferred = infer(design["goal"], operation)
    if not spec:
        spec = inferred
    if not spec:
        return None
    require(not inferred or spec == inferred, "OUTPUT_CONTRACT_CONFLICT")
    require("source" not in final and final["evidence"] == "text" and not final["tools"]
            and len(sources) <= 1, "OUTPUT_CONTRACT_SCOPE")
    if spec["kind"] == "csv_missing":
        require(operation == "csv" and "count" not in spec, "CSV_SOURCE_REQUIRED")
    else:
        require(operation in (None, "text") and "count" in spec, "BULLET_CONTRACT_INVALID")
    if sources:
        return dict(spec, source=sources[0]["source"], step=sources[0]["id"])
    return dict(spec)


def guidance(spec):
    if spec["kind"] == "csv_missing":
        return ('Submit only serialized JSON with "source" and "missing". Copy the observed path and '
                'the entire column to integer mapping, including zeroes. No additional text.')
    return (f"Submit exactly {spec['count']} distinct lines starting with '- ', each an intact sentence "
            "from the input. Select fewer sentences than the full text. "
            + ("Append a blank line and the exact source path." if "source" in spec else
               "Resubmit the original input with the final advance."))


def csv_answer(spec, data):
    return json.dumps({"source": spec["source"], "missing": data["missing"]}, ensure_ascii=False, sort_keys=True)


def check_counts(counts, expected):
    require(isinstance(counts, dict) and counts.keys() == expected.keys()
            and all(type(n) is int and n == expected[k] for k, n in counts.items()), "COLUMN_FACT_MISMATCH")


def sentences(text):
    """Keep whole statements, including qualifications, signs, numbers and negations."""
    require(isinstance(text, str) and text.strip(), "SUMMARY_INPUT_REQUIRED")
    parts = re.split(r"\n+|(?<=[.!?])\s+|(?<=[。！？])\s*", text)
    items, seen = [], set()
    for part in parts:
        value = part.strip()
        key = " ".join(value.casefold().split())
        if key not in seen and any(char.isalnum() for char in value):
            items.append(value)
            seen.add(key)
    require(len(items) <= 1024, "SUMMARY_INPUT_LIMIT")
    return items


def candidates(spec, data, goal):
    """Rank complete statements for selection, with deterministic tie-breaking."""
    items = sentences(data.get("text"))
    require(len(items) > spec["count"], "SUMMARY_NOT_SHORTER")
    def terms(s):
        return set(re.findall(r"\w{4,}", s.casefold()))

    query = terms(goal)
    frequencies = Counter(t for item in items for t in terms(item))

    def weight(item):
        words = terms(item)
        overlap = len(query & words)
        common = sum(min(3, frequencies[t]-1) for t in words)
        return 5 * overlap + min(2, common) + 3 * bool(re.search(r"\d", item)) + min(1, len(item)/100)
    ranked = sorted(range(len(items)), key=lambda i: -weight(items[i]))
    return {str(i+1): items[i] for i in ranked[:48]}


def bullets(spec, choices, selected):
    require(isinstance(selected, list) and len(selected) == spec["count"] and
            all(type(i) is int and str(i) in choices for i in selected)
            and len(set(selected)) == len(selected), "INVALID_SENTENCE_SELECTION")
    body = "\n".join("- " + choices[str(i)] for i in sorted(selected))
    return body + ("\n\n" + spec["source"] if "source" in spec else "")


def check_answer(spec, data, answer):
    """Shared by model execution, direct host submission and regression checks."""
    if spec["kind"] == "csv_missing":
        try:
            payload = loads(answer)
        except (ValueError, RecursionError):
            raise ValueError("COLUMN_REPORT_REQUIRED") from None
        require(isinstance(payload, dict) and set(payload) == {"source", "missing"} and
                payload["source"] == spec["source"], "COLUMN_REPORT_REQUIRED")
        check_counts(payload["missing"], data["missing"])
        return {"kind": "csv_missing", "columns": len(data["missing"])}
    if "source" in spec:
        suffix = "\n\n" + spec["source"]
        require(answer.endswith(suffix), "SUMMARY_SOURCE_REQUIRED")
        answer = answer[:-len(suffix)]
    lines = answer.split("\n")
    require(len(lines) == spec["count"] and all(s.startswith("- ") for s in lines), "BULLET_FORMAT")
    chosen = [line[2:] for line in lines]
    items = sentences(data.get("text"))
    require(len(set(chosen)) == len(chosen), "DUPLICATE_BULLET")
    require(all(item in items for item in chosen), "UNSUPPORTED_BULLET")
    require(len(chosen) < len(items), "SUMMARY_NOT_SHORTER")
    require(chosen == sorted(chosen, key=items.index), "BULLET_ORDER")
    return {"kind": "extractive_bullets", "count": len(chosen), "candidates": len(items)}


def checked_data(ws, spec, steps, state, raw):
    if "source" not in spec:
        require(raw and state.get("input_sha256") == digest(raw.encode()), "SUMMARY_INPUT_MISMATCH")
        return {"text": raw}
    from .adapters import observe
    key = spec["step"]
    observation = observe(ws, steps[key])
    previous = state["proof"].get(key, {}).get("observation")
    require(previous and all(previous.get(k) == observation[k] for k in ("source", "sha256", "result_sha256")),
            "SOURCE_PROOF_MISMATCH")
    return observation["result"]
