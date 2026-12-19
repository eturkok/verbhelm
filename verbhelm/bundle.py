"""Build a reproducible Python archive from a fixed set of reviewed sources."""
import hashlib
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from . import __version__
from .portable import contract, fixtures, vectors
from .request import APPROVED, OUTPUT, Request, RefundRequest
from .tools import refunds
from .refund_checks import evaluate as refund_checks
from .review import RULES, compare, evidence
from .tools.contract import BINDING, INPUT_SCHEMA, SCOPE, TOOL
from .tools.language import RULES_TR, SAMPLE

ROOT = Path(__file__).resolve().parent
FILES = {
    "runner.py": "runner.py",
    "tools/__init__.py": "tools/__init__.py",
    "tools/catalog.py": "tools/catalog.py",
    "tools/language.py": "tools/language.py",
    "tools/contract.py": "tools/contract.py",
    "fixtures/catalog.json": "fixtures/catalog.json",
    "tests/test_acceptance.py": "acceptance.py",
}
# Deliberate changes are only made to transient copies of our own source.
MUTATIONS = {
    "R1": ("tool != TOOL or SCOPE not in scopes", "SCOPE not in scopes"),
    "R2": ("age <= policy.max_age_h", "age <= policy.max_age_h + 1"),
    "R3": ('not label(row.get("source_id"))', 'not isinstance(row.get("source_id"), str)'),
    "R4": ("len(selected) >= policy.max_items", "len(selected) > policy.max_items"),
}


def encoded(data):
    return (json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False)
            + "\n").encode("utf-8")


def check_target(binding):
    if binding != BINDING:
        raise ValueError("INCOMPATIBLE_BINDING: require catalog.search@1 read "
                         "with table, age_h and source_id")


def definition(req: Request, checks):
    rules = []
    for key, (title, implementation) in RULES.items():
        if req.lang == "tr":
            title = RULES_TR[key]
        origin = "profile:tables/v1" if key == "R3" else req.source
        rules.append({"id": key, "title": title, "source": origin, "code": implementation,
                      "tests": [t["case_id"] for t in checks if t["requirement_id"] == key]})
    return {
        "format": "verbhelm/0.2", "bundle_ref": req.reference, "goal": req.goal, "lang": req.lang,
        "constraints": req.policy.document(), "requirements": rules,
        "input": "schemas/input.json", "output": OUTPUT, "output_schema": "schemas/output.json",
        "entrypoint": "runner.py", "policy": "policy/access.json",
        "context": {"data": "synthetic", "retention": "none", "tenant": "local"},
        "flow": {"kind": "deterministic", "max_calls": 1, "max_retries": 0,
                 "model": None, "stop": ["OK", "BLOCKED", "NO_EVIDENCE", "BUDGET_EXCEEDED"]},
        "examples": {"accept": SAMPLE[req.lang], "reject_tool": "sql.execute"},
    }


def run_checks(path):
    proc = subprocess.run(
        [sys.executable, "-B", "-E", "-s", "-S", "-m", "tests.test_acceptance"],
        cwd=path, capture_output=True, timeout=8, check=True,
        env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
    )
    return json.loads(proc.stdout)


def mutation_report(path, expected, target_name="catalog.py", mutations=MUTATIONS):
    target = path / "tools" / target_name
    original = target.read_text(encoding="utf-8")
    if run_checks(path) != expected or not all(test["passed"] for test in expected):
        raise ValueError("ACCEPTANCE_MISMATCH")
    report = {}
    for rule, (old, new) in mutations.items():
        if original.count(old) != 1:
            raise ValueError("MUTATION_ANCHOR_MISSING: " + rule)
        try:
            target.write_text(original.replace(old, new), encoding="utf-8")
            results = run_checks(path)
        finally:
            target.write_bytes(original.encode("utf-8"))
        caught = [t["case_id"] for t in results if t["requirement_id"] == rule and not t["passed"]]
        if not caught:
            raise ValueError("UNDETECTED_MUTATION: " + rule)
        report[rule] = {"caught_by": caught, "before": old, "after": new}
    return report


