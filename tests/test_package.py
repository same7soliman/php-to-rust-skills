"""Exercise the offline package helper from outside a project."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "package.py"


class PackageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def create(self, out="catalog-briefs", unit="Export catalog", revision="demo-v1", status=0):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--unit", unit, "--revision", revision, "--out", out],
            cwd=self.root, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, status, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return self.root / out

    def test_only_three_filled_templates(self):
        output = self.create()
        self.assertEqual(list(self.root.iterdir()), [output])
        self.assertEqual({item.name for item in output.iterdir()},
                         {"brief.txt", "fix.txt", "review.txt"})
        for path in output.iterdir():
            text = path.read_text(encoding="utf-8")
            self.assertIn("Export catalog", text)
            self.assertIn("demo-v1", text)
            self.assertNotIn("{unit}", text)
            self.assertNotIn("{revision}", text)

    def test_labels_are_literal(self):
        label = "Catalog {revision} — été"
        output = self.create("team notes/first unit", unit=label)
        self.assertIn(label, (output / "brief.txt").read_text(encoding="utf-8"))

    def test_existing_output_unchanged(self):
        output = self.create()
        note = output / "brief.txt"
        note.write_text("Reviewed", encoding="utf-8")
        self.create(status=2)
        self.assertEqual(note.read_text(encoding="utf-8"), "Reviewed")

    def test_existing_empty_directory_and_file_rejected(self):
        empty = self.root / "empty"
        empty.mkdir()
        self.create("empty", status=2)
        self.assertFalse(list(empty.iterdir()))
        note = self.root / "note"
        note.write_text("Keep", encoding="utf-8")
        self.create("note", status=2)
        self.assertEqual(note.read_text(encoding="utf-8"), "Keep")

    def test_invalid_labels_leave_no_directory(self):
        self.create(unit="   ", status=2)
        self.create(revision="first\nsecond", status=2)
        self.assertFalse(list(self.root.iterdir()))


if __name__ == "__main__":
    unittest.main()
