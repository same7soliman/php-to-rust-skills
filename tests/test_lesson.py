"""Exercise the contribution workflow without running Git or contacting GitHub."""

from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("lesson", ROOT / "scripts" / "lesson.py")
lesson = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(lesson)
UPSTREAM = "same7soliman/php-to-rust-skills"
PULLS = f"repos/{UPSTREAM}/pulls"
BRANCH = "lesson/empty-list"
BASE, HEAD = "a" * 40, "b" * 40
TITLE = "Check empty lists in API responses"


class LessonTests(unittest.TestCase):
    def setUp(self):
        template = (ROOT / ".github/pull_request_template.md").read_text(encoding="utf-8")
        self.body = re.sub(r"<!--.*?-->", "Synthetic example.", template, flags=re.S)
        self.body = self.body.replace("- [ ]", "- [x]")
        self.user = "contributor"
        self.parent = UPSTREAM
        self.open_prs = []
        self.actions = []
        self.git = {
            "remote get-url origin": f"https://github.com/{UPSTREAM}.git",
            "branch --show-current": BRANCH,
            "status --porcelain": "",
            "rev-parse HEAD^": BASE,
            "rev-parse origin/main": BASE,
            "rev-list --parents -n 1 HEAD": f"{HEAD} {BASE}",
            "diff --check origin/main HEAD": "",
            "diff --name-only --no-renames origin/main HEAD": "references/traps.md",
            "rev-parse HEAD": HEAD,
        }

    def fake_run(self, *args, data=None):
        if args[0] == "git" and args[1] != "push":
            command = " ".join(args[1:])
            self.assertIn(command, self.git)
            return self.git[command]
        self.actions.append(args)
        if args == ("gh", "api", "user", "--jq", ".login"):
            return self.user
        if args == ("gh", "api", f"repos/{self.user}/php-to-rust-skills", "--jq", ".parent.full_name"):
            return self.parent
        if args[:4] == ("gh", "api", "--method", "GET"):
            return json.dumps(self.open_prs)
        if args[:2] == ("git", "push"):
            return ""
        if args == ("gh", "api", "--method", "POST", PULLS, "--input", "-"):
            self.payload = json.loads(data)
            return json.dumps({"html_url": "https://example.org/pr/42"})
        self.fail(f"Unexpected action {args!r}")

    def invoke(self, submit=True):
        with tempfile.TemporaryDirectory() as folder:
            body = Path(folder) / "lesson.md"
            body.write_text(self.body, encoding="utf-8")
            argv = ["lesson.py", "--title", TITLE, "--body", str(body)]
            if submit:
                argv.append("--submit")
            log = io.StringIO()
            with patch.object(sys, "argv", argv), patch.object(lesson, "run", self.fake_run), \
                    patch.object(lesson.subprocess, "run", side_effect=AssertionError("real subprocess")), \
                    redirect_stdout(log), redirect_stderr(log):
                code = lesson.main()
            self.output = log.getvalue()
            return code

    def test_local_review_never_publishes(self):
        self.assertEqual(self.invoke(submit=False), 0, self.output)
        self.assertIn("references/traps.md", self.output)
        self.assertEqual(self.actions, [])

    def test_patch_error_includes_git_location(self):
        with patch.object(lesson.subprocess, "run") as command:
            command.return_value.returncode = 2
            command.return_value.stdout = "guides/cli.md:38: new blank line at EOF.\n"
            with self.assertRaisesRegex(ValueError, "guides/cli.md:38"):
                lesson.run("git", "diff", "--check", "origin/main", "HEAD")

    def test_incomplete_template_stops_before_github(self):
        complete = self.body
        for body in [complete.replace("Synthetic example.", "<!-- still blank -->", 1),
                     complete.replace("I have permission", "I may not have permission"),
                     complete.replace("- [x]", "- [ ]", 1)]:
            with self.subTest(body=body):
                self.body = body
                self.assertEqual(self.invoke(), 2, self.output)
                self.assertEqual(self.actions, [])

    def test_unrelated_changes_stop_before_github(self):
        clean = self.git.copy()
        for key, value in [("status --porcelain", "?? notes.txt"),
                           ("branch --show-current", "main"),
                           ("remote get-url origin", "https://example.org/app.git"),
                           ("diff --name-only --no-renames origin/main HEAD", "references/traps.md\napp.php"),
                           ("rev-parse HEAD^", "c" * 40)]:
            with self.subTest(key=key):
                self.git = {**clean, key: value}
                self.assertEqual(self.invoke(), 2, self.output)
                self.assertEqual(self.actions, [])

    def test_wrong_fork_stops_before_push(self):
        self.parent = "somebody/another-project"
        self.assertEqual(self.invoke(), 2, self.output)
        self.assertEqual(len(self.actions), 2)
        self.assertEqual(self.actions[-1][2], "repos/contributor/php-to-rust-skills")

    def test_existing_pr_stops_before_push(self):
        self.open_prs = [{"html_url": "https://example.org/pr/7"}]
        self.assertEqual(self.invoke(), 0, self.output)
        self.assertIn("https://example.org/pr/7", self.output)
        self.assertEqual(len(self.actions), 3)
        self.assertEqual(self.actions[-1][2:5], ("--method", "GET", PULLS))

    def test_owner_and_fork_push_only_reviewed_commit_then_open_pr(self):
        for user in ("same7soliman", "contributor"):
            with self.subTest(user=user):
                self.actions.clear()
                self.user = user
                self.assertEqual(self.invoke(), 0, self.output)
                target = f"{user}/php-to-rust-skills"
                head = f"{user}:{BRANCH}"
                expected = [("gh", "api", "user", "--jq", ".login")]
                if user == "contributor":
                    expected.append(("gh", "api", f"repos/{target}", "--jq", ".parent.full_name"))
                expected.extend([
                    ("gh", "api", "--method", "GET", PULLS, "-f", f"head={head}",
                     "-f", "base=main", "-f", "state=open"),
                    ("git", "push", f"https://github.com/{target}.git", f"{HEAD}:refs/heads/{BRANCH}"),
                    ("gh", "api", "--method", "POST", PULLS, "--input", "-"),
                ])
                self.assertEqual(self.actions, expected)
                self.assertEqual(self.payload, {"head": head, "base": "main", "title": TITLE, "body": self.body})
                self.assertIn("https://example.org/pr/42", self.output)


if __name__ == "__main__":
    unittest.main()
