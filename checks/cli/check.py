#!/usr/bin/env python3
"""Compare two command-line programs on identical arguments and UTF-8 input."""

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile


def strings(value):
    return isinstance(value, list) and all(isinstance(s, str) and "\0" not in s for s in value)


def read_plan(path):
    plan = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(plan, dict) or set(plan) != {"php", "rust", "cases"}:
        raise ValueError("plan must contain php, rust and cases")
    for side in ("php", "rust"):
        cmd = plan[side]
        if not strings(cmd) or not cmd or not cmd[0]:
            raise ValueError(f"{side} must be a nonempty command array")
        plan[side] = [arg.replace("{root}", str(path.parent)) for arg in cmd]

    if not isinstance(plan["cases"], list) or not plan["cases"]:
        raise ValueError("cases must be a nonempty array")
    seen = set()
    for index, case in enumerate(plan["cases"], 1):
        if not isinstance(case, dict) or set(case) - {"name", "args", "stdin", "expect"}:
            raise ValueError(f"case {index}: use only name, args, stdin and expect")
        name = case.get("name")
        if not isinstance(name, str) or not name.strip() or name in seen:
            raise ValueError(f"case {index}: give each case a unique nonempty name")
        seen.add(name)
        if not strings(case.get("args", [])) or not isinstance(case.get("stdin", ""), str):
            raise ValueError(f"{name}: args must be a string array and stdin a string")
        if "expect" in case:
            expected = case["expect"]
            if (not isinstance(expected, dict) or set(expected) != {"exit", "stdout", "stderr"}
                    or type(expected["exit"]) is not int
                    or not all(isinstance(expected[k], str) for k in ("stdout", "stderr"))):
                raise ValueError(f"{name}: expect needs integer exit and strings stdout, stderr")
    return plan


def run(cmd, data, timeout, label):
    with tempfile.TemporaryDirectory(prefix="cli-check-") as cwd:
        try:
            result = subprocess.run(cmd, cwd=cwd, input=data, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise ValueError(f"{label}: timed out after {timeout:g}s")
        except OSError as exc:
            raise ValueError(f"{label}: cannot start {cmd[0]!r}: {exc}")
        if result.returncode < 0:
            raise ValueError(f"{label}: terminated by signal {-result.returncode}")
        return {"exit": result.returncode, "stdout": result.stdout, "stderr": result.stderr}


def differences(left, right, labels):
    for field, first in left.items():
        second = right[field]
        if first == second:
            continue
        if field == "exit":
            yield f"exit: {labels[0]}={first} {labels[1]}={second}"
        else:
            offset = next((i for i, (a, b) in enumerate(zip(first, second)) if a != b),
                          min(len(first), len(second)))
            yield (f"{field} at byte {offset}: {labels[0]}={first[offset:offset+32]!r} "
                   f"{labels[1]}={second[offset:offset+32]!r}")


def check(plan, timeout):
    failed = 0
    for case in plan["cases"]:
        name, args = case["name"], case.get("args", [])
        data = case.get("stdin", "").encode()
        php = run(plan["php"] + args, data, timeout, f"{name} / PHP")
        rust = run(plan["rust"] + args, data, timeout, f"{name} / Rust")
        issues = list(differences(php, rust, ("PHP", "Rust")))
        if "expect" in case:
            expected = case["expect"].copy()
            for field in ("stdout", "stderr"):
                expected[field] = expected[field].encode()
            issues.extend(differences(expected, php, ("expected", "PHP")))
        print("FAIL" if issues else "PASS", name)
        for issue in issues:
            print("    " + issue)
        failed += bool(issues)
    print(f"{len(plan['cases'])} cases, {failed} failed")
    return int(failed > 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--demo", action="store_true", help="compile and compare the bundled quote programs")
    inputs.add_argument("--plan", type=Path, help="JSON file with commands and cases")
    parser.add_argument("--timeout", type=float, default=5, help="seconds per program per case (default 5)")
    args = parser.parse_args()
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be a positive number of seconds")
    try:
        if args.plan:
            return check(read_plan(args.plan.resolve()), args.timeout)
        here = Path(__file__).resolve().parent
        plan = read_plan(here / "plan.json")
        with tempfile.TemporaryDirectory(prefix="cli-demo-") as build:
            binary = str(Path(build) / "quote")
            compiler = run(["rustc", "--edition=2021", str(here / "quote.rs"), "-o", binary],
                           b"", 60, "demo compiler")
            if compiler["exit"]:
                raise ValueError("rustc failed: " + compiler["stderr"].decode(errors="replace"))
            plan["rust"] = [binary]
            return check(plan, args.timeout)
    except (ValueError, OSError, OverflowError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
