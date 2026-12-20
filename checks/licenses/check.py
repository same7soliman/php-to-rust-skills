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
    "notice": "keep the copyright line and license text with the Rust crate",
    "weak copyleft": "the translated crate keeps this license; decide on linking before translating",
    "strong copyleft": "the Rust program may have to use this license; decide before translating",
    "proprietary": "translate only with the owner's written permission",
    "unknown": "find the actual license before translating",
}


def category(spdx):
    if spdx in NOTICE:
        return "notice"
    if spdx.lower() == "proprietary":
        return "proprietary"
    name = spdx.upper()
    for prefix, kind in ((WEAK, "weak copyleft"), (STRONG, "strong copyleft")):
        if name.startswith(prefix):
            return kind
    return "unknown"


def license_of(package):
    """The least demanding choice. Composer reads a list, or `or`, as a choice; `and` needs all parts."""
    value = package.get("license")
    options = [value] if isinstance(value, str) else value if isinstance(value, list) else []
    choices = []
    for option in options:
        if not isinstance(option, str):
            continue
        for choice in re.split(r"\s+or\s+", option, flags=re.I):
            parts = [p.strip("() ") for p in re.split(r"\s+and\s+", choice, flags=re.I)]
            if all(parts):
                worst = max((category(p) for p in parts), key=CATEGORIES.index)
                choices.append((CATEGORIES.index(worst), worst, " and ".join(parts)))
    if not choices:
        return "unknown", "none declared"
    _, kind, text = min(choices)
    return kind, text


def packages(lock_path):
    try:
        lock = json.loads(Path(lock_path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        raise ValueError(f"cannot read {lock_path}: {exc}") from exc
    # composer.lock and Composer 2's vendor/composer/installed.json hold a packages list,
    # Composer 1's installed.json is the list itself. Development packages never ship, so
    # packages-dev and the names in dev-package-names are left out.
    items = lock if isinstance(lock, list) else lock.get("packages") if isinstance(lock, dict) else None
    if not isinstance(items, list) or not all(isinstance(p, dict) and isinstance(p.get("name"), str)
                                              for p in items):
        raise ValueError(f"{lock_path} has no Composer packages list")
    dev = set(lock.get("dev-package-names", [])) if isinstance(lock, dict) else set()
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
