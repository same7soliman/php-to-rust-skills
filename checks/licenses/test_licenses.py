"""Tests for the license report and the translation flags."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
LOCK = HERE / "fixtures" / "composer.lock"


class LicenseTests(unittest.TestCase):
    def call(self, *args, status):
        proc = subprocess.run([sys.executable, str(HERE / "check.py"), *map(str, args)],
                              capture_output=True, text=True, timeout=10)
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, status, out)
        self.assertNotIn("Traceback", out)
        return out

    def document(self, data, *ported, status):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "installed.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            return self.call(path, *ported, status=status)

    def test_demo_and_report(self):
        self.call("--demo", status=0)
        out = self.call(LOCK, status=0)
        self.assertIn("strong copyleft  acme/report  0.9.0  GPL-3.0-or-later", out)
        self.assertIn("unknown          acme/mystery  1.2.3  none declared", out)
        self.assertNotIn("acme/test-tools", out)

    def test_only_planned_translations_decide_the_exit_code(self):
        self.assertIn("OK    translate acme/dual 1.0.0 (MIT)", self.call(LOCK, "acme/money", "acme/dual", status=0))
        for name, kind in (("acme/pdf", "decide on linking"), ("acme/report", "may have to use this license"),
                           ("acme/billing", "written permission"), ("acme/mystery", "find the actual license")):
            with self.subTest(name=name):
                self.assertIn(kind, self.call(LOCK, "acme/money", name, status=1))
        self.assertIn("not in the lock file's packages: acme/test-tools",
                      self.call(LOCK, "acme/test-tools", status=2))

    def test_expressions(self):
        packages = [
            {"name": "a/or", "license": "(GPL-2.0-only Or BSD-3-Clause)"},
            {"name": "a/and", "license": ["MIT and MPL-2.0"]},
            {"name": "a/case", "license": ["proprietary", "Proprietary"]},
            {"name": "a/odd", "license": [42, ""]},
        ]
        out = self.document({"packages": packages}, status=0)
        self.assertIn("notice           a/or  ?  BSD-3-Clause", out)
        self.assertIn("weak copyleft    a/and  ?  MIT and MPL-2.0", out)
        self.assertIn("proprietary      a/case", out)
        self.assertIn("unknown          a/odd  ?  none declared", out)

    def test_installed_json_formats(self):
        composer2 = {"packages": [{"name": "a/lib", "version": "1.0", "license": ["MIT"]},
                                  {"name": "a/dev", "version": "2.0", "license": ["GPL-3.0-only"]}],
                     "dev": True, "dev-package-names": ["a/dev"]}
        self.assertNotIn("a/dev", self.document(composer2, status=0))
        composer1 = [{"name": "a/lib", "version": "1.0", "license": ["LGPL-3.0-only"]}]
        self.assertIn("FLAG  translate a/lib", self.document(composer1, "a/lib", status=1))

    def test_invalid_input(self):
        self.call(status=2)
        self.call(HERE / "missing.lock", status=2)
        self.document({"packages": "none"}, status=2)
        self.document({"packages": [{"version": "1.0"}]}, status=2)


if __name__ == "__main__":
    unittest.main()
