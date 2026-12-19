"""Discover, resolve, run. This example only speaks JSON-RPC over stdio."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def demo(process, lang="en"):
    suffix = ".tr.json" if lang.split("-")[0].lower() == "tr" else ".json"

    def send(method, params, number=None):
        request = {"jsonrpc": "2.0", "method": method, "params": params}
        if number is not None:
            request["id"] = number
        process.stdin.write(json.dumps(request) + "\n")
        process.stdin.flush()
        if number is None:
            return None
        reply = json.loads(process.stdout.readline())
        if reply.get("id") != number or "error" in reply:
            raise RuntimeError(reply)
        return reply["result"]

    def call(name, args, number):
        result = send("tools/call", {"name": name, "arguments": args}, number)
        if result["isError"]:
            raise RuntimeError(result["content"])
        return result["structuredContent"]

    protocol = "2025-06-18"
    server = send("initialize", {"protocolVersion": protocol, "capabilities": {},
                                  "clientInfo": {"name": "catalog-example", "version": "1"}}, 1)
    if server["protocolVersion"] != protocol or "tools" not in server["capabilities"]:
        raise RuntimeError("No compatible tools session")
    send("notifications/initialized", {})
    names = [t["name"] for t in send("tools/list", {}, 2)["tools"]]
    if not {"harness_resolve", "harness_run"}.issubset(names):
        raise RuntimeError("Missing catalog tools")
    request = {"intent": "catalog.search", "lang": lang,
               "constraints": {"max_age_h": 12, "max_items": 3, "read_only": True}}
    match = call("harness_resolve", request, 3)
    if match.get("next_action") != "harness_run":
        return match
    args = json.loads((HERE / ("run" + suffix)).read_text(encoding="utf-8"))
    args["bundle_ref"] = match["bundle_ref"]
    return {"tools": names, "match": match, "job": call("harness_run", args, 4)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=HERE.parent / ".verbhelm" / "jobs.sqlite")
    parser.add_argument("--lang", metavar="TAG", default="en")
    args = parser.parse_args()
    with subprocess.Popen(
        [sys.executable, "-m", "verbhelm", "--demo", "--lang", args.lang, "--state", str(args.state.resolve()), "mcp"],
        cwd=HERE.parent, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        text=True, encoding="utf-8",
    ) as server:
        try:
            print(json.dumps(demo(server, args.lang), indent=2, ensure_ascii=False))
        finally:
            server.stdin.close()
            server.wait(timeout=5)
