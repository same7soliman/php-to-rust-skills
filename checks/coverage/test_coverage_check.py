import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"


class CoverageTest(unittest.TestCase):
    def setUp(self):
        self.inventory = {"php_revision": "a1", "units": {"cli:count": ["empty", "full"]}}
        self.result = {
            "php_revision": "a1",
            "handler": "rust",
            "cases": {"empty": "pass", "full": "pass"},
        }
        self.evidence = {"units": {"cli:count": self.result}}

    def invoke(self, *args):
        return subprocess.run([sys.executable, str(HERE / "check.py"), *args],
                              text=True, capture_output=True, timeout=10)

    def compare(self):
        with tempfile.TemporaryDirectory() as temp:
            inventory = Path(temp) / "inventory.json"
            evidence = Path(temp) / "evidence.json"
            inventory.write_text(json.dumps(self.inventory), encoding="utf-8")
            evidence.write_text(json.dumps(self.evidence), encoding="utf-8")
            return self.invoke(inventory, evidence)

    def test_demo_and_direct_runs(self):
        self.assertEqual(self.invoke("--demo").returncode, 0)
        inventory = FIXTURES / "inventory.json"
        result = self.invoke(inventory, FIXTURES / "complete.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("5/5 units", result.stdout)
        result = self.invoke(inventory, FIXTURES / "gaps.json")
        self.assertEqual(result.returncode, 1)
        self.assertIn("1/5 units", result.stdout)
        self.assertIn("FAILED  POST /orders  |  invalid item", result.stdout)
        self.assertIn("SKIPPED  POST /orders  |  repeat request", result.stdout)

    def test_passing_cases_cannot_hide_fallback_or_an_old_revision(self):
        for field, value, code in [("handler", "php", "FALLBACK"), ("php_revision", "a0", "STALE")]:
            with self.subTest(field=field):
                original = self.result[field]
                self.result[field] = value
                result = self.compare()
                self.assertEqual(result.returncode, 1)
                self.assertIn(code, result.stdout)
                self.result[field] = original

    def test_missing_unit_and_case(self):
        del self.result["cases"]["full"]
        result = self.compare()
        self.assertEqual(result.returncode, 1)
        self.assertIn("MISSING  cli:count  |  full", result.stdout)
        self.evidence["units"].clear()
        result = self.compare()
        self.assertEqual(result.returncode, 1)
        self.assertIn("0/1 units", result.stdout)

    def test_inventory_cannot_be_empty_or_repeat_a_case(self):
        for units in [{}, {"cli:count": []}, {"cli:count": ["empty", "empty"]}]:
            with self.subTest(units=units):
                self.inventory["units"] = units
                self.assertEqual(self.compare().returncode, 2)

    def test_unknown_status_and_extra_case(self):
        self.result["cases"]["full"] = "ok"
        self.assertEqual(self.compare().returncode, 2)
        self.result["cases"]["full"] = "pass"
        self.result["cases"]["unexpected"] = "pass"
        self.assertEqual(self.compare().returncode, 2)

    def test_invalid_and_duplicate_json(self):
        with tempfile.TemporaryDirectory() as temp:
            evidence = Path(temp) / "evidence.json"
            for text in ["{", '{"units": {}, "units": {}}']:
                with self.subTest(text=text):
                    evidence.write_text(text, encoding="utf-8")
                    result = self.invoke(FIXTURES / "inventory.json", evidence)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("error:", result.stderr)


if __name__ == "__main__":
    unittest.main()
