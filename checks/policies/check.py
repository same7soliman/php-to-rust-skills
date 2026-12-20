"""Compare declared application outcomes in a local JSON file. Python 3.9+."""

import json
import sys
from collections import Counter
from pathlib import Path


# Collection order matters for reads and audit events. All other collections
# count duplicates but allow the storage engine to return rows in any order.
RULES = {
    "caller": {"status": "status", "code": "label", "records": "bag",
               "writes": "bag", "events": "sequence"},
    "tenant": {"records": "bag"},
    "visibility": {"fields": "bag"},
    "export": {"cells": "bag"},
    "deletion": {"retained": "bag"},
    "logs": {"plain": "bag", "redacted": "bag"},
    "cache": {"outcomes": "sequence", "sources": "sequence"},
    "audit": {"events": "sequence"},
}
USAGE = "Usage: python3 check.py --demo | FILE.json"


class Invalid(Exception):
    """An input error whose message contains only trusted schema labels."""


def require(valid, message):
    if not valid:
        raise Invalid(message)


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def exact_keys(obj, keys, where):
    require(isinstance(obj, dict) and set(obj) == set(keys),
            f"{where} must contain exactly {', '.join(keys)}")


def label(value):
    return isinstance(value, str) and bool(value.strip())


def normalize(rule, outcome, where):
    schema = RULES[rule]
    exact_keys(outcome, schema, where)
    result = {}
    for field, kind in schema.items():
        values = outcome[field]
        if kind == "status":
            require(type(values) is int and 100 <= values <= 599,
                    f"{where}.{field} must be an integer HTTP status")
            result[field] = values
            continue
        if kind == "label":
            require(label(values), f"{where}.{field} must be a nonblank label")
            result[field] = values
            continue
        require(isinstance(values, list) and all(label(v) for v in values),
                f"{where}.{field} must be a list of nonblank labels")
        result[field] = Counter(values) if kind == "bag" else values
    if rule == "cache":
        hits = outcome["outcomes"]
        require(len(hits) == len(outcome["sources"]) > 0,
                f"{where} needs one outcome and source per read")
        require(all(hit in ("hit", "miss") for hit in hits),
                f"{where}.outcomes accepts only hit or miss")
    return result


def read_cases(path):
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    exact_keys(data, ("version", "cases"), "document")
    require(type(data["version"]) is int and data["version"] == 1, "expected version 1")
    cases = data["cases"]
    require(isinstance(cases, list) and cases, "cases must be a nonempty list")
    ids = set()
    for i, case in enumerate(cases, 1):
        where = f"case {i}"
        exact_keys(case, ("id", "rule", "expected", "observed"), where)
        require(label(case["id"]) and case["id"] not in ids,
                f"{where} needs a unique, nonblank id")
        ids.add(case["id"])
        rule = case["rule"]
        require(label(rule) and rule in RULES, f"{where} has an unknown rule")
        for side in ("expected", "observed"):
            case[side] = normalize(rule, case[side], f"{where}.{side}")
    return cases


def differences(cases):
    issues = []
    for i, case in enumerate(cases, 1):
        rule = case["rule"]
        changed = [field for field in RULES[rule]
                   if case["expected"][field] != case["observed"][field]]
        if changed:
            issues.append((i, rule, changed))
    return issues


def demo():
    folder = Path(__file__).resolve().parent / "fixtures"
    matches = read_cases(folder / "matches.json")
    drift = read_cases(folder / "drift.json")
    require(Counter(c["rule"] for c in matches) == Counter(RULES.keys()),
            "demo requires one case per rule")
    require([(c["id"], c["rule"], c["expected"]) for c in matches] ==
            [(c["id"], c["rule"], c["expected"]) for c in drift],
            "demo expectations must be identical")
    issues = differences(drift)
    if differences(matches) or len(issues) != len(matches):
        print("FAIL  demo did not reproduce the expected results")
        return 1
    for _, rule, changed in issues:
        print(f"PASS  {rule}: detected drift in {', '.join(changed)}")
    print(f"Demo passed. {len(matches)} matching cases and {len(issues)} intentional differences.")
    return 0


def main(args):
    if args in (["--help"], ["-h"]):
        print(USAGE)
        return 0
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        if args[0] == "--demo":
            return demo()
        cases = read_cases(Path(args[0]))
        issues = differences(cases)
    except Invalid as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError, RecursionError):
        print("Cannot read input as UTF-8 JSON.", file=sys.stderr)
        return 2
    for i, rule, changed in issues:
        print(f"DIFF  case {i} ({rule}): {', '.join(changed)}")
    print(f"{len(cases) - len(issues)} matched, {len(issues)} differed")
    return int(bool(issues))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
