"""A tiny stdio coding host. Exercise planning and a real, offline release-brief run."""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def run(command, directory):
    with subprocess.Popen([*command, "factory", "serve", "--workspace", str(directory)],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8") as proc:
        def send(method, params, notify=False):
            message = {"jsonrpc": "2.0", "method": method, "params": params}
            if not notify:
                message["id"] = 1
            proc.stdin.write(json.dumps(message) + "\n")
            proc.stdin.flush()
            if not notify:
                reply = json.loads(proc.stdout.readline())
                if "error" in reply:
                    raise RuntimeError(reply["error"])
                return reply["result"]

        def call(name, **args):
            response = send("tools/call", {"name": "factory_" + name, "arguments": args})
            if response.get("isError"):
                raise RuntimeError(response)
            return response["structuredContent"]

        send("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                            "clientInfo": {"name": "example", "version": "1"}})
        send("notifications/initialized", {}, True)
        assert "factory_create" in {t["name"] for t in send("tools/list", {})["tools"]}
        brief = json.loads(Path(__file__).with_name("factory.json").read_text(encoding="utf-8"))
        call("discover", goal=brief["design"]["goal"])
        plan = call("plan", **brief)
        built = call("install", plan=plan["plan"])
        verified = call("verify", agent=built["agent"])
        assert verified["sha256"] == built["sha256"]
        state = call("start", agent=built["agent"], available=brief["available"])
        assert [s["id"] for s in state["ready"]] == ["select"]
        source = directory / "CHANGELOG.md"
        source.write_text("# 2.1\n- Added CSV export.\n- Removed XML export.\n# 2.0\n- Unrelated.\n", encoding="utf-8")
        observed = call("invoke", run=state["run"], step="select")
        lines = observed["result"]["text"].splitlines()
        assert lines.count("# 2.1") == 1
        section = lines[1:next(i for i, line in enumerate(lines) if i and line.startswith("# "))]
        facts = {f"CHANGELOG.md:{i}": line[2:] for i, line in enumerate(section, 2)}
        assert facts
        risks = {k: v for k, v in facts.items() if v.startswith("Removed")}
        assert risks
        run_id = state["run"]

        def submit(step, value, used, **kwargs):
            return call("advance", run=run_id, step=step, used=used, passed=True,
                        evidence=value if isinstance(value, str) else json.dumps(value), **kwargs)

        submit("select", {"version": "2.1", "lines": list(facts), "sha256": observed["sha256"]}, ["read_file"], note="2.1")
        assert len(call("status", run=run_id)["ready"]) == 2
        submit("changes", facts, [])
        submit("risks", risks, [])
        draft = "# 2.1\n\n" + "\n".join(f"- {v} ({k})" for k, v in facts.items())
        draft += "\n\nMigration risk: " + " ".join(risks.values()) + " Replacement unknown."
        assert all(k in draft for k in facts) and "Unrelated" not in draft
        completed = submit("compose", draft, [])
        assert completed["status"] == "completed" and len(completed["proof"]) == 4
        assert completed["memory"] == []
        proc.stdin.close()
        proc.wait(timeout=10)
        return {"agent": built["agent"], "flow": built["flow"], "package": built["package"],
                "sha256": built["sha256"], "status": completed["status"], "output": draft}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", help="Test an installed console script instead of the source checkout")
    parser.add_argument("--export", type=Path, help="Save a copy of the tested skill ZIP")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        result = run([options.cli] if options.cli else [sys.executable, "-m", "verbhelm"], root)
        if options.export:
            options.export.write_bytes((root / result["package"]).read_bytes())
        print(json.dumps(result, indent=2, ensure_ascii=False))
