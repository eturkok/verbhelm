"""Standalone entry point for an exported Verbhelm catalog bundle."""
import hashlib
import json
import sys
from pathlib import Path


def main():
    from tools.language import SAMPLE, parser_for, select_language

    lang = select_language(sys.argv[1:])
    parser = parser_for(lang, __doc__, "Yerel Verbhelm katalog paketini çalıştır.")
    parser.add_argument("--kpi", default=SAMPLE[lang], help="Gösterge" if lang == "tr" else "KPI name")
    parser.add_argument("--tool", default="catalog.search")
    parser.add_argument("--catalog", type=Path, help="Yerel sentetik JSON" if lang == "tr" else "Local synthetic JSON in fixture format")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    try:
        lock = json.loads((root / "lock.json").read_text(encoding="utf-8"))
        for name, checksum in lock["files"].items():
            path = root / name
            if not path.resolve().is_relative_to(root) or not path.is_file():
                raise ValueError("INCOMPLETE_BUNDLE")
            if hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
                raise ValueError("BUNDLE_CHANGED")
        from tools.catalog import FIXTURE, ObservedCatalog, execute
        from tools.contract import SCOPE, Policy, loads

        definition = loads((root / "harness.json").read_text(encoding="utf-8"))
        policy = Policy(**definition["constraints"])
        catalog = ObservedCatalog.from_path(args.catalog or FIXTURE)
        result = execute(policy, {"kpi": args.kpi, "tool": args.tool}, catalog, {SCOPE})
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
        return 0 if result["status"] in ("OK", "NO_EVIDENCE") else 2
    except (OSError, KeyError, TypeError, ValueError) as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
