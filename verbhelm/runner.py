"""Standalone entry point for an exported Verbhelm bundle."""
import hashlib
import json
import sys
from pathlib import Path


def main():
    from tools.language import SAMPLE, parser_for, select_language

    lang = select_language(sys.argv[1:])
    parser = parser_for(lang, __doc__, "Yerel Verbhelm paketini çalıştır.")
    root = Path(__file__).resolve().parent
    refund = (root / "tools/refunds.py").is_file()
    parser.add_argument("--input", type=Path, help="JSON dosyası veya -" if lang == "tr" else "JSON file or - for stdin")
    if not refund:
        parser.add_argument("--kpi", help="Gösterge" if lang == "tr" else "KPI name")
        parser.add_argument("--tool")
        parser.add_argument("--catalog", type=Path, help="Yerel sentetik JSON" if lang == "tr" else "Local synthetic JSON in fixture format")
    args = parser.parse_args()
    try:
        lock = json.loads((root / "lock.json").read_text(encoding="utf-8"))
        for name, checksum in lock["files"].items():
            path = root / name
            if not path.resolve().is_relative_to(root) or not path.is_file():
                raise ValueError("INCOMPLETE_BUNDLE")
            if hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
                raise ValueError("BUNDLE_CHANGED")
        from tools.contract import loads
        if args.input:
            if str(args.input) == "-":
                raw = sys.stdin.buffer.read(65537)
            else:
                with args.input.open("rb") as stream:
                    raw = stream.read(65537)
            if len(raw) > 65536:
                raise ValueError("REQUEST_TOO_LARGE")
            data = loads(raw.decode("utf-8"))
        if refund:
            from tools.refunds import Procedures, READ, SAMPLE as ticket, execute as run_refund
            if not args.input:
                data = dict(ticket)
            if isinstance(data, dict):
                data.setdefault("lang", lang)
            result = run_refund(data, Procedures(), {READ})
            print(json.dumps(result, ensure_ascii=False))
            return 2 if result["status"] == "blocked" else 0
        from tools.catalog import FIXTURE, ObservedCatalog, execute
        from tools.contract import SCOPE, Policy

        definition = loads((root / "harness.json").read_text(encoding="utf-8"))
        policy = Policy(**definition["constraints"])
        catalog = ObservedCatalog.from_path(args.catalog or FIXTURE)
        if args.input and (args.kpi is not None or args.tool is not None):
            raise ValueError("AMBIGUOUS_INPUT")
        if not args.input:
            data = {"kpi": SAMPLE[lang] if args.kpi is None else args.kpi,
                    "tool": "catalog.search" if args.tool is None else args.tool}
        result = execute(policy, data, catalog, {SCOPE})
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
        return 0 if result["status"] in ("OK", "NO_EVIDENCE") else 2
    except (OSError, KeyError, TypeError, ValueError, RecursionError) as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
