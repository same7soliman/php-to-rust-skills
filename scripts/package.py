#!/usr/bin/env python3
"""Create three editable, offline handoff briefs for one PHP to Rust migration unit."""

import argparse
from pathlib import Path


TEMPLATES = Path(__file__).resolve().parent.parent / "assets" / "team"
NAMES = ("brief.txt", "review.txt", "fix.txt")


def label(value):
    value = value.strip()
    if not value or not value.isprintable():
        raise argparse.ArgumentTypeError("use a nonblank, single-line label")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unit", required=True, type=label, help="work to hand off")
    parser.add_argument("--revision", required=True, type=label, help="PHP baseline identifier")
    parser.add_argument("--out", required=True, type=Path, help="new output directory")
    args = parser.parse_args()

    try:
        # Resolve every template before creating the destination.
        briefs = {}
        for name in NAMES:
            template = (TEMPLATES / name).read_text(encoding="utf-8")
            briefs[name] = template.format(unit=args.unit, revision=args.revision)
        args.out.mkdir(parents=True, exist_ok=False)
        for name, body in briefs.items():
            with (args.out / name).open("x", encoding="utf-8") as out:
                out.write(body)
    except FileExistsError:
        parser.error("destination already exists. Choose a new output directory.")
    except (OSError, UnicodeError, KeyError, ValueError) as error:
        parser.error(f"could not prepare briefs: {error}")
    print(f"Created brief.txt, review.txt and fix.txt in {args.out}")


if __name__ == "__main__":
    main()
