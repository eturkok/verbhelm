import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from verbhelm.bundle import build
from verbhelm.request import parse
from verbhelm.tools.contract import BINDING


class ExportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.output = self.path / "bundle.zip"
        self.request = parse({"goal": "Son 12 saatte doğrulanmış en fazla 3 tabloyu "
                                      "katalogdan kaynaklarıyla öner."})

    def extract(self):
        report = build(self.request, self.output)
        with zipfile.ZipFile(self.output) as archive:
            self.assertIsNone(archive.testzip())
            archive.extractall(self.path)
        return report

    def invoke(self, *args, code=0):
        result = subprocess.run([sys.executable, "-B", "-s", "-S", "-E", *args],
                                cwd=self.path, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, code, result.stderr)
        return result.stdout if code == 0 else result.stderr

    def test_clean_export(self):
        report = self.extract()
        self.assertEqual(set(report["mutations"]), {"R1", "R2", "R3", "R4"})
        self.assertIn("R1.sql", report["mutations"]["R1"]["caught_by"])
        self.assertEqual(report["passed"], 19)
        self.invoke("-m", "unittest", "discover", "-s", "tests")
        result = json.loads(self.invoke("runner.py"))
        self.assertEqual([t["table"] for t in result["tables"]], ["sales_summary"])
        self.assertEqual(result, json.loads(self.invoke("runner.py", "--lang", "tr")))
        self.assertIn("Run with Python", (self.path / "README.md").read_text(encoding="utf-8"))
        self.assertTrue((self.path / "README.tr.md").exists())
        self.assertEqual(json.loads(self.invoke("runner.py", "--kpi", "unknown"))["status"],
                         "NO_EVIDENCE")
        self.invoke("runner.py", "--tool", "sql.execute", code=2)
        harness = json.loads((self.path / "harness.json").read_bytes())
        self.assertEqual(harness["bundle_ref"], "catalog@2")
        self.assertTrue(all(r["tests"] for r in harness["requirements"]))
        self.assertEqual(len(list(self.path.glob("schemas/*.json"))), 2)
        self.assertFalse((self.path / "evaluation").exists())
        (self.path / "harness.json").write_text("{}")
        self.assertIn(b"BUNDLE_CHANGED", self.invoke("runner.py", code=2))

    def test_determinism(self):
        first = build(self.request, self.output)
        second = build(self.request, self.path / "other.zip")
        self.assertEqual(first["sha256"], second["sha256"])
        self.assertEqual(self.output.read_bytes(), (self.path / "other.zip").read_bytes())

    def test_local_fixture_and_draft(self):
        self.request = parse({"goal": "Son 6 saatte doğrulanmış en fazla 1 tabloyu "
                                      "katalogdan kaynaklarıyla öner."})
        self.extract()
        (self.path / "extra.json").write_text(json.dumps(
            {"test": [{"table": "x", "source_id": "doc", "age_h": 6},
                      {"table": "y", "source_id": "doc", "age_h": 1}]}))
        out = json.loads(self.invoke("runner.py", "--catalog", "extra.json", "--kpi", "test"))
        self.assertEqual([r["table"] for r in out["tables"]], ["x"])

    def test_preserve_existing_output(self):
        self.output.write_bytes(b"user edits")
        with self.assertRaises(FileExistsError):
            build(self.request, self.output)
        self.assertEqual(self.output.read_bytes(), b"user edits")

    def test_unverified_build_cannot_ship(self):
        with patch("verbhelm.bundle.run_checks", return_value=[]):
            with self.assertRaisesRegex(ValueError, "ACCEPTANCE_MISMATCH"):
                build(self.request, self.output)
        self.assertFalse(self.output.exists())

    def test_reject_target_loss(self):
        for field in ("source_id", "age_h", "table"):
            target = deepcopy(BINDING)
            del target["returns"][field]
            with self.assertRaisesRegex(ValueError, "INCOMPATIBLE_BINDING"):
                build(self.request, self.output, binding=target)
        self.assertFalse(self.output.exists())
