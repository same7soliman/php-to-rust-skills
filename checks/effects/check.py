"""Compare final state and logical effects after a synthetic retry scenario."""

import json
import sys
from collections import Counter
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_keys(items):
    obj = dict(items)
    require(len(obj) == len(items), "duplicate JSON key")
    return obj


def shape(obj, keys, where):
    require(isinstance(obj, dict) and set(obj) == set(keys),
            f"{where} requires exactly {', '.join(keys)}")


def canonical(value):
    # Keep true, 1, 1.0 and "1" distinct, even in nested records.
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def snapshot(value, ordered, where):
    shape(value, ("state", "effects"), where)
    require(isinstance(value["state"], dict), f"{where}.state must be an object")
    events = value["effects"]
    require(isinstance(events, list), f"{where}.effects must be an array")
    for event in events:
        require(isinstance(event, dict) and isinstance(event.get("kind"), str)
                and event["kind"].strip(), f"{where} needs a nonblank kind on every effect")
    items = [canonical(event) for event in events]
    return {"state": canonical(value["state"]),
            "effects": items if ordered else Counter(items)}


def compare(path):
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    shape(data, ("version", "cases"), "document")
    require(type(data["version"]) is int and data["version"] == 1, "expected version 1")
    cases = data["cases"]
    require(isinstance(cases, list) and cases, "cases must be a nonempty array")
    seen, issues = set(), []
    for number, case in enumerate(cases, 1):
        where = f"case {number}"
        shape(case, ("id", "ordered", "expected", "php", "rust"), where)
        key, ordered = case["id"], case["ordered"]
        require(isinstance(key, str) and key.strip() and key not in seen,
                f"{where} needs a unique nonblank id")
        seen.add(key)
        require(type(ordered) is bool, f"{where}.ordered must be a boolean")
        values = {side: snapshot(case[side], ordered, f"{where}.{side}")
                  for side in ("expected", "php", "rust")}
        for field in ("state", "effects"):
            php, rust = values["php"][field], values["rust"][field]
            expected = values["expected"][field]
            if php == rust == expected:
                continue
            if php == rust:
                reason = "both agree but differ from expected"
            elif php == expected:
                reason = "Rust differs from expected"
            elif rust == expected:
                reason = "PHP differs from expected"
            else:
                reason = "PHP and Rust differ from each other and from expected"
            issues.append((number, field, reason))
    return len(cases), issues


def demo():
    examples = Path(__file__).resolve().parent / "fixtures"
    good, passed = compare(examples / "reservation.json")
    bad, failures = compare(examples / "drift.json")
    if good != 1 or passed or bad != 3 or failures != [
        (1, "effects", "Rust differs from expected"),
        (2, "state", "both agree but differ from expected"),
        (3, "effects", "PHP differs from expected"),
    ]:
        print("FAIL  unexpected fixture results")
        return 1
    print("PASS  reservation survives a retry")
    for label, (_, field, reason) in zip(
            ("duplicate receipt", "double decrement", "out-of-order events"), failures):
        print(f"PASS  detected {label} ({field}): {reason}")
    return 0


def main(args):
    if len(args) != 1 or args[0] in ("--help", "-h"):
        print("Usage: python3 check.py --demo | FILE.json")
        return 0 if len(args) == 1 else 2
    try:
        if args[0] == "--demo":
            return demo()
        count, issues = compare(Path(args[0]))
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError):
        print("Cannot read input as UTF-8 JSON.", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2
    for number, field, reason in issues:
        print(f"DIFF  case {number} {field}: {reason}")
    failed = len({number for number, _, _ in issues})
    print(f"{count - failed} matched, {failed} differed")
    return int(bool(issues))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
