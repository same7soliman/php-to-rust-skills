"""CLI regression tests for the retry examples."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"


class EffectTests(unittest.TestCase):
    def call(self, argument, status):
        proc = subprocess.run([sys.executable, str(HERE / "check.py"), str(argument)],
                              capture_output=True, text=True, timeout=10)
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, status, out)
        self.assertNotIn("Traceback", out)
        self.assertNotIn("hidden-value", out)
        return out

    def setUp(self):
        self.doc = json.loads((FIXTURES / "reservation.json").read_text(encoding="utf-8"))
        self.case = self.doc["cases"][0]

    def verify(self, status):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.json"
            path.write_text(json.dumps(self.doc), encoding="utf-8")
            return self.call(path, status)

    def test_samples(self):
        self.call("--demo", 0)
        self.call(FIXTURES / "reservation.json", 0)
        self.assertIn("3 differed", self.call(FIXTURES / "drift.json", 1))

    def test_order_only_when_requested(self):
        self.verify(0)
        self.case["ordered"] = True
        self.assertIn("effects: Rust differs", self.verify(1))

    def test_multiplicity_matters_even_if_both_agree(self):
        for side in ("php", "rust"):
            self.case[side]["effects"] *= 2
        self.assertIn("effects: both agree", self.verify(1))

    def test_nested_types_and_opaque_labels(self):
        for value in (True, 1.0, "1", "hidden-value"):
            self.case["rust"]["state"]["reserved"] = value
            self.assertIn("state: Rust differs", self.verify(1))
        self.case["rust"]["effects"][0]["units"] = True
        self.assertIn("effects: Rust differs", self.verify(1))

    def test_complete_disagreement(self):
        self.case["php"]["state"] = {"available": 0}
        self.case["rust"]["state"] = {"available": 1}
        self.assertIn("differ from each other", self.verify(1))

    def test_required_fields(self):
        self.case["ordered"] = 0
        self.verify(2)
        self.case["ordered"] = False
        self.case["expected"]["effects"] = [{}]
        self.verify(2)
        del self.case["expected"]
        self.verify(2)
        self.doc["cases"] = []
        self.verify(2)


if __name__ == "__main__":
    unittest.main()
