#!/usr/bin/env python3
"""Draft a coverage inventory from PHP source and a route export, keeping declared cases."""

import argparse
from fnmatch import fnmatchcase
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EXTENSIONS = (".php", ".inc")
# Names this tool produces. Any other unit, such as cli:import, was declared by hand and is kept.
GENERATED = re.compile(r"(method|class|trait|enum|function):|[A-Z]+ ")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def autoload_files(root):
    """PHP files named by composer.json's autoload section. Test code under autoload-dev is left out."""
    autoload = read_json(root / "composer.json").get("autoload", {})
    if not isinstance(autoload, dict):
        raise ValueError("composer.json autoload must be an object")
    paths = []
    for kind in ("psr-4", "psr-0"):
        prefixes = autoload.get(kind, {})
        if not isinstance(prefixes, dict):
            raise ValueError(f"composer.json autoload.{kind} must be an object")
        for targets in prefixes.values():
            paths.extend([targets] if isinstance(targets, str) else targets)
    for kind in ("classmap", "files"):
        paths.extend(autoload.get(kind, []))
    if not all(isinstance(name, str) for name in paths):
        raise ValueError("composer.json autoload paths must be strings")
    files = set()
    for name in paths:
        path = root / name
        if path.is_file():
            files.add(path)
        elif path.is_dir():
            files.update(p for p in path.rglob("*") if p.suffix in EXTENSIONS and p.is_file())
        else:
            raise ValueError(f"composer.json autoload path {name!r} does not exist")
    return sorted(files)


def source_units(root):
    files = autoload_files(root)
    if not files:
        raise ValueError("composer.json autoload names no PHP files")
    php = shutil.which("php")
    if not php:
        raise ValueError("PHP CLI is required to read declarations")
    proc = subprocess.run([php, "-d", "display_errors=stderr", str(HERE / "declarations.php")],
                          input="\n".join(map(str, files)), capture_output=True, text=True, timeout=300)
    if proc.returncode:
        raise ValueError(proc.stderr.strip() or "declarations.php failed")
    units = set()
    for item in json.loads(proc.stdout):
        kind, name, methods = item["kind"], item["name"], item["methods"]
        if kind == "function":
            units.add(f"function:{name}")
        elif kind != "interface":  # an interface has no behavior of its own to compare
            units.update(f"method:{name}::{m}" for m in methods)
            if not methods:
                units.add(f"{kind}:{name}")
    return units


def route_units(path):
    """Laravel `route:list --json` (a list) or Symfony `debug:router --format=json` (an object)."""
    data = read_json(path)
    if isinstance(data, dict):
        routes = [(r.get("method"), r.get("host"), r.get("path")) for r in data.values()]
    elif isinstance(data, list):
        routes = [(r.get("method"), r.get("domain"), r.get("uri")) for r in data]
    else:
        raise ValueError(f"{path}: expected a route list or object")
    units = set()
    for method, host, uri in routes:
        if not isinstance(method, str) or not isinstance(uri, str):
            raise ValueError(f"{path}: every route needs a method and a URI")
        host = "" if host in (None, "", "ANY") else host
        methods = method.upper().split("|")
        if "GET" in methods and "HEAD" in methods:
            methods.remove("HEAD")  # Laravel adds HEAD to every GET route
        units.update(f"{m} {host}/{uri.lstrip('/')}" for m in methods)
    return units


def previous_cases(path):
    data = read_json(path)
    if not isinstance(data, dict) or not isinstance(data.get("units"), dict):
        raise ValueError(f"{path}: expected a coverage inventory with units")
    if not all(isinstance(cases, list) for cases in data["units"].values()):
        raise ValueError(f"{path}: every unit needs a list of cases")
    return data["units"]


def draft(revision, source=None, routes=None, previous=None, skip=()):
    units = set()
    if source:
        units |= source_units(Path(source))
    if routes:
        units |= route_units(routes)
    def skipped(unit):
        return any(fnmatchcase(unit, pattern) for pattern in skip)

    left_out = {u for u in units if skipped(u)}
    units -= left_out
    old = previous_cases(previous) if previous else {}
    units |= {u for u in old if not GENERATED.match(u)}
    inventory = {"php_revision": revision,
                 "units": {u: old.get(u, []) for u in sorted(units)}}
    new = [u for u in sorted(units) if not old.get(u)]
    gone = sorted(u for u in old if u not in units and not skipped(u))
    return inventory, new, gone, len(left_out)


def report(inventory, new, gone, skipped):
    for unit in new:
        print(f"NEW   {unit}", file=sys.stderr)
    for unit in gone:
        print(f"GONE  {unit}", file=sys.stderr)
    total = len(inventory["units"])
    print(f"{total} units: {total - len(new)} with cases, {len(new)} need cases, "
          f"{len(gone)} no longer found, {skipped} skipped", file=sys.stderr)


def demo():
    fixtures = HERE / "fixtures"
    inventory, new, gone, skipped = draft(
        "warehouse-2", fixtures / "project", fixtures / "routes.json",
        fixtures / "previous.json", ["GET /"])
    expected_new = [
        "PATCH /api/shelves/{shelf}", "POST admin.example.test/reindex", "PUT /api/shelves/{shelf}",
        "class:Warehouse\\ShelfMissing", "function:Warehouse\\format_weight",
        "method:Warehouse\\Bin::isFull", "method:Warehouse\\Concerns\\Counts::count",
        "method:Warehouse\\Factory::make", "method:Warehouse\\Shelf::__construct",
        "method:Warehouse\\Shelf::legacyCode", "method:Warehouse\\Shelf::list",
        "method:Warehouse\\Shelf::parse", "method:Warehouse\\Status::label"]
    if (new != expected_new or skipped != 1 or len(inventory["units"]) != 16
            or inventory["units"].get("cli:restock") != ["empty shelf", "full shelf"]
            or gone != ["DELETE /api/shelves/{shelf}", "method:Warehouse\\Shelf::oldName"]):
        print("FAIL  unexpected inventory from the sample project")
        return 1
    print("PASS  found 11 public methods, classes and functions and 4 routes")
    print("PASS  kept the declared cases of 3 units, including a command, and listed 13 that need cases")
    print("PASS  reported 2 declared units that no longer exist in PHP")
    print("PASS  left out private and protected methods, interfaces, test code and anonymous classes")
    return 0


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="run the sample project")
    parser.add_argument("--revision", help="PHP source revision these units come from")
    parser.add_argument("--source", help="PHP project or package folder with composer.json")
    parser.add_argument("--routes", help="route export in JSON")
    parser.add_argument("--previous", help="the current coverage inventory, to keep its cases")
    parser.add_argument("--skip", action="append", default=[], metavar="PATTERN",
                        help="leave out units matching this pattern, for example 'class:App\\Providers\\*'")
    args = parser.parse_args(argv)
    try:
        if args.demo:
            return demo()
        if not args.revision or not args.revision.strip():
            raise ValueError("give --revision")
        if not (args.source or args.routes):
            raise ValueError("give --source, --routes or both")
        inventory, new, gone, skipped = draft(args.revision, args.source, args.routes,
                                              args.previous, args.skip)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(inventory, indent=2, ensure_ascii=False))
    report(inventory, new, gone, skipped)
    return int(bool(new or gone))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
