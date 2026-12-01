#!/usr/bin/env python3
"""Search the Hermes community plugin index.

Usage:
  search.py <term>            match term (case-insensitive substring) in name, description or tags
  search.py --tag <tag>       match entries carrying tag <tag> (exact, case-insensitive)
  search.py <term> --tag T    both conditions must hold
  search.py                   list all entries
  Add --json for machine-readable output.

Exit status: 0 if matches were found, 1 if none, 2 on bad arguments.
Entries that fail validation are skipped with a warning on stderr.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate import DEFAULT_INDEX, load_entry, validate_entry  # noqa: E402


def load_valid_entries(index_dir: Path) -> tuple[list[dict], list[str]]:
    """Return (valid entries sorted by name, names of skipped files)."""
    entries: list[dict] = []
    skipped: list[str] = []
    for path in sorted(index_dir.glob("*.json")):
        entry, errs = load_entry(path)
        if entry is None or errs or validate_entry(entry):
            skipped.append(path.name)
            continue
        entries.append(entry)
    entries.sort(key=lambda e: e["name"].lower())
    return entries, skipped


def matches(entry: dict, term: str | None = None, tag: str | None = None) -> bool:
    if tag is not None:
        wanted = tag.strip().lower()
        if wanted not in {t.lower() for t in entry["tags"]}:
            return False
    if term is not None:
        needle = term.strip().lower()
        haystack = [entry["name"], entry["description"], *entry["tags"]]
        if not any(needle in field.lower() for field in haystack):
            return False
    return True


def search(entries: list[dict], term: str | None = None, tag: str | None = None) -> list[dict]:
    return [e for e in entries if matches(e, term=term, tag=tag)]


def format_entry(entry: dict) -> str:
    tags = ", ".join(entry["tags"])
    return (
        f"{entry['name']} ({entry['commit'][:12]}, hermes {entry['hermes_compat']}) "
        f"- {entry['description']}  [tags: {tags}]"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Search the plugin index.")
    parser.add_argument("term", nargs="?", default=None, help="substring to match in name, description or tags")
    parser.add_argument("--tag", default=None, help="require this exact tag (case-insensitive)")
    parser.add_argument("--index", type=Path, default=DEFAULT_INDEX, help="index directory")
    parser.add_argument("--json", action="store_true", help="print matches as a JSON array")
    args = parser.parse_args(argv)

    if args.term is not None and not args.term.strip():
        parser.error("search term must not be blank")
    if args.tag is not None and not args.tag.strip():
        parser.error("--tag must not be blank")
    if not args.index.is_dir():
        print(f"ERROR index directory not found: {args.index}", file=sys.stderr)
        return 2

    entries, skipped = load_valid_entries(args.index)
    for name in skipped:
        print(f"WARNING skipped invalid entry {name} (run validate.py for details)", file=sys.stderr)

    results = search(entries, term=args.term, tag=args.tag)
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for entry in results:
            print(format_entry(entry))
    return 0 if results else 1


if __name__ == "__main__":
    sys.exit(main())
