#!/usr/bin/env python3
"""Check migration evidence against a PHP revision and its required cases."""

import argparse
import json
from pathlib import Path
import sys


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc


def fields(obj, required, where):
    if not isinstance(obj, dict) or set(obj) != set(required):
        raise ValueError(f"{where}: expected exactly {', '.join(required)}")


def label(value, where):
    if not isinstance(value, str) or not value or value != value.strip() or not value.isprintable():
        raise ValueError(f"{where}: expected a nonempty printable string without outer spaces")


def validate(inventory, evidence):
    fields(inventory, ["php_revision", "units"], "inventory")
    fields(evidence, ["units"], "evidence")
    label(inventory["php_revision"], "inventory.php_revision")
    units = inventory["units"]
    if not isinstance(units, dict) or not units:
        raise ValueError("inventory.units must be a nonempty object")
    for unit, cases in units.items():
        label(unit, "inventory unit")
        if not isinstance(cases, list) or not cases:
            raise ValueError(f"{unit}: list at least one required case")
        for case in cases:
            label(case, f"{unit} case")
        if len(set(cases)) != len(cases):
            raise ValueError(f"{unit}: repeated case name")

    if not isinstance(evidence["units"], dict):
        raise ValueError("evidence.units must be an object")
    for unit, result in evidence["units"].items():
        if unit not in units:
            raise ValueError(f"undeclared unit {unit!r}")
        fields(result, ["php_revision", "handler", "cases"], unit)
        label(result["php_revision"], f"{unit}.php_revision")
        if result["handler"] not in ("php", "rust"):
            raise ValueError(f"{unit}: handler must be php or rust")
        if not isinstance(result["cases"], dict):
            raise ValueError(f"{unit}: cases must map names to results")
        required = set(units[unit])
        for case, status in result["cases"].items():
            if case not in required:
                raise ValueError(f"{unit}: undeclared case {case!r}")
            if status not in ("pass", "fail", "skip"):
                raise ValueError(f"{unit} / {case}: expected pass, fail or skip")


def assess(inventory, evidence):
    validate(inventory, evidence)
    revision = inventory["php_revision"]
    gaps = {}
    for unit, required in inventory["units"].items():
        result = evidence["units"].get(unit)
        if result is None:
            gaps[unit] = [("MISSING", "no evidence for this unit")]
            continue
        issues = []
        if result["php_revision"] != revision:
            issues.append(("STALE", f"tested {result['php_revision']}, need {revision}"))
        if result["handler"] == "php":
            issues.append(("FALLBACK", "PHP handled the candidate run"))
        for case in required:
            status = result["cases"].get(case)
            if status != "pass":
                code = {None: "MISSING", "fail": "FAILED", "skip": "SKIPPED"}[status]
                issues.append((code, case))
        if issues:
            gaps[unit] = issues
    return gaps


def report(inventory, evidence):
    gaps = assess(inventory, evidence)
    for unit, issues in gaps.items():
        for code, detail in issues:
            print(f"{code}  {unit}  |  {detail}")
    count = len(inventory["units"])
    print(f"{count - len(gaps)}/{count} units covered at PHP revision {inventory['php_revision']}")
    return gaps


def demo():
    folder = Path(__file__).resolve().parent / "fixtures"
    inventory = read_json(folder / "inventory.json")
    print("Complete example")
    complete = report(inventory, read_json(folder / "complete.json"))
    print("\nIncomplete example (expected gaps)")
    gaps = report(inventory, read_json(folder / "gaps.json"))
    codes = [code for issues in gaps.values() for code, _ in issues]
    expected = ["FAILED", "FALLBACK", "MISSING", "MISSING", "SKIPPED", "STALE"]
    if complete or len(gaps) != 4 or sorted(codes) != expected:
        raise ValueError("demo did not produce the expected results")
    print("\nDemo passed. The checker accepted the complete run and flagged all six gaps.")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="verify both bundled examples")
    parser.add_argument("inventory", nargs="?", type=Path)
    parser.add_argument("evidence", nargs="?", type=Path)
    args = parser.parse_args()
    try:
        if args.demo:
            if args.inventory or args.evidence:
                parser.error("use --demo on its own")
            return demo()
        if not args.inventory or not args.evidence:
            parser.error("supply inventory.json and evidence.json or use --demo")
        return int(bool(report(read_json(args.inventory), read_json(args.evidence))))
    except (OSError, ValueError, RecursionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
