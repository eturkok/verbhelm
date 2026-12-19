"""Optional server-side integrations. No destination comes from a task."""
import hashlib
import http.client
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from secrets import compare_digest
from urllib.parse import urlsplit

from .request import CATALOG, REFUND, parse
from .service import Principal
from .tools import refunds
from .tools.catalog import ObservedCatalog
from .tools.contract import label, loads
from .tools.language import display_language

SCOPES = {"catalog.read", "procedures.read", "harness.design", "harness.review", "audit.read", "model.propose"}
IDENTIFIER = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}")


def identities(path):
    data = loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError("INVALID_IDENTITIES")
    known = {}
    for key in data:
        if (not isinstance(key, dict) or set(key) != {"tenant", "subject", "sha256", "scopes", "expires_at"}
                or not all(isinstance(key[k], str) and IDENTIFIER.fullmatch(key[k]) for k in ("tenant", "subject"))
                or not isinstance(key["sha256"], str) or not re.fullmatch("[a-f0-9]{64}", key["sha256"])
                or key["sha256"] in known or type(key["expires_at"]) is not int
                or not isinstance(key["scopes"], list)
                or any(not isinstance(s, str) or s not in SCOPES for s in key["scopes"])):
            raise ValueError("INVALID_IDENTITIES")
        known[key["sha256"]] = (key["expires_at"], Principal(
            key["tenant"], key["subject"], frozenset(key["scopes"])))
    return known


def authenticate(path, header):
    if not header.startswith("Bearer ") or not 32 <= len(header[7:]) <= 512:
        return None
    fingerprint = hashlib.sha256(header[7:].encode()).hexdigest()
    for checksum, (expiry, principal) in identities(path).items():
        if compare_digest(checksum, fingerprint) and expiry > time.time():
            return principal
    return None


def snapshot(directory, tenant):
    """Keep raw snapshot timestamps immutable. Compute ages at dispatch, even on a warm server."""
    if not IDENTIFIER.fullmatch(tenant):
        raise ValueError("INVALID_TENANT")
    path = Path(directory).resolve() / (tenant + ".json")
    if path.is_symlink():
        raise ValueError("INVALID_SNAPSHOT")
    with path.open("rb") as stream:
        data = stream.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("SNAPSHOT_TOO_LARGE")
    document = loads(data.decode())
    if (not isinstance(document, dict) or set(document) != {"version", "records"}
            or document["version"] != "catalog.snapshot/v1" or not isinstance(document["records"], dict)):
        raise ValueError("INCOMPATIBLE_SNAPSHOT")
    mapped = {}
    for kpi, rows in document["records"].items():
        if not label(kpi) or not isinstance(rows, list) or len(rows) > 1000:
            raise ValueError("INVALID_SNAPSHOT")
        mapped[kpi] = []
        for row in rows:
            if (not isinstance(row, dict) or set(row) != {"table", "source_id", "verified_at"}
                    or not label(row["table"]) or not label(row["verified_at"], 50)
                    or (row["source_id"] is not None and not label(row["source_id"]))):
                raise ValueError("INCOMPATIBLE_SNAPSHOT")
            stamp = datetime.fromisoformat(row["verified_at"].replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                raise ValueError("MISSING_TIMEZONE")
            mapped[kpi].append((row["table"], row["source_id"], stamp))

    def factory():
        now = datetime.now(timezone.utc)
        return ObservedCatalog({key: [{"table": table, "source_id": source,
                                       "age_h": (now - stamp).total_seconds() / 3600}
                                      for table, source, stamp in rows]
                                for key, rows in mapped.items()})

    return factory, hashlib.sha256(data).hexdigest()


def proposal(prompt, lang="en"):
    """One structured inference. Only a manually reviewed proposal can leave this step."""
    lang = display_language(lang)
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 1600 or any(
            not c.isprintable() and c not in "\r\n\t" for c in prompt):
        raise ValueError("INVALID_INPUT")
    url = urlsplit(os.getenv("VERBHELM_MODEL_URL", ""))
    model = os.getenv("VERBHELM_MODEL")
    if (url.scheme != "https" or not url.hostname or url.username or url.password or url.query
            or url.fragment or not model or not url.path.endswith("/chat/completions")):
        raise ValueError("MODEL_DISABLED")
    system = (
        'Interpret the task in the language it is written in, independent of the UI locale. '
        'Return only JSON. For read-only table discovery return {"domain":"catalog",'
        '"max_age_h":integer,"max_items":integer}. Use null for a missing number. '
        'For an unsent refund draft return {"domain":"refund"}. '
        'For all other tasks including writes, sending and SQL return {"domain":"unsupported"}. '
        'Never assume a missing limit, tool, or permission.')
    payload = json.dumps({"model": model, "temperature": 0, "max_tokens": 128,
                          "response_format": {"type": "json_object"},
                          "messages": [{"role": "system", "content": system},
                                       {"role": "user", "content": prompt}]})
    headers = {"Content-Type": "application/json"}
    if os.getenv("VERBHELM_MODEL_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["VERBHELM_MODEL_TOKEN"]
    client = http.client.HTTPSConnection(url.hostname, url.port, timeout=8)
    try:
        client.request("POST", url.path, body=payload, headers=headers)
        response = client.getresponse()
        raw = response.read(32769)
        if response.status != 200 or len(raw) > 32768:
            raise ValueError("MODEL_UNAVAILABLE")
        message = loads(raw)["choices"][0]["message"]
        if message.get("tool_calls") or message.get("function_call"):
            raise ValueError("UNSUPPORTED_MODEL_ACTION")
        parsed = loads(message["content"])
    except (OSError, http.client.HTTPException, TypeError, ValueError, IndexError,
            KeyError, AttributeError, RecursionError) as exc:
        raise ValueError("INVALID_MODEL_RESPONSE") from exc
    finally:
        client.close()
    if parsed == {"domain": "refund"}:
        candidate = {"intent": REFUND, "output": refunds.OUTPUT, "constraints": refunds.POLICY}
    elif isinstance(parsed, dict) and set(parsed) == {"domain", "max_age_h", "max_items"} and parsed["domain"] == "catalog":
        candidate = {"intent": CATALOG, "constraints": {"read_only": True, **{
            k: parsed[k] for k in ("max_age_h", "max_items") if parsed[k] is not None}}}
    else:
        raise ValueError("UNSUPPORTED_GOAL")
    candidate["lang"] = lang
    parse(candidate)
    return {"status": "proposed", "request": candidate, "next_action": "human_review"}
