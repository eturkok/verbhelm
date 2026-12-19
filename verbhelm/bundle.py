"""Build a reproducible Python archive from a fixed set of reviewed sources."""
import hashlib
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from . import __version__
from .request import APPROVED, OUTPUT, Request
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
        "format": "verbhelm/0.1", "bundle_ref": req.reference, "goal": req.goal, "lang": req.lang,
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
        cwd=path, capture_output=True, timeout=15, check=True,
    )
    return json.loads(proc.stdout)


def mutation_report(path, expected):
    target = path / "tools" / "catalog.py"
    original = target.read_text(encoding="utf-8")
    if run_checks(path) != expected or not all(test["passed"] for test in expected):
        raise ValueError("ACCEPTANCE_MISMATCH")
    report = {}
    for rule, (old, new) in MUTATIONS.items():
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
        "target": "local-python", "live_execution": False, "publication": "disabled",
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

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)
        for name, data in files.items():
            target = path / name
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(data)
        checks["mutations"] = mutation_report(path, checks["cases"])
    files["evidence/verification.json"] = encoded(checks)
    files["lock.json"] = encoded({
        "compiler": __version__, "python": ">=3.9", "dependencies": [], "tool": binding,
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
