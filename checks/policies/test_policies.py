"""Exercise the checker as a command, including its exit codes and output."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
MARKER = "do-not-print-this-label"


class PolicyTests(unittest.TestCase):
    def call(self, argument, status):
        result = subprocess.run(
            [sys.executable, str(HERE / "check.py"), str(argument)],
            capture_output=True, text=True, timeout=10,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, status, output)
        self.assertNotIn(MARKER, output)
        self.assertNotIn("Traceback", output)
        return output

    def document(self, data, status):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / (MARKER + ".json")
            path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
            return self.call(path, status)

    def case(self, rule, expected, observed, status):
        case = {"id": MARKER, "rule": rule, "expected": expected, "observed": observed}
        return self.document({"version": 1, "cases": [case]}, status)

    def test_bundled_examples_and_demo(self):
        self.assertIn("8 matched", self.call(FIXTURES / "matches.json", 0))
        self.assertIn("8 differed", self.call(FIXTURES / "drift.json", 1))
        self.assertIn("8 intentional differences", self.call("--demo", 0))

    def test_caller_matrix_preserves_status(self):
        path = FIXTURES / "callers.json"
        self.assertIn("10 matched, 0 differed", self.call(path, 0))
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual([c["expected"]["status"] for c in data["cases"]],
                         [200, 401, 401, 403, 403, 404, 404, 200, 302, 500])
        data["cases"][5]["observed"]["status"] = 403
        self.assertIn("DIFF  case 6 (caller): status", self.document(data, 1))

    def test_subaccount_can_read_but_cannot_edit(self):
        data = json.loads((FIXTURES / "callers.json").read_text(encoding="utf-8"))
        outcomes = {case["id"]: case["expected"] for case in data["cases"]}
        self.assertEqual(outcomes["read-only-subaccount-read"], {
            "status": 200, "code": "read_allowed", "records": ["atlas"], "writes": [], "events": [],
        })
        self.assertEqual(outcomes["read-only-subaccount"], {
            "status": 403, "code": "edit_forbidden", "records": [], "writes": [], "events": [],
        })

    def test_caller_event_sequence_matters(self):
        expected = {"status": 200, "code": "updated", "records": ["atlas"],
                    "writes": ["atlas.title"], "events": ["project.updated", "summary.refreshed"]}
        reversed_events = {**expected, "events": list(reversed(expected["events"]))}
        self.assertIn("DIFF  case 1 (caller): events", self.case("caller", expected, reversed_events, 1))

    def test_caller_records_business_effects_separately(self):
        denied = {"status": 403, "code": "edit_forbidden", "records": [], "writes": [], "events": []}
        for field in ("records", "writes", "events"):
            output = self.case("caller", denied, {**denied, field: [MARKER]}, 1)
            self.assertIn(f"(caller): {field}", output)
        self.assertIn("(caller): code", self.case("caller", denied, {**denied, "code": MARKER}, 1))

    def test_caller_requires_valid_status_and_code(self):
        valid = {"status": 401, "code": "token_expired", "records": [], "writes": [], "events": []}
        for invalid in [{"status": True}, {"status": "401"}, {"status": 600}, {"code": []}, {"code": " "}]:
            with self.subTest(invalid=invalid):
                self.case("caller", valid, {**valid, **invalid}, 2)

    def test_unordered_fields_preserve_multiplicity(self):
        fields = {"fields": ["title", "year"]}
        self.case("visibility", fields, {"fields": ["year", "title"]}, 0)
        self.case("visibility", fields, {"fields": ["year", "title", "title"]}, 1)

    def test_no_private_labels_in_output(self):
        output = self.case("deletion", {"retained": []}, {"retained": [MARKER]}, 1)
        self.assertIn("case 1 (deletion): retained", output)
        self.case(MARKER, {}, {}, 2)
        self.case("tenant", {"records": []}, {MARKER: []}, 2)
        self.call(FIXTURES / MARKER, 2)

    def test_cache_requires_a_source_per_read(self):
        valid = {"outcomes": ["miss", "hit"], "sources": ["a", "a"]}
        self.case("cache", valid, {"outcomes": ["miss"], "sources": []}, 2)
        self.case("cache", valid, {"outcomes": [MARKER], "sources": ["a"]}, 2)
        changed = dict(valid, sources=["a", "b"])
        self.assertIn("(cache): sources", self.case("cache", valid, changed, 1))

    def test_event_sequence_matters(self):
        self.case("audit", {"events": ["one", "two"]}, {"events": ["two", "one"]}, 1)

    def test_invalid_documents_and_values(self):
        for data in ("{", "null", '{"version":1,"version":1,"cases":[]}',
                     {"version": 1, "cases": []}, {"version": 1, "cases": [None]}):
            with self.subTest(data=data):
                self.document(data, 2)
        for bad in [None, 1, "abc", [" "], [True], [MARKER, {}]]:
            with self.subTest(bad=bad):
                self.case("tenant", {"records": []}, {"records": bad}, 2)

    def test_duplicate_ids_and_wrong_version(self):
        case = {"id": MARKER, "rule": "audit", "expected": {"events": []},
                "observed": {"events": []}}
        self.document({"version": 1, "cases": [case, case]}, 2)
        self.document({"version": True, "cases": [case]}, 2)
        self.document({"version": 2, "cases": [case]}, 2)


if __name__ == "__main__":
    unittest.main()