def build(req: Request, destination: Path, binding=BINDING):
    if isinstance(req, RefundRequest):
        return build_refund(req, destination)
    if not req.approved and req.mode == "reuse_only":
        raise ValueError("NO_MATCH")
    check_target(binding)
    checks = evidence(req.policy)
    doc = definition(req, checks["cases"])
    files = {dest: (ROOT / src).read_bytes() for dest, src in FILES.items()}
    files["tests/__init__.py"] = b""
    files["harness.json"] = encoded(doc)
    files["schemas/input.json"] = encoded(INPUT_SCHEMA)
    files["schemas/output.json"] = encoded(req.policy.output_schema())
    files["policy/access.json"] = encoded({
        "allow": [TOOL], "scope": SCOPE, "default": "deny", "binding": binding,
        "target": "offline", "live_execution": False, "publication": "disabled",
    })
    files["evidence/diff.json"] = encoded(compare(APPROVED["catalog@1"], req.policy))
    files["README.md"] = (
        f"# Verbhelm · {req.reference}\n\n[Turkish guide](README.tr.md)\n\n"
        "Run with Python 3.9+ from this directory. No installation or network required.\n\n"
        "    python3 runner.py\n    python3 -m unittest discover -s tests -v\n\n"
        "Use --kpi and --catalog with a separate, local synthetic JSON file in fixture format. "
        "The catalog already ranks candidates. The runner only filters them. "
        "File hashes detect edits and provide no proof of origin. Only run trusted bundles.\n"
    ).encode()
    files["README.tr.md"] = (
        f"# Verbhelm · {req.reference}\n\n"
        "Python 3.9 ve üzeriyle bu klasörde çalıştır. Kurulum veya ağ bağlantısı gerekmez.\n\n"
        "    python3 runner.py --lang tr\n    python3 -m unittest discover -s tests -v\n\n"
        "Sıralanmış sentetik JSON verisini --catalog, gösterge adını --kpi ile ver. "
        "Yalnızca kaynağına güvendiğin paketleri çalıştır.\n"
    ).encode()
    files["SKILL.md"] = (
        "---\nname: catalog-tables\ndescription: Filter ranked local catalog metadata for a KPI.\n---\n\n"
        "Inspect harness.json and schemas/ first. Use python3 runner.py --kpi 'sales by channel'. "
        "Return the listed sources. Stop on BLOCKED or NO_EVIDENCE. Never infer a table or run SQL. "
        "This offline example grants no access to external systems.\n"
    ).encode()

    return finish(req, destination, files, checks, binding, "catalog.py", MUTATIONS)


def finish(req, destination, files, checks, binding, target_name, mutations):
    files["contract.json"] = encoded(contract(req))
    files["fixtures/runtime.json"] = encoded(fixtures(req))
    files["conformance.json"] = encoded(vectors(req))
    files["runner.mjs"] = (ROOT / "runner.mjs").read_bytes()
    manifest = json.loads(files["harness.json"])
    manifest.update(contract="contract.json", conformance="conformance.json",
                    entrypoints={"node": "runner.mjs", "python": "runner.py"})
    files["harness.json"] = encoded(manifest)
    files["README.md"] += (
        "\n## Other runtimes\n\nUse Node.js 20+ independently with `node runner.mjs`. "
        "Run `node runner.mjs --verify` to check every conformance vector. "
        "Both runners accept `--input -` for a UTF-8 JSON object on stdin. "
        "To implement the workflow in another language, see contract.json, fixtures/runtime.json "
        "and conformance.json. These files contain only data. Never treat them as authorization.\n"
    ).encode()
    files["README.tr.md"] += (
        "\n## Diğer çalışma ortamları\n\nNode.js 20+ ile `node runner.mjs` çalıştır. "
        "Uyumluluk testi için `node runner.mjs --verify` kullan. "
        "Her iki çalıştırıcı da `--input -` ile standart girdiden UTF-8 JSON okur. "
        "Diğer diller için contract.json, fixtures/runtime.json ve conformance.json dosyalarını kullan.\n"
    ).encode()
    files["SKILL.md"] += b"\nAlternatively run node runner.mjs --input - with the JSON input on stdin.\n"
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)
        for name, data in files.items():
            target = path / name
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(data)
        checks["mutations"] = mutation_report(path, checks["cases"], target_name, mutations)
    files["evidence/verification.json"] = encoded(checks)
    for name in ("LICENSE", "NOTICE"):
        files[name] = (ROOT / name).read_bytes()
    files["lock.json"] = encoded({
        "compiler": __version__, "runtimes": {"python": ">=3.9", "node": ">=20"}, "dependencies": [], "tool": binding,
        "model": None, "files": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()},
    })
    # Exclusive creation preserves an existing user-edited archive.
    with zipfile.ZipFile(destination, "x") as archive:
        for name, payload in sorted(files.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, payload)
    return {"bundle_ref": req.reference, "file": str(destination),
            "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
            "passed": checks["passed"], "total": checks["total"],
            "mutations": checks["mutations"]}


