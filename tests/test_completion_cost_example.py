import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "completion_cost_example", ROOT / "docs/examples/2026-11-30/completion_cost.py")
EXAMPLE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(EXAMPLE)
HEADER = ",".join(EXAMPLE.COLUMNS) + "\n"


class CompletionCostTests(unittest.TestCase):
    def run_rows(self, rows):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "attempts.csv"
            path.write_text(HEADER + rows, encoding="utf-8")
            return EXAMPLE.summarize(path)

    def test_example_includes_failed_attempts_and_summed_time(self):
        result = EXAMPLE.summarize(ROOT / "docs/examples/2026-11-30/completion-cost-example.csv")
        a, b = result["candidates"]
        self.assertEqual((a["total_cost"], b["total_cost"]), ("0.40", "0.60"))
        self.assertEqual((a["attempts"], b["attempts"]), (1, 3))
        self.assertEqual((a["sum_attempt_seconds"], b["sum_attempt_seconds"]), ("12", "21"))
        self.assertTrue(result["same_cases"])

    def test_decimal_sum_is_exact_and_incomplete_work_is_visible(self):
        result = self.run_rows("a,A,1,0.10,1,no,USD\na,A,2,0.20,1,no,USD\n")
        a = result["candidates"][0]
        self.assertEqual(a["total_cost"], "0.30")
        self.assertIsNone(a["cost_per_completed_case"])
        self.assertFalse(a["all_cases_completed"])

    def test_different_workloads_are_not_presented_as_equal(self):
        result = self.run_rows("a,A,1,1,1,yes,USD\nb,B,1,1,1,yes,USD\n")
        self.assertFalse(result["same_cases"])
        self.assertEqual(result["candidates"][0]["missing_cases"], ["b"])

    def test_mixed_billing_units_are_rejected(self):
        with self.assertRaises(ValueError):
            self.run_rows("a,A,1,1,1,yes,USD\na,B,1,1,1,yes,credits\n")

    def test_duplicate_attempt_and_invalid_numbers_are_rejected(self):
        for rows in (
            "a,A,1,1,1,no,USD\na,A,1,1,1,yes,USD\n",
            "a,A,1,-1,1,yes,USD\n",
            "a,A,1,NaN,1,yes,USD\n",
            "a,A,1,1,Infinity,yes,USD\n",
            "a,A,0,1,1,yes,USD\n",
            "a,A,1,,1,yes,USD\n",
            "a,A,1,1,1,maybe,USD\n",
        ):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.run_rows(rows)
