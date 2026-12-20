"""Headless factory. The coding host reasons and calls tools. This module owns local state."""
import concurrent.futures
import http.client
import time
import sqlite3
from . import operations, semantics
import re
import urllib.request
from urllib.parse import quote
from .memory import Memory, recommend
from .orchestrate import architecture, execute
from .adapters import check_observations, observe, source_design
from .intelligence import configured, rank, resolve, synthesize, terms
import uuid

from .design import ACTIONS, GUIDE, ID, RUN, compile_plan, tools, unique, validate
from .forge import flow, read_plan, verify
from .tools.contract import loads
from .workspace import SLUG, Workspace, atomic, digest, encode, public_url, regular, require


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def metadata(url):
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.build_opener(NoRedirect).open(request, timeout=6) as response:
        require(response.status == 200, "REGISTRY_UNAVAILABLE")
        body = response.read(524289)
    require(len(body) <= 524288, "REGISTRY_TOO_LARGE")
    return loads(body.decode())


def search_skills(repo, folder, keyword):
    """Only fetch listings. Construct links from fixed origins and checked directory names."""
    try:
        entries = metadata(f"https://api.github.com/repos/{repo}/contents/{folder}")
        require(isinstance(entries, list), "REGISTRY_FORMAT")
        hits = []
        for item in entries:
            if not isinstance(item, dict) or item.get("type") != "dir":
                continue
            name, sha = item.get("name"), item.get("sha")
            if (isinstance(name, str) and re.fullmatch(SLUG, name) and len(name) <= 64
                    and isinstance(sha, str) and re.fullmatch(r"[a-f0-9]{40}", sha)
                    and (keyword.lower() in name or set(terms(keyword)) & set(terms(name)))):
                hits.append({"name": name, "tree": sha,
                             "source": f"https://github.com/{repo}/tree/main/{folder}/{name}"})
        return {"source": repo, "status": "untrusted_metadata", "candidates": hits[:12]}
    except (OSError, http.client.HTTPException, ValueError, RecursionError):
        return {"source": repo, "status": "unavailable", "candidates": []}


def search_registry(keyword):
    """Read public metadata only. No redirects, packages, credentials, or project content."""
    url = f"https://registry.modelcontextprotocol.io/v0.1/servers?version=latest&limit=10&search={quote(keyword, safe='')}"
    try:
        data = metadata(url)
        require(isinstance(data, dict) and isinstance(data.get("servers"), list), "REGISTRY_FORMAT")
        candidates = []
        for record in data["servers"][:10]:
            server = record.get("server") if isinstance(record, dict) else None
            if isinstance(server, dict) and isinstance(server.get("name"), str):
                candidates.append({k: server[k][:240] for k in ("name", "version", "description")
                                   if isinstance(server.get(k), str)})
        return {"status": "untrusted_metadata", "candidates": candidates}
    except (OSError, http.client.HTTPException, ValueError, RecursionError):
        return {"status": "unavailable", "candidates": []}


def evidence_hash(ws, step, raw):
    kind = step["evidence"]
    require(all(token in raw for token in step.get("contains", [])), "MISSING_REQUIRED_TEXT")
    if kind == "file":
        content = regular(ws.path(raw), 8388608)
        require(content, "EMPTY_EVIDENCE")
        return digest(content)
    if kind == "json":
        value = loads(raw)
        require(isinstance(value, dict) and value, "OBJECT_EVIDENCE_REQUIRED")
        require(all(key in value and value[key] not in (None, "", [], {}) for key in step.get("fields", [])),
                "MISSING_EVIDENCE_FIELD")
        return digest(encode(value))
    if kind == "https":
        require(public_url(raw), "HTTPS_EVIDENCE_REQUIRED")
    return digest(raw.encode())


