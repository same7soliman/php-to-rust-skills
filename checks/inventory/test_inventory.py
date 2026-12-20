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
        self.assertEqual(units["HEAD /api/shelves/{shelf}"], [])
        self.assertNotIn("method:Warehouse\\Tests\\ShelfTest::testLabel", units)
        self.assertNotIn("method:Warehouse\\Shelf::secret", units)
        self.assertIn("GONE  method:Warehouse\\Shelf::oldName", proc.stderr)
        self.assertNotIn("cli:restock", proc.stderr)
        self.assertIn("19 units: 3 with cases, 16 need cases, 2 no longer found, 0 skipped", proc.stderr)

    def test_mixed_inventory_requires_both_inputs_before_reporting_removals(self):
        for flag, fixture, missing in (("--source", "project", "--routes"),
                                       ("--routes", "routes.json", "--source")):
            with self.subTest(missing=missing):
                proc = self.draft(flag, FIXTURES / fixture, "--previous", FIXTURES / "previous.json", status=2)
                self.assertIn(missing, proc.stderr)
                self.assertNotIn("GONE", proc.stderr)
                self.assertEqual(proc.stdout, "")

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
                         ["GET /", "HEAD /", "POST admin.example.test/reindex", "cli:restock"])
        # GET, HEAD, PUT and PATCH of the shelf route were found and skipped. The previous DELETE
        # and method units match a pattern too, so they are not reported as gone.
        self.assertNotIn("GONE", proc.stderr)
        self.assertIn("4 skipped", proc.stderr)

    def test_symfony_routes(self):
        routes = {"shelf_show": {"path": "/shelves/{id}", "host": "ANY", "method": "GET|HEAD"},
                  "legacy": {"path": "/legacy", "host": "old.example.test", "method": "ANY"}}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "routes.json"
            path.write_text(json.dumps(routes), encoding="utf-8")
            units = json.loads(self.draft("--routes", path, status=1).stdout)["units"]
        self.assertEqual(sorted(units), ["ANY old.example.test/legacy", "GET /shelves/{id}", "HEAD /shelves/{id}"])

    def test_extension_methods_are_classified_during_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            routes, old = Path(tmp) / "routes.json", Path(tmp) / "old.json"
            methods = ["VERSION-CONTROL", "M-SEARCH", "READ2", "X!#$%&'*+.^_`~"]
            routes.write_text(json.dumps([{"method": "|".join(methods), "uri": "items"}]), encoding="utf-8")
            inventory = json.loads(self.draft("--routes", routes, status=1).stdout)
            self.assertEqual(set(inventory["units"]), {m + " /items" for m in methods})
            for unit in inventory["units"]:
                inventory["units"][unit] = ["ordinary"]
            old.write_text(json.dumps(inventory), encoding="utf-8")
            partial = self.draft("--source", FIXTURES / "project", "--previous", old, status=2)
            self.assertIn("--routes", partial.stderr)
            routes.write_text('[{"method":"read2","uri":"items"}]', encoding="utf-8")
            refreshed = self.draft("--routes", routes, "--previous", old, status=1)
            self.assertEqual(json.loads(refreshed.stdout)["units"], {"READ2 /items": ["ordinary"]})
            self.assertIn("GONE  VERSION-CONTROL /items", refreshed.stderr)
            self.assertIn("GONE  M-SEARCH /items", refreshed.stderr)

    def test_manual_uppercase_label_survives_source_and_mixed_refresh(self):
        manual = {"CLI reconcile stock": ["count discrepancies"]}
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "old.json"
            old.write_text(json.dumps({"php_revision": "r1", "units": manual}), encoding="utf-8")
            args = ("--source", FIXTURES / "project", "--previous", old)
            source = self.draft(*args, status=1)
            self.assertEqual(json.loads(source.stdout)["units"]["CLI reconcile stock"], ["count discrepancies"])

            route = "M-SEARCH stock.example.test/items"
            old.write_text(json.dumps({"php_revision": "r1", "units": {**manual, route: ["lookup"]}}),
                           encoding="utf-8")
            self.assertIn("--routes", self.draft(*args, status=2).stderr)
            mixed = self.draft(*args, "--routes", FIXTURES / "routes.json", status=1)
            self.assertEqual(json.loads(mixed.stdout)["units"]["CLI reconcile stock"], ["count discrepancies"])
            self.assertIn("GONE  " + route, mixed.stderr)
            self.assertNotIn("GONE  CLI reconcile stock", mixed.stderr)

    def test_explicit_head_and_manual_skip(self):
        with tempfile.TemporaryDirectory() as tmp:
            routes, old = Path(tmp) / "routes.json", Path(tmp) / "old.json"
            routes.write_text(json.dumps([{"method": "HEAD", "uri": "status"},
                                          {"method": "GET|HEAD", "uri": "items"}]), encoding="utf-8")
            old.write_text(json.dumps({"php_revision": "r1", "units": {
                "GET /items": ["list"], "HEAD /items": ["no body", "denied"], "HEAD /status": ["healthy"],
                "cli:stock": ["empty"], "worker:restock": ["retry"]}}), encoding="utf-8")
            proc = self.draft("--routes", routes, "--previous", old, "--skip", "cli:*", status=0)
            self.assertEqual(json.loads(proc.stdout)["units"], {
                "GET /items": ["list"], "HEAD /items": ["no body", "denied"], "HEAD /status": ["healthy"],
                "worker:restock": ["retry"]})
            self.assertIn("1 skipped", proc.stderr)
            self.assertNotIn("GONE", proc.stderr)

    def test_reference_returns_and_classmap_globs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "composer.json").write_text(json.dumps({"autoload": {
                "classmap": ["modules/*/src/"],
                "exclude-from-classmap": ["/modules/*/src/Tests/"]}}), encoding="utf-8")
            for module in ("A", "B"):
                src = root / "modules" / module / "src"
                (src / "Tests").mkdir(parents=True)
                (src / "Tools.php").write_text(
                    f"<?php namespace {module}; "
                    "function &lookup() {static $x; return $x;} "
                    "class Box { public function &access() {return $this->x;} }", encoding="utf-8")
                (src / "Tests" / "Ignored.php").write_text("<?php class Ignored {}", encoding="utf-8")
            result = self.draft("--source", root, status=1)
            self.assertEqual(sorted(json.loads(result.stdout)["units"]), [
                "function:A\\lookup", "function:B\\lookup", "method:A\\Box::access", "method:B\\Box::access"])

    def test_empty_psr_directory_maps_to_root_without_dependencies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Local.php").write_text("<?php class Local {}", encoding="utf-8")
            (root / "src").mkdir()
            (root / "src" / "Nested.php").write_text("<?php class Nested {}", encoding="utf-8")
            (root / "vendor" / "lib").mkdir(parents=True)
            (root / "vendor" / "lib" / "Vendor.php").write_text("<?php class Dependency {}", encoding="utf-8")
            for kind in ("psr-0", "psr-4"):
                for target in ("", ["src/", ""]):
                    with self.subTest(kind=kind, target=target):
                        composer = {"autoload": {kind: {"": target}}}
                        (root / "composer.json").write_text(json.dumps(composer), encoding="utf-8")
                        result = self.draft("--source", root, status=1)
                        self.assertEqual(sorted(json.loads(result.stdout)["units"]),
                                         ["class:Local", "class:Nested"])
            for kind in ("classmap", "files", "exclude-from-classmap"):
                with self.subTest(kind=kind):
                    composer = {"autoload": {"psr-4": {"": "src/"}, kind: [""]}}
                    (root / "composer.json").write_text(json.dumps(composer), encoding="utf-8")
                    self.draft("--source", root, status=2)

    def test_invalid_composer_containers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for composer in ([], {"autoload": []}, {"autoload": {"psr-4": {"App\\": 42}}},
                             {"autoload": {"psr-0": {"App": {"src": []}}}},
                             {"autoload": {"classmap": "src"}}, {"autoload": {"files": None}},
                             {"autoload": {"exclude-from-classmap": "/Tests/"}}):
                with self.subTest(composer=composer):
                    (root / "composer.json").write_text(json.dumps(composer), encoding="utf-8")
                    self.draft("--source", root, status=2)

    def test_invalid_routes_and_previous_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            routes, old = Path(tmp) / "routes.json", Path(tmp) / "old.json"
            for data in ([], {}, [None], {"route": []}, [{"method": "", "uri": "x"}],
                         [{"method": "GET|", "uri": "x"}], [{"method": "GET", "uri": "x", "domain": []}],
                         [{"method": "G/ET", "uri": "x"}], [{"method": "GET||HEAD", "uri": "x"}],
                         [{"method": "\u00df", "uri": "x"}]):
                with self.subTest(data=data):
                    routes.write_text(json.dumps(data), encoding="utf-8")
                    self.draft("--routes", routes, status=2)
            routes.write_text('[{"method":"GET","uri":"x"}]', encoding="utf-8")
            self.draft("--routes", routes, "--skip", "*", status=2)
            for cases in ([False], [" "], ["same", "same"], [{}]):
                with self.subTest(cases=cases):
                    old.write_text(json.dumps({"php_revision": "r1", "units": {"GET /x": cases}}),
                                   encoding="utf-8")
                    self.draft("--routes", routes, "--previous", old, status=2)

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
