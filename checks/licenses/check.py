#!/usr/bin/env python3
"""List the licenses Composer recorded and flag the packages a port will translate."""

import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
NOTICE = {"0BSD", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "BSL-1.0", "CC0-1.0", "ISC",
          "MIT", "MIT-0", "PHP-3.0", "PHP-3.01", "Unlicense", "Zlib"}
WEAK = ("LGPL", "MPL", "EPL", "CDDL")
STRONG = ("AGPL", "GPL", "EUPL", "OSL", "SSPL")
CATEGORIES = ["notice", "weak copyleft", "strong copyleft", "proprietary", "unknown"]
NEXT_STEP = {
    "notice": "review the package's notice and attribution requirements",
    "weak copyleft": "review source and linking terms before translating",
    "strong copyleft": "review distribution and integration terms before translating",
    "proprietary": "confirm permission before translating",
    "unknown": "review the original license declaration before translating",
}


def category(spdx):
    if spdx in NOTICE:
        return "notice"
    if spdx.lower() == "proprietary":
        return "proprietary"
    match = re.fullmatch(r"([A-Z]+)-\d+(?:\.\d+)*(?:-ONLY|-OR-LATER|\+)?", spdx.upper())
    if match and match[1] in WEAK:
        return "weak copyleft"
    if match and match[1] in STRONG:
        return "strong copyleft"
    return "unknown"


def rank(choice):
    return CATEGORIES.index(choice[0])


def evaluate(expression):
    """Resolve grouped AND/OR choices, leaving unsupported declarations intact for review."""
    tokens = iter(re.findall(r"[()]|[^()\s]+", expression))

    def group(closing=""):
        choices, required = [], []
        while True:
            token = next(tokens, "")
            if token == "(":
                required.append(group(")"))
            elif (token.upper() not in {"WITH", "AND", "OR"}
                  and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*\+?", token)):
                required.append((category(token), token))
            else:
                raise ValueError("expected a license identifier or group")

            operator = next(tokens, "").upper()
            if operator == "AND":
                continue
            # AND binds more tightly than OR. Keep every term in the chosen branch.
            kind = max(required, key=rank)[0]
            choices.append((kind, " and ".join(text for _, text in required)))
            required = []
            if operator == closing:
                return min(choices, key=rank)
            if operator != "OR":
                raise ValueError("unsupported operator or unmatched parenthesis")

    try:
        return group()
    except (ValueError, RecursionError):
        return "unknown", expression


def license_of(package):
    """Composer arrays offer alternatives. Report one according to the review categories."""
    value = package.get("license")
    options = [value] if isinstance(value, str) else value if isinstance(value, list) else []
    choices = [evaluate(s.strip()) for s in options if isinstance(s, str) and s.strip()]
    return min(choices, key=rank, default=("unknown", "none declared"))


def reject_constant(value):
    raise ValueError(f"invalid JSON number: {value}")


def unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key: {key}")
        obj[key] = value
    return obj


def packages(lock_path):
    try:
        lock = json.loads(Path(lock_path).read_text(encoding="utf-8"),
                          parse_constant=reject_constant, object_pairs_hook=unique_keys)
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        raise ValueError(f"cannot read {lock_path}: {exc}") from exc
    # composer.lock and Composer 2's vendor/composer/installed.json hold a packages list,
    # Composer 1's installed.json is the list itself, without separate development metadata.
    items = lock if isinstance(lock, list) else lock.get("packages") if isinstance(lock, dict) else None
    if not isinstance(items, list) or not all(isinstance(p, dict) and isinstance(p.get("name"), str)
                                              and p["name"].strip()
                                              for p in items):
        raise ValueError(f"{lock_path} has no Composer packages list")
    if len({p["name"] for p in items}) != len(items):
        raise ValueError(f"{lock_path} has duplicate package names")
    dev_names = lock.get("dev-package-names", []) if isinstance(lock, dict) else []
    if not isinstance(dev_names, list) or not all(isinstance(n, str) and n.strip() for n in dev_names):
        raise ValueError("dev-package-names must be a list of nonempty strings")
    dev = set(dev_names)
    return {p["name"]: (str(p.get("version", "?")), *license_of(p)) for p in items if p["name"] not in dev}


def check(lock_path, ported):
    found = packages(lock_path)
    missing = [name for name in ported if name not in found]
    if missing:
        raise ValueError("not in the lock file's packages: " + ", ".join(missing))
    rows = sorted(found.items(), key=lambda item: (CATEGORIES.index(item[1][1]), item[0]))
    flagged = [name for name in ported if found[name][1] != "notice"]
    return found, rows, flagged


def demo():
    lock = HERE / "fixtures" / "composer.lock"
    found, _, flagged = check(lock, ["acme/money", "acme/dual", "acme/sanitizer"])
    kinds = {name: kind for name, (_, kind, _) in found.items()}
    expected = {"acme/money": "notice", "acme/dual": "notice", "acme/sanitizer": "weak copyleft",
                "acme/pdf": "weak copyleft", "acme/report": "strong copyleft",
                "acme/billing": "proprietary", "acme/mystery": "unknown"}
    if kinds != expected or found["acme/dual"][2] != "MIT" or flagged != ["acme/sanitizer"]:
        print("FAIL  unexpected license categories in the sample lock file")
        return 1
    print("PASS  sorted 7 packages into notice, copyleft, proprietary and unknown; left out packages-dev")
    print("PASS  chose MIT for a package offered under GPL or MIT")
    print("PASS  flagged the LGPL package among the three planned translations")
    return 0


def main(args):
    if not args or args[0] in ("--help", "-h"):
        print("Usage: python3 check.py --demo | composer.lock|installed.json [vendor/package ...]")
        return 0 if args else 2
    if args == ["--demo"]:
        return demo()
    try:
        found, rows, flagged = check(args[0], args[1:])
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2
    for name, (version, kind, text) in rows:
        print(f"{kind:<16} {name}  {version}  {text}")
    for name in args[1:]:
        version, kind, text = found[name]
        print(f"{'FLAG' if name in flagged else 'OK':<5} translate {name} {version} ({text}): {NEXT_STEP[kind]}")
    return int(bool(flagged))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
