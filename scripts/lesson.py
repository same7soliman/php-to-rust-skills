#!/usr/bin/env python3
"""Review an isolated skill contribution locally. Only --submit contacts GitHub."""
import argparse
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

UPSTREAM = "same7soliman/php-to-rust-skills"
ORIGIN = f"https://github.com/{UPSTREAM}.git"
SECTIONS = ("Missing guidance", "Minimal reproduction", "Skill change", "Regression evidence")
ALLOWED = {"guides", "references", "checks", "scripts", "tests"}
ROOT = Path(__file__).resolve().parents[1]


def run(*args, data=None):
    proc = subprocess.run(args, input=data, cwd=ROOT, text=True, stdout=subprocess.PIPE)
    if proc.returncode:
        if args[:3] == ("git", "diff", "--check") and proc.stdout:
            raise ValueError(f"Fix the patch formatting before submission:\n{proc.stdout.rstrip()}")
        raise ValueError(f"{args[0]} {args[1]} failed. Review the message above.")
    return proc.stdout.strip()


def review_body(body):
    text = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    sections = re.split(r"(?m)^## ([^\n]+)\n", text)
    contents = dict(zip(sections[1::2], sections[2::2]))
    for heading in SECTIONS:
        if not contents.get(heading, "").strip():
            raise ValueError(f"Complete the section '{heading}'.")
    template = (ROOT / ".github/pull_request_template.md").read_text(encoding="utf-8")
    required = re.findall(r"(?m)^- \[ \] (.+)$", template)
    checks = contents.get("Publication review", "")
    confirmed = re.findall(r"(?m)^- \[[xX]\] (.+)$", checks)
    if not required or confirmed != required or "- [ ]" in checks:
        raise ValueError("Review and check all three publication statements.")


def review_branch():
    if run("git", "remote", "get-url", "origin") != ORIGIN:
        raise ValueError(f"Use a separate skill checkout cloned from {ORIGIN}.")
    branch = run("git", "branch", "--show-current")
    if not re.fullmatch(r"lesson/[a-z0-9][a-z0-9-]*", branch):
        raise ValueError("Use a branch named lesson/<public-short-name>.")
    if run("git", "status", "--porcelain"):
        raise ValueError("Review uncommitted files. Submit only from a clean skill checkout.")
    if run("git", "rev-parse", "HEAD^") != run("git", "rev-parse", "origin/main"):
        raise ValueError("Prepare one focused commit directly on origin/main.")
    if len(run("git", "rev-list", "--parents", "-n", "1", "HEAD").split()) != 2:
        raise ValueError("A lesson cannot include a merge commit.")
    run("git", "diff", "--check", "origin/main", "HEAD")
    files = run("git", "diff", "--name-only", "--no-renames", "origin/main", "HEAD").splitlines()
    if not files:
        raise ValueError("There is no skill change to submit.")
    for path in files:
        item = PurePosixPath(path)
        if path != "SKILL.md" and (item.parts[0] not in ALLOWED or any(p.startswith(".") for p in item.parts)):
            raise ValueError("Unexpected path. Review the diff in a clean skill checkout.")
        if (ROOT / path).is_symlink():
            raise ValueError("Do not submit symbolic links.")
    print(f"{branch} | {len(files)} changed files")
    for name in files:
        print(f"  {name}")
    return branch, run("git", "rev-parse", "HEAD")


def submit(branch, commit, title, body):
    user = run("gh", "api", "user", "--jq", ".login")
    if not re.fullmatch(r"[a-zA-Z0-9-]+", user):
        raise ValueError("Check the active GitHub account.")
    owner, repo = UPSTREAM.split("/")
    target = f"{user}/{repo}"
    if user != owner:
        parent = run("gh", "api", f"repos/{target}", "--jq", ".parent.full_name")
        if parent != UPSTREAM:
            raise ValueError("The destination must be a fork of the original skill.")
    head = f"{user}:{branch}"
    prs = json.loads(run("gh", "api", "--method", "GET", f"repos/{UPSTREAM}/pulls",
                         "-f", f"head={head}", "-f", "base=main", "-f", "state=open"))
    if prs:
        print("Existing PR, no changes pushed:", prs[0]["html_url"])
        return
    remote = f"https://github.com/{target}.git"
    print(f"Publishing the reviewed commit to {target} on {branch}.", flush=True)
    run("git", "push", remote, f"{commit}:refs/heads/{branch}")
    payload = dict(head=head, base="main", title=title, body=body)
    result = run("gh", "api", "--method", "POST", f"repos/{UPSTREAM}/pulls",
                 "--input", "-", data=json.dumps(payload))
    print("Opened for owner review:", json.loads(result)["html_url"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--title", required=True)
    parser.add_argument("--body", required=True, type=Path, help="Completed Markdown PR template")
    parser.add_argument("--submit", action="store_true",
                        help="After permission, push the reviewed branch and open a public PR")
    args = parser.parse_args()
    try:
        if not args.title.strip() or "\n" in args.title:
            raise ValueError("Give the change a one-line public title.")
        body = args.body.read_text(encoding="utf-8")
        review_body(body)
        branch, commit = review_branch()
        if args.submit:
            submit(branch, commit, args.title, body)
        else:
            print("Local structure checks passed. Inspect the full patch and PR text before sharing.")
    except (OSError, ValueError, KeyError) as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
