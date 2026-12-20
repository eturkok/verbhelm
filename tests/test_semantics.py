"""Adversarial checks across the two public paths and the judge boundary."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from verbhelm import semantics
from verbhelm.factory import Factory
from verbhelm.adapters import source_design


CSV = "id,cost,stock\nA,,3\nB,,2\nC,1,\nD,7,6\n"
TEXT = ("The test ran on Monday. The team reduced latency by 40 percent. "
        "Errors dropped from 14 to 3. The next review will be on Friday. Lunch was served at noon.")
SUMMARY = "- The team reduced latency by 40 percent.\n- Errors dropped from 14 to 3."
GOAL = "Summarize the supplied text in two bullet points."
COUNTS = {"cost": 2, "id": 0, "stock": 1}


class Grounding(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        (self.base / "inputs").mkdir()
        self.path = "inputs/items.csv"
        (self.base / self.path).write_text(CSV)
        self.f = Factory(tmp.name)

    def call(self, action, **args):
        return self.f.call("factory_" + action, args)

    def build(self, goal="Report missing values by column", **options):
        source = options.pop("source", self.path)
        result = self.call("build", agent="review", source=source, goal=goal, available=[], **options)
        self.assertEqual("built", result["status"], result)
        return result

    def invoke(self):
        run = self.call("start", agent="review", available=[])["run"]
        data = self.call("invoke", run=run, step="input")
        result = self.call("advance", run=run, step="input", used=["inspect_input"], passed=True,
                           evidence=json.dumps({"sha256": data["sha256"]}))
        self.assertEqual(result["status"], "ready", result)
        return run

    def submit(self, run, value, **args):
        return self.call("advance", run=run, used=[], step="report", passed=True, evidence=value, **args)

    def report(self, counts, **extra):
        return json.dumps({"source": self.path, "missing": counts, **extra})

    def transient(self):
        design = source_design(GOAL, "inputs/data.txt", "review")
        design["tools"] = []
        design["steps"] = [dict(design["steps"][1], after=[])]
        design["steps"][0].pop("contains")
        design["skills"] = [design["skills"][1]]
        built = self.call("build", goal=GOAL, agent="review", design=design, available=[])
        self.assertEqual("built", built["status"], built)

    def test_direct_host_rejects_swapped_numbers_and_extra_claims(self):
        built = self.build()
        self.assertEqual(built["tests"]["semantic_probes"], 5)
        run = self.invoke()
        for invalid in [
                self.report(dict(COUNTS, stock=2, cost=1)),
                self.report(dict(COUNTS, currency=0)),
                self.report({"cost": 2, "stock": 1}),
                self.report(dict(COUNTS, stock=True)),
                self.report(dict(COUNTS, cost=2.0)),
                self.report(COUNTS, explanation="No gaps"),
                self.report(COUNTS).replace('"stock": 1', '"stock": 2, "stock": 1'),
                "No gaps in " + self.path, self.report(COUNTS, source="other") + " " + self.path]:
            with self.subTest(answer=invalid):
                self.assertEqual("blocked", self.submit(run, invalid)["status"])
                self.assertNotIn("report", self.call("status", run=run)["proof"])
        accepted = self.submit(run, self.report(COUNTS))
        self.assertEqual("completed", accepted["status"])
        self.assertEqual(accepted["semantic"], {"kind": "csv_missing", "columns": 3})
        self.assertEqual(accepted["proof"], self.submit(run, self.report(COUNTS))["proof"])

    def test_actual_input_regression_without_content_in_results(self):
        self.build()
        cases = [dict(step="report", value=self.report(COUNTS), accept=True),
                 dict(step="report", value=self.report(dict(COUNTS, id=1)), accept=False)]
        report = self.call("evaluate", agent="review", cases=cases)
        self.assertEqual(report["status"], "passed", report)
        cases[1]["accept"] = True
        self.assertEqual(self.call("evaluate", agent="review", cases=cases)["status"], "failed")
        self.assertNotIn(self.path, json.dumps(report))

    def test_source_digest_and_reference_are_bound(self):
        self.build()
        run = self.call("start", agent="review", available=[])["run"]
        observed = self.call("invoke", run=run, step="input")
        for item in [{"source": "invented"}, {"result_sha256": "0"*64}]:
            result = self.call("advance", run=run, step="input", used=["inspect_input"], passed=True,
                               evidence=json.dumps(dict(item, sha256=observed["sha256"])))
            self.assertEqual(result["reason"], "SOURCE_PROOF_MISMATCH")
        run = self.invoke()
        (self.base / self.path).write_text(CSV.replace("A,,3", "A,5,3"))
        self.assertEqual(self.submit(run, self.report(COUNTS))["reason"], "SOURCE_CHANGED")

    def test_score_cannot_overrule_facts_or_introduce_new_prose(self):
        self.build()
        for verdict, error in [
                ({"pass": True, "score": 100, "counts": [1, 0, 2]}, "JUDGE_COLUMN_MISMATCH"),
                ({"pass": True, "score": 100, "counts": [2, False, 1]}, "JUDGE_COLUMN_MISMATCH"),
                ({"pass": True, "score": 100, "reason": "Only cost is missing"}, "INVALID_JUDGE_VERDICT"),
                ({"pass": True, "score": 100, "counts": [2, 0, 1], "reason": "wrong"}, "INVALID_JUDGE_VERDICT"),
                ({"pass": False, "score": 97, "counts": [2, 0, 1]}, "JUDGE_REJECTED")]:
            with self.subTest(verdict=verdict), patch("verbhelm.orchestrate.configured", return_value=True), \
                    patch("verbhelm.quality.configured", return_value=True), \
                    patch("verbhelm.quality.generate", return_value=(verdict, 10)), \
                    patch("verbhelm.orchestrate.generate") as worker:
                out = self.call("execute", agent="review", engine="model", judge=True, repairs=0)
                worker.assert_not_called()
                self.assertEqual(out["reason"], error, out)
                self.assertEqual(out["status"], "blocked")
                self.assertNotIn("output", out)
                self.assertNotIn("report", self.call("status", run=out["run"])["proof"])

    def test_matching_judge_includes_zero_and_uses_canonical_order(self):
        self.build("Eksik değerleri raporla")
        with patch("verbhelm.orchestrate.configured", return_value=True), \
                patch("verbhelm.quality.configured", return_value=True), \
                patch("verbhelm.quality.generate", return_value=({"pass": True, "score": 82,
                                                              "counts": [2, 0, 1]}, 10)) as judge:
            result = self.call("execute", agent="review", engine="model", judge=True)
            self.assertEqual(result["status"], "completed", result)
            self.assertEqual(json.loads(result["output"])["missing"], COUNTS)
            self.assertEqual(judge.call_args.args[2]["column_order"], ["cost", "id", "stock"])

    def test_custom_language_explicit_contract_and_unicode_headers(self):
        (self.base / self.path).write_text('商品,"Fiyat, TL",数量\nA,,   \nB,3,\n', encoding="utf-8")
        built = self.build("列ごとの欠損値を集計", output_contract={"kind": "csv_missing"})
        skill = (self.base / built["skill"]).parent
        self.assertTrue((skill / "output-contract.json").is_file())
        self.assertIn("verified-counts", (skill / "golden.json").read_text())
        result = self.call("execute", agent="review", engine="profile")
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(json.loads(result["output"])["missing"], {"商品": 0, "Fiyat, TL": 1, "数量": 2})

    def test_unconstrained_csv_prose_requires_review(self):
        built = self.build("Explain the impact of a budget decrease")
        self.assertIsNone(built["output_contract"])
        result = self.submit(self.invoke(), "Unsupported speculation " + self.path)
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["review_required"], "unverified_csv_claims")

    def test_summary_requires_original_transient_input_and_intact_sentences(self):
        self.transient()
        self.assertEqual(self.call("start", agent="review", available=[])["reason"], "SUMMARY_INPUT_REQUIRED")
        run = self.call("start", agent="review", available=[], input=TEXT)["run"]
        for value, error in [
                (TEXT, "BULLET_FORMAT"), (SUMMARY.replace("14", "16"), "UNSUPPORTED_BULLET"),
                (SUMMARY.replace("reduced", "increased"), "UNSUPPORTED_BULLET"),
                (SUMMARY.splitlines()[0] + "\n" + SUMMARY.splitlines()[0], "DUPLICATE_BULLET"),
                ("\n".join(reversed(SUMMARY.splitlines())), "BULLET_ORDER")]:
            self.assertEqual(self.submit(run, value, input=TEXT)["reason"], error)
        self.assertEqual(self.submit(run, SUMMARY, input=TEXT + "extra")["reason"], "SUMMARY_INPUT_MISMATCH")
        self.assertEqual(self.submit(run, SUMMARY)["reason"], "SUMMARY_INPUT_MISMATCH")
        out = self.submit(run, SUMMARY, input=TEXT)
        self.assertEqual(out["status"], "needs_review")
        self.assertEqual(out["semantic"]["count"], 2)
        for file in self.base.rglob("*"):
            if file.is_file():
                self.assertNotIn(b"reduced latency", file.read_bytes())

    def test_model_can_only_select_indices_and_fallback_is_auditable(self):
        self.transient()
        with patch("verbhelm.orchestrate.configured", return_value=True), \
                patch("verbhelm.orchestrate.generate", return_value=({"selected": [3, 2]}, 11)):
            accepted = self.call("execute", agent="review", engine="model", input=TEXT)
            self.assertEqual(accepted["output"], SUMMARY)
        for attack in [{"evidence": TEXT}, {"selected": [1, 1]}, {"selected": [1, 6]}, {"selected": [True, 2]}]:
            with patch("verbhelm.orchestrate.configured", return_value=True), \
                    patch("verbhelm.orchestrate.generate", return_value=(attack, 18)):
                refused = self.call("execute", agent="review", engine="model", input=TEXT, repairs=0)
                self.assertEqual(refused["reason"], "INVALID_SENTENCE_SELECTION")
                result = self.call("execute", agent="review", engine="model", input=TEXT)
                self.assertEqual(result["output"], SUMMARY)
                self.assertEqual(result["usage"]["tokens"], 18)
                self.assertEqual(result["trace"][0]["attempts"][-1]["method"], "ranked_extraction")

    def test_file_summary_negation_decimals_and_citation(self):
        path = "inputs/notes.txt"
        (self.base / path).write_text("İşlem durmadı. Hata oranı %1.4 oldu. Toplantı bitti.", encoding="utf-8")
        self.build("Metni iki maddede özetle", source=path)
        run = self.invoke()
        summary = "- İşlem durmadı.\n- Hata oranı %1.4 oldu.\n\n" + path
        self.assertEqual(self.submit(run, summary.replace("durmadı", "durdu"))["reason"], "UNSUPPORTED_BULLET")
        self.assertEqual(self.submit(run, summary)["status"], "completed")
        self.assertEqual(semantics.sentences("今日。明日！明後日？"), ["今日。", "明日！", "明後日？"])

    def test_not_enough_distinct_facts_and_no_invented_bullets(self):
        self.transient()
        result = self.call("start", agent="review", available=[], input="A. A. B.")
        self.assertEqual(result["reason"], "SUMMARY_NOT_SHORTER")
        with self.assertRaisesRegex(ValueError, "SUMMARY_COPIED_INPUT"):
            semantics.check_summary("Summarize this", TEXT, "- " + TEXT.upper())
        self.assertIsNone(semantics.infer("Do not summarize in two bullets", None))
        self.assertIsNone(semantics.infer("Report missing values and calculate tax", "csv"))

    def test_conflicting_contract_does_not_install(self):
        path = "inputs/text.txt"
        (self.base / path).write_text(TEXT)
        result = self.call("build", agent="review", available=[], goal=GOAL, source=path,
                           output_contract={"kind": "extractive_bullets", "count": 3})
        self.assertEqual(result["reason"], "OUTPUT_CONTRACT_CONFLICT")
        self.assertFalse((self.base / ".agents/skills/review").exists())