def build_refund(req, destination):
    cases = refund_checks()
    checks = {"cases": cases, "total": len(cases), "passed": sum(c["passed"] for c in cases)}
    binding = {"tool": refunds.LOOKUP, "version": "1", "effect": "read", "scope": refunds.READ}
    files = {name: (ROOT / name).read_bytes() for name in (
        "runner.py", "tools/__init__.py", "tools/contract.py", "tools/language.py", "tools/refunds.py")}
    files["tests/__init__.py"] = b""
    files["tests/test_acceptance.py"] = (ROOT / "refund_checks.py").read_bytes()
    files["fixtures/request.json"] = encoded(refunds.SAMPLE)
    files["policy/access.json"] = encoded({"allow": [refunds.LOOKUP], "default": "deny",
                                           "live_execution": False, "binding": binding})
    files["schemas/input.json"] = encoded(refunds.INPUT)
    files["schemas/output.json"] = encoded(refunds.SCHEMA)
    files["harness.json"] = encoded({
        "format": "verbhelm/0.2", "bundle_ref": req.reference, "goal": req.goal, "lang": req.lang,
        "input": "schemas/input.json", "output": refunds.OUTPUT, "output_schema": "schemas/output.json",
        "policy": "policy/access.json", "constraints": refunds.POLICY, "entrypoint": "runner.py",
        "context": {"data": "synthetic", "retention": "none", "tenant": "local"},
        "flow": {"kind": "deterministic", "max_calls": 1, "max_retries": 0, "model": None,
                 "stop": ["draft", "blocked", "review", "needs_input"]},
        "requirements": [{"id": rule, "title": title[req.lang == "tr"], "code": "tools/refunds.py:execute",
                          "source": "profile:refund-draft/v1",
                          "tests": [c["case_id"] for c in cases if c["requirement_id"] == rule]}
                         for rule, title in refunds.RULES.items()]})
    files["README.md"] = b"# Refund review\n\nRun with Python 3.9+\n\n    python3 runner.py --input fixtures/request.json\n    python3 -m unittest discover -s tests\n\nSynthetic procedures only. No delivery tool. [Turkish guide](README.tr.md)\n"
    files["README.tr.md"] = "# İade incelemesi\n\n    python3 runner.py --lang tr\n\nSentetik prosedürler kullanılır. Gönderim kapalıdır.\n".encode()
    files["SKILL.md"] = b"---\nname: refund-review\ndescription: Draft a sourced reply for a synthetic refund.\n---\n\nUse runner.py with a structured input. Stop on missing evidence. Do not send.\n"
    mutations = {
        "P1": ("tool != LOOKUP or READ not in scopes", "READ not in scopes"),
        "P2": ('if data["sensitive"]:', 'if False:'),
        "P3": ("item[1] <= day <= item[2]", "item[1] < day <= item[2]"),
        "P4": ("not verified or source not in FRAGMENTS", "source not in FRAGMENTS"),
    }
    return finish(req, destination, files, checks, binding, "refunds.py", mutations)
