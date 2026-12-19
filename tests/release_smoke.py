"""Verify the distributions and the exact artifacts embedded in the Studio download."""
import base64
import hashlib
import io
import json
import re
import subprocess
import sys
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
            checks = json.loads(run("-m", "tests.test_acceptance", cwd=tmp))
            assert all(c["passed"] for c in checks)
        if label in ("12-3", "refund"):
            prefix = "refund" if label == "refund" else "catalog"
            assert raw == (folder / f"{prefix}-{version}.zip").read_bytes()
    with zipfile.ZipFile(folder / f"verbhelm-{version}-py3-none-any.whl") as wheel:
        assert wheel.testzip() is None
        metadata = wheel.read(f"verbhelm-{version}.dist-info/METADATA").decode()
        assert "License-Expression: Apache-2.0" in metadata
        for name in ("LICENSE", "NOTICE", "studio.js", "studio.html", "studio.css", "verbhelm.png"):
            assert wheel.read("verbhelm/" + name) == (Path("verbhelm") / name).read_bytes()
    with tarfile.open(folder / f"verbhelm-{version}.tar.gz") as source:
        names = [Path(item).relative_to("verbhelm-" + version).as_posix() for item in source.getnames()]
        assert {"LICENSE", "NOTICE", "README.tr.md", "evaluation/development.jsonl",
                "examples/resolve.json", "tests/test_product.py"}.issubset(names)
        assert not any(".verbhelm/" in n or ".env" in n or n.endswith(".sqlite") for n in names)
    artifacts = sorted(p for p in folder.iterdir() if p.name != "SHA256SUMS")
    assert len(artifacts) == 5
    sums = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in artifacts)
    (folder / "SHA256SUMS").write_text(sums, encoding="ascii")
    print(sums)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run release verification with assertions enabled")
    verify(Path(sys.argv[1]), sys.argv[2])
