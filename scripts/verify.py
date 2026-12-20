#!/usr/bin/env python3
"""Run all toolkit demos and tests locally with no GitHub calls."""
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
CHECKS = ("cli", "coverage", "effects", "inventory", "licenses", "policies", "queries")


def main():
    missing = [tool for tool in ("php", "rustc") if not shutil.which(tool)]
    if missing:
        print("Required for the complete exercise: " + ", ".join(missing), file=sys.stderr)
        return 2
    commands = [["scripts/twin.py", "--demo"]]
    commands.extend([f"checks/{name}/check.py", "--demo"] for name in CHECKS)
    suites = ["tests"] + [f"checks/{name}" for name in CHECKS]
    commands.extend(["-m", "unittest", "discover", "-s", suite] for suite in suites)
    failed = []
    for args in commands:
        label = " ".join(args)
        print(f"\n> python3 {label}", flush=True)
        if subprocess.run([sys.executable, "-B", *args], cwd=ROOT).returncode:
            failed.append(label)
    if failed:
        print("Failed checks: " + ", ".join(failed), file=sys.stderr)
        return 1
    print("\nAll demos and test suites passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
