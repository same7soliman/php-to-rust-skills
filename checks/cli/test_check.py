"""Exercise the public CLI without requiring PHP or a Rust compiler."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CHECK = Path(__file__).resolve().with_name("check.py")


class TestCheck(unittest.TestCase):
    def compare(self, first, second, case, *options):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "plan.json"
            for name, program in (("first", first), ("second", second)):
                path.with_name(name + ".py").write_text(program, encoding="utf-8")
            path.write_text(json.dumps({
                "php": [sys.executable, "{root}/first.py"],
                "rust": [sys.executable, "{root}/second.py"],
                "cases": [case],
            }), encoding="utf-8")
            return subprocess.run([sys.executable, str(CHECK), "--plan", str(path), *options],
                                  capture_output=True, text=True, timeout=15)

    def test_literal_arguments_utf8_and_fresh_directories(self):
        program = (
            "import sys\n"
            "open('marker', 'x').close()\n"
            "sys.stdout.buffer.write(sys.argv[1].encode() + sys.stdin.buffer.read())\n"
        )
        result = self.compare(program, program, {
            "name": "literal arguments",
            "args": ["$HOME * | "],
            "stdin": "Coffee ☕\n",
            "expect": {"exit": 0, "stdout": "$HOME * | Coffee ☕\n", "stderr": ""},
        })
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def test_detects_wrong_price_missing_newline_and_exit(self):
        first = 'import sys\nprint("10000")\nprint("note", file=sys.stderr)'
        second = (
            'import sys\nprint("12500")\n'
            'sys.stderr.write("note")\nsys.exit(3)'
        )
        result = self.compare(first, second, {"name": "discount"})
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL discount", result.stdout)
        self.assertIn("stdout at byte 1", result.stdout)
        self.assertIn("stderr at byte 4", result.stdout)
        self.assertIn("exit: PHP=0 Rust=3", result.stdout)

    def test_both_programs_wrong(self):
        result = self.compare("pass", "pass", {
            "name": "missing result",
            "expect": {"exit": 0, "stdout": "price\n", "stderr": ""},
        })
        self.assertEqual(result.returncode, 1)
        self.assertIn("expected=b'price\\n'", result.stdout)

    def test_timeout_stops_run(self):
        result = self.compare("import time\ntime.sleep(10)", "pass",
                              {"name": "stall"}, "--timeout", "0.2")
        self.assertEqual(result.returncode, 2)
        self.assertIn("stall / PHP: timed out", result.stderr)

    def test_invalid_case_is_rejected_before_execution(self):
        result = self.compare("pass", "pass", {"name": "typo", "stdn": "hi"})
        self.assertEqual(result.returncode, 2)
        self.assertIn("case 1", result.stderr)


if __name__ == "__main__":
    unittest.main()
