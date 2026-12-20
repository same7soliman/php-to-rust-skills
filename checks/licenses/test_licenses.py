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
        for name, kind in (("acme/pdf", "review source and linking terms"),
                           ("acme/report", "review distribution and integration terms"),
                           ("acme/billing", "confirm permission"), ("acme/mystery", "review the original license")):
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

    def test_grouping_and_precedence(self):
        cases = [
            ("(MIT OR Apache-2.0) AND GPL-3.0-only", "strong copyleft", "MIT and GPL-3.0-only"),
            ("((MIT or GPL-2.0-only) and MPL-2.0)", "weak copyleft", "MIT and MPL-2.0"),
            ("MIT AND (MPL-2.0 OR Apache-2.0)", "notice", "MIT and Apache-2.0"),
            ("GPL-3.0-only AND MIT OR ISC", "notice", "ISC"),
            ("MIT OR Apache-2.0 AND GPL-3.0-only", "notice", "MIT"),
            ("MIT AND LicenseRef-Local", "unknown", "MIT and LicenseRef-Local"),
        ]
        for expression, kind, selected in cases:
            with self.subTest(expression=expression):
                package = {"name": "a/lib", "license": [expression]}
                out = self.document([package], "a/lib", status=int(kind != "notice"))
                self.assertIn(f"{kind:<16} a/lib  ?  {selected}\n", out)

    def test_unsupported_expressions_keep_the_whole_declaration(self):
        for expression in ("(MIT OR Apache-2.0", "MIT OR", "MIT AND ()", "MIT OR GPL-2.0-only)",
                           "MIT OR GPL-2.0-only WITH Classpath-exception-2.0", "GPL-Custom"):
            with self.subTest(expression=expression):
                package = {"name": "a/lib", "license": expression}
                out = self.document([package], "a/lib", status=1)
                self.assertIn(f"unknown          a/lib  ?  {expression}\n", out)
                self.assertIn("FLAG  translate a/lib", out)

    def test_invalid_dev_names(self):
        for dev in (None, "a/lib", {}, [42], [{}], [""], [" "]):
            with self.subTest(dev=dev):
                data = {"packages": [{"name": "a/lib"}], "dev-package-names": dev}
                self.assertIn("dev-package-names", self.document(data, status=2))

    def test_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "composer.lock"
            for raw in ('{"packages":', '{"packages":[],"extra":NaN}', '{"packages":[],"packages":[]}'):
                with self.subTest(raw=raw):
                    path.write_text(raw, encoding="utf-8")
                    self.assertIn("Invalid input", self.call(path, status=2))

    def test_invalid_input(self):
        self.call(status=2)
        self.call(HERE / "missing.lock", status=2)
        self.document({"packages": "none"}, status=2)
        self.document({"packages": [{"version": "1.0"}]}, status=2)
        self.document({"packages": [{"name": " "}]}, status=2)
        self.document({"packages": [{"name": "a/lib"}, {"name": "a/lib"}]}, status=2)


if __name__ == "__main__":
    unittest.main()