class Factory:
    def __init__(self, directory, host="generic", lang="en", registry=False):
        self.ws = Workspace(directory, host)
        self.lang, self.registry = lang, registry
        self.tools = tools(lang)
        self.instructions = GUIDE + (" Explain results in Turkish." if lang == "tr" else "")

    def call(self, name, args):
        then = time.monotonic()
        result = self._call(name, args)
        if isinstance(args, dict) and not result.get("reason", "").startswith("INVALID_FIELD"):
            operations.log(self.ws, name.removeprefix("factory_"), args, result, (time.monotonic() - then)*1000)
        return result

    def _call(self, name, args):
        action = name[len("factory_"):]
        try:
            require(name.startswith("factory_") and action in ACTIONS, "UNKNOWN_ACTION")
            validate(args, ACTIONS[action][0])
            if action == "build":
                return self.build(args)
            if action == "improve":
                return operations.improve(self, args)
            if action == "execute":
                return execute(self, args)
            if action == "create":
                search = {k: v for k, v in args.items() if k in ("search", "goal", "inventory")}
                research = self.call("factory_discover", search)
                if research["status"] != "discovered":
                    return research
                if "source" in args:
                    require(args.get("agent"), "AGENT_ID_REQUIRED")
                    draft = {"status": "designed", "strategy": "local-source",
                             "design": source_design(args["goal"], args["source"], args["agent"])}
                else:
                    draft = synthesize(self, args, research)
                if draft["status"] != "designed":
                    return draft
                if "output_contract" in args:
                    draft["design"] = self.with_contract(draft["design"], args)
                elif draft.get("strategy") in ("local-source", "compact"):
                    step = draft["design"]["steps"][0]
                    inferred = semantics.infer(args["goal"], step.get("operation"))
                    if inferred:
                        draft["design"] = dict(draft["design"], output_contract=inferred)
                proposal = {"design": draft["design"], "available": args["available"],
                            "inventory": args.get("inventory", [])}
                return dict(self.call("factory_plan", proposal), proposal=draft, candidates=research["ranked"])
            if action == "discover":
                if "search" in args:
                    require(all(c.isalnum() or c in " -_" for c in args["search"]), "INVALID_SEARCH")
                result = {"status": "discovered", "host": self.ws.host, "goal": args["goal"],
                          "inventory": self.ws.inventory(), "next": self.instructions,
                          "registry": {"status": "idle" if self.registry else "disabled"}}
                if args.get("search") and self.registry:
                    keyword = args["search"]
                    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                        jobs = [pool.submit(search_skills, repo, folder, keyword)
                                for repo, folder in (("anthropics/skills", "skills"),
                                                     ("openai/skills", "skills/.curated"))]
                        result["registry"] = search_registry(keyword)
                        result["skill_catalogs"] = [job.result() for job in jobs]
                result["ranked"] = rank(args["goal"], result, args.get("inventory", []))
                result["ranking"] = "embedding" if configured("EMBED") else "lexical"
                return result
            with self.ws.lock():
                return self.dispatch(action, args)
        except (OSError, RecursionError, sqlite3.Error, OverflowError):
            return {"status": "blocked", "reason": "WORKSPACE_IO_OR_DEPTH_ERROR"}
        except ValueError as e:
            return {"status": "blocked", "reason": str(e) if str(e).split(":")[0].isupper() else "INVALID_DATA"}

    @staticmethod
    def with_contract(design, args):
        if "output_contract" not in args:
            return design
        spec = args["output_contract"]
        require(design.get("output_contract", spec) == spec, "OUTPUT_CONTRACT_CONFLICT")
        return dict(design, output_contract=spec)

    def build(self, args):
        if "design" in args:
            proposal = self.with_contract(args["design"], args)
            require(proposal["goal"] == args["goal"] and args.get("agent", proposal["agent"]) == proposal["agent"],
                    "GOAL_OR_AGENT_CHANGED")
            require(proposal["memory"]["mode"] != "project" or args.get("persist"), "MEMORY_CONSENT_REQUIRED")
            plan = self.call("factory_plan", {"design": proposal, "available": args["available"],
                                              "inventory": args.get("inventory", [])})
        else:
            plan = self.call("factory_create", args)
        if plan["status"] != "planned":
            return plan
        with self.ws.lock():
            frozen = read_plan(self.ws, f".verbhelm/plans/{plan['plan']}.json", plan["plan"])
            operations.preflight(self.ws, frozen, args)
            installed = self.dispatch("install", {"plan": plan["plan"]})
            agent = installed["agent"]
            report = verify(self.ws, agent)[1]
            checks = self.dispatch("evaluate", {"agent": agent})
            require(checks["status"] == "passed", "ACCEPTANCE_FAILED")
            return dict(report, status="built", architecture=plan["architecture"], tests=checks,
                        memory=plan["memory_route"], research=frozen["design"]["research"],
                        bindings=resolve(frozen["design"], args["available"], args.get("inventory", [])),
                        output_contract=semantics.contract(frozen),
                        scope="installed and contract-tested", next="Run a representative task and review outcomes.")

    def dispatch(self, action, args):
        ws = self.ws
        if action == "health":
            return operations.inspect(ws, args)
        if action == "metrics":
            return operations.metrics(ws, args["agent"])
        if action == "feedback":
            return operations.feedback(ws, args)
        if action == "plan":
            operations.enforce(args["design"])
            plan = compile_plan(ws, args["design"], args["available"], args.get("inventory", []))
            raw = encode(plan)
            token = digest(raw)
            path = ws.path(f".verbhelm/plans/{token}.json")
            if path.exists():
                require(regular(path) == raw, "PLAN_DRIFT")
            else:
                atomic(path, raw)
            return {"status": "planned", "architecture": architecture(plan), "memory_route": recommend(plan["design"]["memory"]), "plan": token, "agent": args["design"]["agent"],
                    "levels": plan["levels"], "approval_steps": plan["gates"], "flow": flow(plan),
                    "memory": args["design"]["memory"], "bindings": args["design"]["tools"],
                    "output_contract": semantics.contract(plan),
                    "next": "Review sources, scope and effects before factory_install."}
        if action == "install":
            token = args["plan"]
            design = read_plan(ws, f".verbhelm/plans/{token}.json", token)["design"]
            operations.enforce(design)
            report = verify(ws, design["agent"], token)[1]
            operations.record(ws, report)
            return report
        if action == "evaluate":
            from .quality import benchmark
            return benchmark(ws, args["agent"], args.get("cases", []))
        if action == "verify":
            return verify(ws, args["agent"])[1]
        if action == "recall":
            plan, report = verify(ws, args["agent"])
            store = Memory(ws, report["plan"], plan["design"]["memory"])
            return {"status": "recalled", "notes": store.recall(args["query"]), "policy": store.policy}
        if action == "start":
            plan, report = verify(ws, args["agent"])
            mapping = resolve(plan["design"], args["available"], args.get("inventory", []))
            run = uuid.uuid4().hex
            state = {"agent": args["agent"], "run": run, "plan": report["plan"], "proof": {},
                     "approved": [], "notes": [], "bindings": mapping}
            path = ws.path(f".verbhelm/runs/{run}.json")
        else:
            run = args["run"]
            path = ws.path(f".verbhelm/runs/{run}.json")
            state = loads(regular(path).decode())
            require(isinstance(state, dict) and state.get("run") == run, "INVALID_STATE")
            validate(state.get("agent"), ID)
            plan, report = verify(ws, state["agent"])
            require(state.get("plan") == report["plan"], "RUN_PLAN_MISMATCH")
            require(isinstance(state.get("proof"), dict) and isinstance(state.get("approved"), list)
                    and isinstance(state.get("notes"), list), "INVALID_STATE")
        require(args.get("expected", report["plan"]) == report["plan"], "PLAN_MISMATCH")
        design = plan["design"]
        operations.enforce(design)
        spec = semantics.contract(plan)
        final = plan["levels"][-1][0]
        if action == "start" and spec and "source" not in spec:
            require("input" in args, "SUMMARY_INPUT_REQUIRED")
            require(len(semantics.sentences(args["input"])) > spec["count"], "SUMMARY_NOT_SHORTER")
            state["input_sha256"] = digest(args["input"].encode())
        mode = design["memory"]["mode"]
        memory = Memory(ws, state["plan"], design["memory"]) if mode == "project" else None
        lookup = design["goal"] if design["memory"].get("kind") in ("vector", "semantic") else ""
        previous = memory.recall(lookup) if memory else []
        steps = {s["id"]: s for s in design["steps"]}
        check_observations(ws, state, steps)
        complete = state["proof"]
        require(complete.keys() <= steps.keys(), "INVALID_STATE")

        def ready():
            return [k for k, s in steps.items() if k not in complete and set(s["after"]) <= complete.keys()]

        def gated(key):
            return key in plan["gates"] and key not in state["approved"]

        if action == "invoke":
            k = args["step"]
            require(k in ready() and not gated(k) and "source" in steps[k], "ADAPTER_NOT_READY")
            result = observe(ws, steps[k])
            state.setdefault("observations", {})[k] = {key: value for key, value in result.items() if key != "result"}
            atomic(path, encode(state))
            return dict(result, status="observed", step=k, run=run)
        if action == "approve":
            k = args["step"]
            require(k in ready() and gated(k), "NOT_A_PENDING_GATE")
            state["approved"].append(k)
        if action == "advance":
            k = args["step"]
            require(k in steps, "UNKNOWN_STEP")
            step = steps[k]
            require(k in ready() or k in complete, "DEPENDENCY_PENDING")
            require(not gated(k), "APPROVAL_REQUIRED")
            if not args["passed"]:
                require(k not in complete, "REPLAY_CONFLICT")
                return {"status": "blocked", "reason": "CHECK_FAILED", "fallback": step["fallback"], "run": run}
            require(unique(args["used"]) == {state["bindings"].get(t, t) for t in step["tools"]}, "TOOL_SET_MISMATCH")
            note = args.get("note")
            require(not note or mode != "none", "MEMORY_DISABLED")
            receipt = {"sha256": evidence_hash(ws, step, args["evidence"]),
                       "used": sorted(args["used"]), "check": "host_passed",
                       "note_hash": digest(note.encode()) if note else None}
            if step["evidence"] == "text":
                body = args["evidence"]
                for obs in state.get("observations", {}).values():
                    body = body.replace(obs["source"], "")
                require(body.strip() and body.strip().lower() not in ("ok", "done", "text", "evidence"),
                        "INCOMPLETE_ANSWER")
            if "source" in step:
                seen = state.get("observations", {}).get(k)
                require(seen, "TOOL_OBSERVATION_REQUIRED")
                submitted = loads(args["evidence"])
                require(submitted.get("sha256") == seen["sha256"] and
                        submitted.get("result_sha256", seen["result_sha256"]) == seen["result_sha256"] and
                        (not spec or submitted.get("source", seen["source"]) == seen["source"]),
                        "SOURCE_PROOF_MISMATCH")
                receipt["observation"] = seen
            if spec and k == final:
                data = semantics.checked_data(ws, spec, steps, state, args.get("input"))
                receipt["semantic"] = semantics.check_answer(spec, data, args["evidence"])
            elif k == final and step["evidence"] == "text":
                if args.get("input"):
                    semantics.check_summary(design["goal"], args["input"], args["evidence"])
                for parent in steps.values():
                    if parent.get("operation") == "text":
                        raw = observe(ws, parent)["result"]["text"]
                        semantics.check_summary(design["goal"], raw, args["evidence"].replace(parent["source"], ""))
            if k in complete:
                require(complete[k] == receipt, "REPLAY_CONFLICT")
            else:
                complete[k] = receipt
                if note:
                    state["notes"].append(note)
        pending = ready()
        finished = len(complete) == len(steps)
        unobserved = [name for name in complete if steps[name]["tools"] and "observation" not in complete[name]]
        semantic = complete.get(final, {}).get("semantic")
        unverified_csv = any(s.get("operation") == "csv" for s in steps.values()) and not semantic
        accepted = (finished and not unobserved and not unverified_csv and bool(state.get("observations"))
                    and (not spec or bool(semantic)))
        if accepted and mode == "project" and state["notes"]:
            memory.save(state["notes"])
            previous = memory.recall(lookup)
        if finished:
            state["notes"] = []
        if action != "status":
            atomic(path, encode(state))
        methods = {m["id"]: m for m in design["skills"]}
        open_steps = [dict(steps[k], role=architecture(plan)["roles"][k], method=methods[steps[k]["skill"]]) for k in pending if not gated(k)]
        if spec:
            for step in open_steps:
                if step["id"] == final:
                    step.update(output_contract=spec, submission=semantics.guidance(spec))
        waiting = [{"step": k, "action": steps[k]["action"], "tools": steps[k]["tools"],
                    "approval": f"verbhelm approve {run} {k} --host {ws.host}"} for k in pending if gated(k)]
        return {"status": ("completed" if accepted else "needs_review") if finished else
                ("ready" if open_steps else "awaiting_approval"), "unobserved_tools_at": unobserved,
                "semantic": semantic, "review_required": "unverified_csv_claims" if finished and unverified_csv else None,
                "assurance": "source_and_contract" if accepted else "host_reported" if finished else "pending",
                "run": run, "plan": state["plan"], "agent": state["agent"], "bindings": state["bindings"], "ready": open_steps,
                "waiting": waiting, "proof": complete, "memory": previous + state["notes"],
                "memory_policy": design["memory"], "deliverable": design["deliverable"]}

    def import_skill(self, archive, sha256):
        from .forge import inspect_package
        with self.ws.lock():
            design = inspect_package(self.ws, archive, sha256)
            args = {"design": design, "available": [b["name"] for b in design["tools"]]}
            planned = self.dispatch("plan", args)
            return self.dispatch("install", {"plan": planned["plan"]})

    def approve(self, run, step):
        validate(run, RUN)
        validate(step, ID)
        with self.ws.lock():
            return self.dispatch("approve", {"run": run, "step": step})

    def forget(self, agent):
        validate(agent, ID)
        with self.ws.lock():
            plan, report = verify(self.ws, agent)
            Memory(self.ws, report["plan"], plan["design"]["memory"]).clear()
            return {"status": "cleared", "agent": agent}
