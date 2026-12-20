"""Tests for the inventory draft. They need the PHP CLI, as the tool does."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
COVERAGE = HERE.parent / "coverage" / "check.py"


def run(*args, script=HERE / "check.py"):
    return subprocess.run([sys.executable, str(script), *map(str, args)],
                          capture_output=True, text=True, timeout=60)


class InventoryTests(unittest.TestCase):
    def draft(self, *args, status):
        proc = run("--revision", "warehouse-2", *args)
        self.assertEqual(proc.returncode, status, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        return proc

    def test_demo(self):
        proc = run("--demo")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_keeps_cases_and_reports_drift(self):
        proc = self.draft("--source", FIXTURES / "project", "--routes", FIXTURES / "routes.json",
                          "--previous", FIXTURES / "previous.json", status=1)
        units = json.loads(proc.stdout)["units"]
        self.assertEqual(units["GET /api/shelves/{shelf}"], ["found", "missing shelf", "other account"])
        self.assertEqual(units["PUT /api/shelves/{shelf}"], [])
        self.assertNotIn("HEAD /api/shelves/{shelf}", units)
        self.assertNotIn("method:Warehouse\\Tests\\ShelfTest::testLabel", units)
        self.assertNotIn("method:Warehouse\\Shelf::secret", units)
        self.assertIn("GONE  method:Warehouse\\Shelf::oldName", proc.stderr)
        self.assertNotIn("cli:restock", proc.stderr)
        self.assertIn("17 units: 3 with cases, 14 need cases, 2 no longer found, 0 skipped", proc.stderr)

    def test_completed_inventory_is_stable(self):
        first = json.loads(self.draft("--source", FIXTURES / "project", status=1).stdout)
        for unit in first["units"]:
            first["units"][unit] = ["ordinary"]
        with tempfile.TemporaryDirectory() as tmp:
            previous = Path(tmp) / "inventory.json"
            previous.write_text(json.dumps(first), encoding="utf-8")
            proc = self.draft("--source", FIXTURES / "project", "--previous", previous, status=0)
        self.assertEqual(json.loads(proc.stdout), first)
        self.assertIn("0 need cases, 0 no longer found", proc.stderr)

    def test_skip_patterns_leave_units_out_of_drift(self):
        proc = self.draft("--routes", FIXTURES / "routes.json", "--previous", FIXTURES / "previous.json",
                          "--skip", "* /api/shelves/*", "--skip", "method:*", status=1)
        self.assertEqual(sorted(json.loads(proc.stdout)["units"]),
                         ["GET /", "POST admin.example.test/reindex", "cli:restock"])
        # GET, PUT and PATCH of the shelf route were found and skipped. The previous DELETE
        # and method units match a pattern too, so they are not reported as gone.
        self.assertNotIn("GONE", proc.stderr)
        self.assertIn("3 skipped", proc.stderr)

    def test_symfony_routes(self):
        routes = {"shelf_show": {"path": "/shelves/{id}", "host": "ANY", "method": "GET|HEAD"},
                  "legacy": {"path": "/legacy", "host": "old.example.test", "method": "ANY"}}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "routes.json"
            path.write_text(json.dumps(routes), encoding="utf-8")
            units = json.loads(self.draft("--routes", path, status=1).stdout)["units"]
        self.assertEqual(sorted(units), ["ANY old.example.test/legacy", "GET /shelves/{id}"])

    def test_draft_needs_cases_before_coverage_accepts_it(self):
        proc = self.draft("--routes", FIXTURES / "routes.json", status=1)
        with tempfile.TemporaryDirectory() as tmp:
            inventory, evidence = Path(tmp) / "inventory.json", Path(tmp) / "evidence.json"
            inventory.write_text(proc.stdout, encoding="utf-8")
            evidence.write_text('{"units": {}}', encoding="utf-8")
            coverage = run(inventory, evidence, script=COVERAGE)
        self.assertEqual(coverage.returncode, 2)
        self.assertIn("list at least one required case", coverage.stdout + coverage.stderr)

    def test_invalid_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIn("give --source", run("--revision", "r1").stderr)
            self.assertIn("give --revision", run("--routes", FIXTURES / "routes.json").stderr)
            self.assertEqual(run("--revision", "r1", "--source", root).returncode, 2)
            (root / "composer.json").write_text('{"autoload": {"psr-4": {"A\\\\": "src/"}}}', encoding="utf-8")
            self.assertIn("does not exist", self.draft("--source", root, status=2).stderr)
            (root / "src").mkdir()
            (root / "src" / "Broken.php").write_text("<?php\nclass Broken {\n", encoding="utf-8")
            self.assertIn("Broken.php:3", self.draft("--source", root, status=2).stderr)
            (root / "routes.json").write_text('[{"uri": "x"}]', encoding="utf-8")
            self.assertIn("needs a method", self.draft("--routes", root / "routes.json", status=2).stderr)


if __name__ == "__main__":
    if not shutil.which("php"):
        sys.exit("PHP CLI is required")
    unittest.main()
