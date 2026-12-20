"""Verbhelm local CLI."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from . import __version__
from .bundle import build
from .mcp import serve
from .request import RequestProblem, parse
from .review import sample_diff
from .service import DEMO, DENIED, Service
from .tools.language import GOAL, SAMPLE, add_help, parser_for, select_language
from .tools.contract import loads


def read_body(value):
    if value == "-":
        return loads(sys.stdin.read())
    return loads(Path(value).read_text(encoding="utf-8"))


def example_request(lang):
    return {"goal": GOAL[lang], "output": "tables/v1",
            "constraints": {"max_age_h": 12, "max_items": 3, "read_only": True}}


def demo(lang):
    with tempfile.TemporaryDirectory() as folder:
        local = Service(Path(folder) / "demo.sqlite", DEMO)
        request = example_request(lang)
        match = local.call("harness_resolve", request)
        run = local.call("harness_run", {"bundle_ref": match["bundle_ref"],
                                        "input": {"kpi": SAMPLE[lang]}})
        if run["status"] != "completed":
            return run
        report = build(parse(request, lang), Path(folder) / "demo.zip")
        return {"status": "completed", "profile": "synthetic", "kpi": SAMPLE[lang],
                "decision": match["decision"], "bundle_ref": match["bundle_ref"],
                "output": run["output"], "observed_calls": run["observed_calls"],
                "changes_24h_to_12h": sample_diff()["changed_rows"],
                "checks": f"{report['passed']}/{report['total']}",
                "rejected_mutations": {k: v["caught_by"] for k, v in report["mutations"].items()}}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    lang = select_language(argv)

    def text(en, tr):
        return tr if lang == "tr" else en

    parser = parser_for(lang, __doc__, "Yerel Verbhelm komut satırı.", prog="verbhelm")
    parser.add_argument("--version", action="version", version=__version__,
                        help=text("Show version", "Sürümü göster"))
    parser.add_argument("--demo", action="store_true",
                        help=text("Enable synthetic catalog and refund tools", "Sentetik katalog ve iade araçlarını aç"))
    parser.add_argument("--state", type=Path, default=Path(".verbhelm/jobs.sqlite"),
                        help=text("Local demo job database", "Yerel iş veritabanı"))
    commands = parser.add_subparsers(dest="command", required=True)
    descriptions = {
        "manage": text("Manage reviewed agent versions", "İncelenmiş ajan sürümlerini yönet"),
        "connect": text("Install Verbhelm in a coding host", "Verbhelm’i kodlama aracına kur"),
        "factory": text("Build or run a project agent via MCP or JSON", "MCP veya JSON ile proje ajanı oluştur veya çalıştır"),
        "bind": text("Register a reviewed HTTPS MCP endpoint", "İncelenmiş HTTPS MCP sunucusu ekle"),
        "import-skill": text("Rebuild a reviewed skill ZIP", "İncelenmiş beceri ZIP paketini kur"),
        "approve": text("Approve one pending step", "Bekleyen adımı onayla"),
        "forget": text("Clear project memory for an agent", "Ajanın proje belleğini temizle"),
        "studio": text("Build a standalone offline Studio page", "Çevrimdışı Stüdyo sayfası oluştur"),
        "demo": text("Run the offline demo and mutation tests", "Yerel örneği ve hata testlerini çalıştır"),
        "diff": text("Compare the 24h and 12h policies", "24 ve 12 saatlik kuralları karşılaştır"),
        "mcp": text("Start the stdio MCP server", "MCP sunucusunu stdio ile başlat"),
        "resolve": text("Match a goal to a bundle", "Tarife uygun paketi bul"),
        "run": text("Run an approved bundle", "Onaylı paketi çalıştır"),
        "resume": text("Answer a pending question", "Bekleyen soruyu yanıtla"),
        "cancel": text("Cancel a pending clarification", "Bekleyen soruyu iptal et"),
        "status": text("Read a job or evidence", "İşi veya kanıtı görüntüle"),
        "contract": text("Print the portable JSON contract", "Taşınabilir JSON sözleşmesini yazdır"),
        "build": text("Export a portable archive", "Taşınabilir paket oluştur"),
    }
    for name, description in descriptions.items():
        cmd = commands.add_parser(name, help=description, description=description, add_help=False,
                                  allow_abbrev=False)
        add_help(cmd, lang)
        if name in ("factory", "connect", "bind", "approve", "forget", "import-skill", "manage"):
            from .workspace import HOSTS
            from .design import ACTIONS
            cmd.add_argument("--workspace", type=Path, default=Path.cwd(),
                             help=text("Project root", "Proje kökü"))
            cmd.add_argument("--host", choices=tuple(HOSTS), required=name in ("connect", "bind"),
                             default="generic", help=text("Coding assistant", "Kodlama aracı"))
            if name in ("connect", "factory"):
                cmd.add_argument("--registry", action="store_true",
                                 help=text("Enable MCP registry queries and public skill listings",
                                           "Açık MCP ve beceri dizinlerinde aramayı etkinleştir"))
            if name in ("connect", "bind"):
                cmd.add_argument("--preview", action="store_true", help=text("Show changes only", "Değişiklikleri göster"))
            if name == "factory":
                cmd.add_argument("--agent", help=text("Serve one compiled agent", "Tek ajanı sun"))
                cmd.add_argument("action", choices=["serve", "schema", *ACTIONS])
                cmd.add_argument("request", nargs="?", default="-", help=text("JSON file or stdin", "JSON dosyası veya standart girdi"))
            if name == "bind":
                cmd.add_argument("--server", required=True)
                cmd.add_argument("--url", required=True)
            if name == "manage":
                cmd.add_argument("operation", choices=("history","promote","rollback","repair","sync","restore-pin"))
                cmd.add_argument("agent")
                cmd.add_argument("--plan")
                cmd.add_argument("--expected")
                cmd.add_argument("--dependency")
            if name == "import-skill":
                cmd.add_argument("archive", type=Path)
                cmd.add_argument("--sha256", required=True)
            if name == "approve":
                cmd.add_argument("run")
                cmd.add_argument("step")
            if name == "forget":
                cmd.add_argument("agent")
            continue
        if name == "studio":
            cmd.add_argument("-o", "--output", type=Path, default=Path("Verbhelm-Studio.html"))
            continue
        if name in ("demo", "diff", "mcp"):
            continue
        request_help = text("JSON file or - for stdin", "JSON dosyası veya standart girdi için -")
        if name in ("resolve", "build", "contract"):
            group = cmd.add_mutually_exclusive_group(required=True)
            group.add_argument("request", nargs="?", help=request_help)
            group.add_argument("--goal", help=text("Full catalog description", "Tam katalog tarifi"))
        else:
            cmd.add_argument("request", help=request_help)
        if name == "build":
            cmd.add_argument("-o", "--output", type=Path, required=True, help=text("ZIP file", "ZIP dosyası"))
    args = parser.parse_args(argv)
    try:
        if args.command in ("factory", "connect", "bind", "approve", "forget", "import-skill", "manage"):
            from .factory import Factory
            service = Factory(args.workspace, args.host, lang, getattr(args, "registry", False))
            if args.command in ("connect", "bind"):
                def configure():
                    return service.ws.connect(lang, service.registry, args.preview, getattr(args, "server", "verbhelm"),
                                              getattr(args, "url", None))
                if args.preview:
                    response = configure()
                else:
                    with service.ws.lock():
                        response = configure()
            elif args.command == "manage":
                from .operations import manage
                with service.ws.lock():
                    if args.operation == "restore-pin":
                        from .operations import restore_dependency
                        response = restore_dependency(service.ws, args.agent, args.expected, args.dependency)
                    else:
                        response = manage(service.ws, args.operation, args.agent, args.plan, args.expected)
            elif args.command == "import-skill":
                response = service.import_skill(args.archive, args.sha256)
            elif args.command == "approve":
                response = service.approve(args.run, args.step)
            elif args.command == "forget":
                response = service.forget(args.agent)
            elif args.action == "serve":
                if args.agent:
                    from .adapters import AgentServer
                    service = AgentServer(service, args.agent)
                serve(service)
                return 0
            elif args.action == "schema":
                response = {"tools": service.tools, "instructions": service.instructions}
            else:
                response = service.call("factory_" + args.action, read_body(args.request))
        elif args.command == "studio":
            from .studio import render
            if args.output.exists():
                raise ValueError("OUTPUT_EXISTS")
            markup, _ = render(lang, standalone=True)
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(markup)
            response = {"status": "completed", "file": str(args.output)}
        elif args.command == "demo":
            response = demo(lang)
        elif args.command == "diff":
            response = sample_diff()
        else:
            if args.command != "build" and args.demo:
                args.state.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            service = Service(args.state, DEMO if args.demo else DENIED, lang=lang)
            if args.command == "mcp":
                serve(service)
                return 0
            body = {"goal": args.goal} if getattr(args, "goal", None) is not None else read_body(args.request)
            if args.command == "contract":
                from .portable import contract
                response = contract(parse(body, lang))
            elif args.command == "build":
                response = build(parse(body, lang), args.output)
            else:
                response = service.call("harness_" + args.command, body)
    except RequestProblem as exc:
        response = exc.response
    except (OSError, ValueError, subprocess.SubprocessError, RecursionError) as exc:
        response = {"status": "blocked", "reason": str(exc)}
    print(json.dumps(response, ensure_ascii=False, indent=2, allow_nan=False))
    return 2 if response.get("status") in ("blocked", "needs_input", "retryable", "failed", "needs_review") else 0


if __name__ == "__main__":
    raise SystemExit(main())
