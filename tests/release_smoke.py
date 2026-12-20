"""Verify the distributions and the exact artifacts embedded in the Studio download."""
import base64
import hashlib
import io
import json
import re
import subprocess
import sys
import shutil
import tarfile
import tempfile
import zipfile
from pathlib import Path


def run(*args, cwd):
    return subprocess.check_output([sys.executable, "-E", "-s", "-S", *args], cwd=cwd, timeout=40)


def verify(folder, version):
    html = (folder / f"Verbhelm-Studio-{version}.html").read_text(encoding="utf-8")
    data = re.search(r'id="state">([^<]+)</script>', html).group(1)
    config = json.loads(data)
    assert config["version"] == version and config["lang"] == "en"
    packages = config["offline"]["packages"]
    assert len(packages) == 13
    kit = {}
    for label, pkg in packages.items():
        raw = base64.b64decode(pkg["base64"], validate=True)
        assert hashlib.sha256(raw).hexdigest() == pkg["sha256"]
        assert all(m["caught_by"] for m in pkg["mutations"].values())
        with zipfile.ZipFile(io.BytesIO(raw)) as z, tempfile.TemporaryDirectory() as tmp:
            assert z.testzip() is None
            for name in ("LICENSE", "NOTICE"):
                assert z.read(name) == Path(name).read_bytes()
            z.extractall(tmp)
            out = json.loads(run("runner.py", cwd=tmp))
            assert out["status"] in {"OK", "draft"}
            node = shutil.which("node")
            if not node:
                raise RuntimeError("Node.js is required to verify release artifacts")
            def invoke(*args):
                return json.loads(subprocess.check_output([node, "runner.mjs", *args], cwd=tmp, timeout=30))
            assert invoke() == out
            assert invoke("--verify") == {"status": "passed", "cases": 13 if label == "refund" else 19}
            task = json.loads(z.read("contract.json"))
            assert task["format"] == "verbhelm.contract/v1"
            previews = (config["offline"]["refund"]["en"] if label == "refund"
                        else config["offline"]["catalog"][label])
            assert all(p["contract"] == task for p in previews)
            kit[label] = {"contract": task, "fixtures": json.loads(z.read("fixtures/runtime.json")),
                          "conformance": json.loads(z.read("conformance.json"))}
            checks = json.loads(run("-m", "tests.test_acceptance", cwd=tmp))
            assert all(c["passed"] for c in checks)
        if label in ("12-3", "refund"):
            prefix = "refund" if label == "refund" else "catalog"
            assert raw == (folder / f"{prefix}-{version}.zip").read_bytes()
    with zipfile.ZipFile(folder / f"verbhelm-{version}-py3-none-any.whl") as wheel:
        assert wheel.testzip() is None
        metadata = wheel.read(f"verbhelm-{version}.dist-info/METADATA").decode()
        assert "License-Expression: Apache-2.0" in metadata
        for name in ("LICENSE", "NOTICE", "studio.js", "studio.html", "studio.css", "runner.mjs", "verbhelm.png"):
            assert wheel.read("verbhelm/" + name) == (Path("verbhelm") / name).read_bytes()
    with tarfile.open(folder / f"verbhelm-{version}.tar.gz") as source:
        names = [Path(item).relative_to("verbhelm-" + version).as_posix() for item in source.getnames()]
        assert {"LICENSE", "NOTICE", "README.tr.md", "evaluation/development.jsonl",
                "examples/resolve.json", "tests/test_product.py", "examples/factory.json",
                "examples/factory_client.py", "examples/agent.mjs", "evaluation/benchmark.py", "tests/test_factory.py", "FACTORY.md"}.issubset(names)
        assert not any(".verbhelm/" in n or ".env" in n or n.endswith(".sqlite") for n in names)
    # A data-only distribution for runtimes that want no executable sources.
    portable = folder / f"verbhelm-contracts-{version}.zip"
    with zipfile.ZipFile(portable, "w") as out:
        for name in ("LICENSE", "NOTICE", "PORTABILITY.md"):
            out.writestr(zipfile.ZipInfo(name), Path(name).read_bytes())
        for label, data in sorted(kit.items()):
            for key, value in data.items():
                name = f"{label}/{key}.json"
                out.writestr(zipfile.ZipInfo(name), json.dumps(value, sort_keys=True, ensure_ascii=False).encode())
    with zipfile.ZipFile(portable) as archive:
        assert archive.testzip() is None and len(archive.namelist()) == 42
        for label, data in kit.items():
            for key, value in data.items():
                assert json.loads(archive.read(f"{label}/{key}.json")) == value
    sample = folder / f"verbhelm-release-brief-{version}.zip"
    report = json.loads(subprocess.check_output(
        [sys.executable, "examples/factory_client.py", "--export", str(sample)], timeout=30))
    assert report["status"] == "completed"
    assert hashlib.sha256(sample.read_bytes()).hexdigest() == report["sha256"]
    with zipfile.ZipFile(sample) as z:
        assert z.testzip() is None
        assert z.read("release-brief/FLOW.md").decode().endswith(report["flow"] + "\n")
        assert json.loads(z.read("release-brief/plan.json"))["format"] == "verbhelm.agent/v1"
    profile = folder / f"verbhelm-inventory-quality-{version}.zip"
    js = json.loads(subprocess.check_output(["node", "examples/agent.mjs", str(profile)], timeout=45))
    assert js["tests"] >= 10 and js["tools"] >= 17
    assert hashlib.sha256(profile.read_bytes()).hexdigest() == js["package"]
    with zipfile.ZipFile(profile) as z:
        assert z.testzip() is None
        assert {"inventory-quality/" + f for f in ("golden.json", "mcp.json", "roles.json",
               "manifest.json", "SKILL.md", "FLOW.md")}.issubset(z.namelist())
    artifacts = sorted(p for p in folder.iterdir() if p.name != "SHA256SUMS")
    assert len(artifacts) == 8
    sums = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in artifacts)
    (folder / "SHA256SUMS").write_text(sums, encoding="ascii")
    print(sums)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run release verification with assertions enabled")
    verify(Path(sys.argv[1]), sys.argv[2])
