#!/usr/bin/env python3
"""Draft a coverage inventory from PHP source and a route export, keeping declared cases."""

import argparse
from fnmatch import fnmatchcase
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EXTENSIONS = (".php", ".inc")
# Names this tool produces. Any other unit, such as cli:import, was declared by hand and is kept.
CODE_UNIT = re.compile(r"(method|class|trait|enum|function):")
# HTTP tchar, normalized to uppercase. The export reserves "|" as a separator.
METHOD = r"[A-Z0-9!#$%&'*+.^_`~-]+"
ROUTE_UNIT = re.compile(METHOD + r" [^\s/]*/")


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


def valid_label(value):
    return isinstance(value, str) and value and value == value.strip() and value.isprintable()


def path_list(value, kind):
    if kind in ("psr-4", "psr-0") and isinstance(value, list):
        value = ["." if p == "" else p for p in value]
    if not isinstance(value, list) or not all(valid_label(p) for p in value):
        raise ValueError(f"composer.json autoload.{kind} must be a list of nonempty paths")
    return value


def classmap_exclusion(pattern):
    # Composer patterns start at the package root and include descendants.
    pattern = re.escape(pattern.strip("/"))
    pattern = pattern.replace(r"\*\*/", "(?:.*/)?").replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
    return re.compile(pattern + r"(?:/|$)")


def autoload_files(root):
    """PHP files named by composer.json's autoload section. Test code under autoload-dev is left out."""
    composer = read_json(root / "composer.json")
    if not isinstance(composer, dict):
        raise ValueError("composer.json must be an object")
    autoload = composer.get("autoload", {})
    if not isinstance(autoload, dict):
        raise ValueError("composer.json autoload must be an object")
    paths = []
    for kind in ("psr-4", "psr-0"):
        prefixes = autoload.get(kind, {})
        if not isinstance(prefixes, dict):
            raise ValueError(f"composer.json autoload.{kind} must be an object")
        for targets in prefixes.values():
            names = [targets] if isinstance(targets, str) else targets
            paths.extend(path_list(names, kind))
    paths.extend(path_list(autoload.get("files", []), "files"))
    classmap = path_list(autoload.get("classmap", []), "classmap")
    exclusions = [classmap_exclusion(s) for s in
                  path_list(autoload.get("exclude-from-classmap", []), "exclude-from-classmap")]
    files = set()

    def directory_files(path):
        for parent, dirs, names in os.walk(path):
            if Path(parent) == root:
                dirs[:] = [d for d in dirs if d not in ("vendor", ".git")]
            for name in names:
                candidate = Path(parent) / name
                if candidate.suffix in EXTENSIONS and candidate.is_file():
                    yield candidate

    def collect(path, exclude=()):
        if path.is_file():
            candidates = [path]
        elif path.is_dir():
            candidates = directory_files(path)
        else:
            raise ValueError(f"composer.json autoload path {str(path)!r} does not exist")
        for candidate in candidates:
            if not any(pattern.match(candidate.relative_to(root).as_posix()) for pattern in exclude):
                files.add(candidate)

    for name in paths:
        collect(root / name)
    for name in classmap:
        if Path(name).is_absolute():
            raise ValueError("composer.json classmap paths must be relative to the package")
        matches = list(root.glob(name)) if "*" in name else [root / name]
        if not matches:
            raise ValueError(f"composer.json classmap pattern {name!r} matched no paths")
        for match in matches:
            collect(match, exclusions)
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
        routes, host_key, uri_key = data.values(), "host", "path"
    elif isinstance(data, list):
        routes, host_key, uri_key = data, "domain", "uri"
    else:
        raise ValueError(f"{path}: expected a route list or object")
    units = set()
    for index, route in enumerate(routes, 1):
        if not isinstance(route, dict):
            raise ValueError(f"{path}: route {index} must be an object")
        method, host, uri = route.get("method"), route.get(host_key), route.get(uri_key)
        if not valid_label(method) or not valid_label(uri):
            raise ValueError(f"{path}: every route needs a method and a URI")
        host = "" if host in (None, "", "ANY") else host
        if host != "" and not valid_label(host):
            raise ValueError(f"{path}: invalid host on route {index}")
        methods = method.upper().split("|")
        if not method.isascii() or not all(re.fullmatch(METHOD, m) for m in methods):
            raise ValueError(f"{path}: invalid method on route {index}")
        units.update(f"{m} {host}/{uri.lstrip('/')}" for m in methods)
    return units


def previous_cases(path):
    data = read_json(path)
    if not isinstance(data, dict) or not isinstance(data.get("units"), dict):
        raise ValueError(f"{path}: expected a coverage inventory with units")
    for unit, cases in data["units"].items():
        if not valid_label(unit) or not isinstance(cases, list) or not all(valid_label(c) for c in cases):
            raise ValueError(f"{path}: every unit needs a name and a list of nonempty case names")
        if len(set(cases)) != len(cases):
            raise ValueError(f"{path}: repeated case name for {unit}")
    return data["units"]


def draft(revision, source=None, routes=None, previous=None, skip=()):
    def skipped(unit):
        return any(fnmatchcase(unit, pattern) for pattern in skip)

    old = previous_cases(previous) if previous else {}
    # A partial refresh cannot tell whether a unit from the other input was removed.
    for supplied, pattern, flag in ((source, CODE_UNIT, "--source"), (routes, ROUTE_UNIT, "--routes")):
        if not supplied and any(pattern.match(u) and not skipped(u) for u in old):
            raise ValueError(f"include {flag} to refresh all units in the previous inventory")

    units = set()
    if source:
        units |= source_units(Path(source))
    if routes:
        units |= route_units(routes)
    units |= {u for u in old if not CODE_UNIT.match(u) and not ROUTE_UNIT.match(u)}
    left_out = {u for u in units if skipped(u)}
    units -= left_out
    inventory = {"php_revision": revision,
                 "units": {u: old.get(u, []) for u in sorted(units)}}
    new = [u for u in sorted(units) if not old.get(u)]
    gone = sorted(u for u in old if u not in units and not skipped(u))
    if not units and not gone:
        raise ValueError("no units found after applying the inventory filters")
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
        fixtures / "previous.json", ["GET /", "HEAD /"])
    expected_new = [
        "HEAD /api/shelves/{shelf}",
        "PATCH /api/shelves/{shelf}", "POST admin.example.test/reindex", "PUT /api/shelves/{shelf}",
        "class:Warehouse\\ShelfMissing", "function:Warehouse\\format_weight",
        "method:Warehouse\\Bin::isFull", "method:Warehouse\\Concerns\\Counts::count",
        "method:Warehouse\\Factory::make", "method:Warehouse\\Shelf::__construct",
        "method:Warehouse\\Shelf::legacyCode", "method:Warehouse\\Shelf::list",
        "method:Warehouse\\Shelf::parse", "method:Warehouse\\Status::label"]
    if (new != expected_new or skipped != 2 or len(inventory["units"]) != 17
            or inventory["units"].get("cli:restock") != ["empty shelf", "full shelf"]
            or gone != ["DELETE /api/shelves/{shelf}", "method:Warehouse\\Shelf::oldName"]):
        print("FAIL  unexpected inventory from the sample project")
        return 1
    print("PASS  found 11 public methods, classes and functions and 5 route units after exclusions")
    print("PASS  kept the declared cases of 3 units, including a command, and listed 14 that need cases")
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
        if not valid_label(args.revision):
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
