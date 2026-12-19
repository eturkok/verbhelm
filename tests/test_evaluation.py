import json
import tempfile
import unittest
from pathlib import Path

from evaluation.check import BASE, check, read_set, verify_split


class EvaluationTests(unittest.TestCase):
    def test_development(self):
        self.assertEqual(check(), {"development": 20, "catalog_passed": 10, "failed_ids": [],
                                   "operations_pending": 10, "holdout": "not_supplied"})

    def test_reject_copy_with_new_id(self):
        dev = read_set(BASE / "development.jsonl", 20)
        with self.assertRaisesRegex(ValueError, "Repeated"):
            verify_split(dev, [dict(dev[0], id="X01")])

    def test_private_input_is_only_validated(self):
        with tempfile.TemporaryDirectory() as temp:
            external = Path(temp) / "private.jsonl"
            rows = [{"id": str(i), "task": f"opaque task {i}", "expected": {"status": "test"},
                     "domain": "operations" if i % 2 else "catalog"} for i in range(10)]
            external.write_text("\n".join(map(json.dumps, rows)))
            self.assertEqual(check(external)["holdout"], "split_checked_only")
            external.write_text("")
            with self.assertRaisesRegex(ValueError, "Expected 10"):
                check(external)
        with self.assertRaisesRegex(ValueError, "outside"):
            check(BASE / "development.jsonl")
