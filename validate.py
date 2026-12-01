#!/usr/bin/env python3
"""Validate the Hermes community plugin index.

Each plugin is one JSON object in index/*.json with the required fields:
name, description, author, tags (list), repo (https URL),
commit (40-char lowercase hex SHA), hermes_compat (string).

Exit status: 0 if every entry is valid, 1 otherwise.
Stdlib only; never touches the network.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

REQUIRED_FIELDS = ("name", "description", "author", "tags", "repo", "commit", "hermes_compat")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
DEFAULT_INDEX = Path(__file__).resolve().parent / "index"


def load_entry(path: Path) -> tuple[dict | None, list[str]]:
    """Parse one index file. Returns (entry or None, parse errors)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return None, [f"invalid JSON: {exc}"]
    except (OSError, UnicodeDecodeError) as exc:
        return None, [f"cannot read file: {exc}"]
    if not isinstance(data, dict):
        return None, ["top-level value must be a JSON object"]
    return data, []


def _non_empty_str(value: object) -> bool:
    return isinstance(value, str) and value.strip() != ""


def validate_entry(entry: dict) -> list[str]:
    """Return a list of human-readable errors for one parsed entry."""
    errors: list[str] = []

    for field in REQUIRED_FIELDS:
        if field not in entry:
            errors.append(f"missing required field '{field}'")

    for field in ("description", "author", "hermes_compat"):
        if field in entry and not _non_empty_str(entry[field]):
            errors.append(f"'{field}' must be a non-empty string")

    if "name" in entry:
        name = entry["name"]
        if not _non_empty_str(name):
            errors.append("'name' must be a non-empty string")
        elif not NAME_RE.match(name):
            errors.append(
                f"'name' {name!r} must match {NAME_RE.pattern} (lowercase letters, digits, '.', '_', '-')"
            )

    if "tags" in entry:
        tags = entry["tags"]
        if not isinstance(tags, list) or not all(_non_empty_str(t) for t in tags):
            errors.append("'tags' must be a list of non-empty strings")

    if "repo" in entry:
        repo = entry["repo"]
        if not isinstance(repo, str):
            errors.append("'repo' must be a string URL")
        else:
            parsed = urlparse(repo)
            if parsed.scheme != "https":
                errors.append(f"'repo' must be an https URL, got {repo!r}")
            elif not parsed.hostname:
                errors.append(f"'repo' has no host: {repo!r}")

    if "commit" in entry:
        commit = entry["commit"]
        if not isinstance(commit, str) or not COMMIT_RE.match(commit):
            errors.append(
                f"'commit' must be a pinned 40-character lowercase hex SHA, got {commit!r} "
                "(branch and tag names are rejected)"
            )

    return errors


def validate_index(index_dir: Path) -> tuple[int, list[str]]:
    """Validate every *.json entry in index_dir.

    Returns (number of entry files found, list of "file: message" errors).
    """
    if not index_dir.is_dir():
        return 0, [f"{index_dir}: index directory not found"]

    errors: list[str] = []
    seen: dict[str, str] = {}
    files = sorted(index_dir.glob("*.json"))
    for path in files:
        entry, errs = load_entry(path)
        if entry is not None:
            errs = errs + validate_entry(entry)
            name = entry.get("name")
            if _non_empty_str(name):
                key = name.strip().lower()
                if key in seen:
                    errs.append(f"duplicate name {name!r} (already used by {seen[key]})")
                else:
                    seen[key] = path.name
        errors.extend(f"{path.name}: {msg}" for msg in errs)
    return len(files), errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate the plugin index.")
    parser.add_argument(
        "index_dir",
        nargs="?",
        type=Path,
        default=DEFAULT_INDEX,
        help="directory of plugin JSON files (default: ./index next to this script)",
    )
    args = parser.parse_args(argv)

    count, errors = validate_index(args.index_dir)
    if errors:
        for msg in errors:
            print(f"ERROR {msg}", file=sys.stderr)
        print(f"{len(errors)} error(s) across {count} file(s)", file=sys.stderr)
        return 1
    print(f"OK: {count} entr{'y' if count == 1 else 'ies'} valid in {args.index_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
