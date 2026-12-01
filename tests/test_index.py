"""Offline tests for validate.py and search.py. No network access."""
from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import search  # noqa: E402
import validate  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures"
VALID = FIX / "valid"
INVALID = FIX / "invalid"
DUP = FIX / "duplicate"
GOOD_SHA = "0123456789abcdef0123456789abcdef01234567"


def base_entry(**overrides):
    entry = {
        "name": "sample-plugin",
        "description": "A sample plugin",
        "author": "Tester",
        "tags": ["sample"],
        "repo": "https://github.com/example/sample",
        "commit": GOOD_SHA,
        "hermes_compat": ">=0.5",
    }
    entry.update(overrides)
    return entry


class ValidateEntryTests(unittest.TestCase):
    def test_valid_entry_has_no_errors(self):
        self.assertEqual(validate.validate_entry(base_entry()), [])

    def test_missing_required_fields_rejected(self):
        for field in validate.REQUIRED_FIELDS:
            entry = base_entry()
            del entry[field]
            errs = validate.validate_entry(entry)
            self.assertTrue(
                any(f"missing required field '{field}'" in e for e in errs),
                f"{field} missing not reported: {errs}",
            )

    def test_unpinned_commit_rejected(self):
        for bad in ["main", "v1.2.0", "0123abc", GOOD_SHA.upper(), GOOD_SHA + "0", "g" * 40, 1234]:
            errs = validate.validate_entry(base_entry(commit=bad))
            self.assertTrue(any("'commit'" in e for e in errs), f"accepted {bad!r}")

    def test_non_https_repo_rejected(self):
        for bad in [
            "http://github.com/example/sample",
            "git@github.com:example/sample.git",
            "ftp://example.com/x",
            "https://",
            "github.com/example/sample",
            None,
        ]:
            errs = validate.validate_entry(base_entry(repo=bad))
            self.assertTrue(any("'repo'" in e for e in errs), f"accepted {bad!r}")

    def test_bad_tags_rejected(self):
        for bad in ["memory", [], [""], [1], None]:
            if bad == []:
                # empty list is allowed structurally; only element types are checked
                self.assertEqual(validate.validate_entry(base_entry(tags=bad)), [])
                continue
            errs = validate.validate_entry(base_entry(tags=bad))
            self.assertTrue(any("'tags'" in e for e in errs), f"accepted {bad!r}")

    def test_bad_name_rejected(self):
        for bad in ["", "  ", "Has Spaces", "UPPER", "-leading", "a" * 65]:
            errs = validate.validate_entry(base_entry(name=bad))
            self.assertTrue(errs, f"accepted name {bad!r}")


class ValidateIndexTests(unittest.TestCase):
    def test_valid_fixtures_pass(self):
        count, errors = validate.validate_index(VALID)
        self.assertEqual(count, 2)
        self.assertEqual(errors, [])

    def test_invalid_fixtures_each_report_expected_error(self):
        expectations = {
            "missing_fields.json": "missing required field 'author'",
            "branch_commit.json": "'commit' must be a pinned 40-character",
            "http_repo.json": "'repo' must be an https URL",
            "bad_json.json": "invalid JSON",
            "bad_tags.json": "'tags' must be a list",
        }
        for filename, needle in expectations.items():
            with self.subTest(fixture=filename):
                tmp = Path(tempfile.mkdtemp(dir=None))
                (tmp / filename).write_text((INVALID / filename).read_text(encoding="utf-8"), encoding="utf-8")
                _, errors = validate.validate_index(tmp)
                self.assertTrue(
                    any(needle in e for e in errors),
                    f"expected {needle!r} in {errors}",
                )

    def test_duplicate_names_detected_case_insensitively(self):
        count, errors = validate.validate_index(DUP)
        self.assertEqual(count, 2)
        dups = [e for e in errors if "duplicate name" in e]
        self.assertEqual(len(dups), 1)
        self.assertIn("second.json", dups[0])

    def test_missing_index_dir_is_error(self):
        count, errors = validate.validate_index(FIX / "does-not-exist")
        self.assertEqual(count, 0)
        self.assertTrue(errors)

    def test_non_object_json_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "list.json").write_text("[1, 2]", encoding="utf-8")
            _, errors = validate.validate_index(Path(d))
            self.assertTrue(any("must be a JSON object" in e for e in errors))


class SearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries, cls.skipped = search.load_valid_entries(VALID)

    def test_loads_sorted_valid_entries(self):
        self.assertEqual([e["name"] for e in self.entries], ["alpha-tools", "beta-notify"])
        self.assertEqual(self.skipped, [])

    def test_term_matches_name_description_and_tags(self):
        self.assertEqual([e["name"] for e in search.search(self.entries, term="alpha")], ["alpha-tools"])
        self.assertEqual([e["name"] for e in search.search(self.entries, term="slack")], ["beta-notify"])
        self.assertEqual([e["name"] for e in search.search(self.entries, term="CHANNELS")], ["beta-notify"])
        self.assertEqual([e["name"] for e in search.search(self.entries, term="memory")], ["alpha-tools"])

    def test_tag_filter_is_exact_and_case_insensitive(self):
        self.assertEqual([e["name"] for e in search.search(self.entries, tag="Notify")], ["beta-notify"])
        self.assertEqual(search.search(self.entries, tag="notif"), [])

    def test_term_and_tag_combine_with_and(self):
        self.assertEqual(search.search(self.entries, term="tools", tag="search"), [self.entries[0]])
        self.assertEqual(search.search(self.entries, term="tools", tag="slack"), [])

    def test_no_criteria_returns_everything(self):
        self.assertEqual(len(search.search(self.entries)), 2)

    def test_invalid_entries_are_skipped_with_listing(self):
        with tempfile.TemporaryDirectory() as d:
            for f in VALID.glob("*.json"):
                (Path(d) / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
            (Path(d) / "bad.json").write_text("{", encoding="utf-8")
            entries, skipped = search.load_valid_entries(Path(d))
            self.assertEqual(len(entries), 2)
            self.assertEqual(skipped, ["bad.json"])


class CliTests(unittest.TestCase):
    def run_script(self, script, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / script), *map(str, args)],
            capture_output=True,
            text=True,
            timeout=60,
        )

    def test_validate_cli_exit_0_on_valid_fixtures(self):
        r = self.run_script("validate.py", VALID)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("OK: 2 entries valid", r.stdout)

    def test_validate_cli_exit_1_on_invalid_fixtures(self):
        r = self.run_script("validate.py", INVALID)
        self.assertEqual(r.returncode, 1)
        self.assertIn("error(s)", r.stderr)

    def test_validate_cli_exit_1_on_duplicates(self):
        r = self.run_script("validate.py", DUP)
        self.assertEqual(r.returncode, 1)
        self.assertIn("duplicate name", r.stderr)

    def test_shipped_index_validates(self):
        r = self.run_script("validate.py")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_search_cli_finds_and_exits_0(self):
        r = self.run_script("search.py", "--index", VALID, "slack")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("beta-notify", r.stdout)
        self.assertNotIn("alpha-tools", r.stdout)

    def test_search_cli_tag_flag_json_output(self):
        r = self.run_script("search.py", "--index", VALID, "--tag", "memory", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual([e["name"] for e in data], ["alpha-tools"])

    def test_search_cli_no_match_exit_1(self):
        r = self.run_script("search.py", "--index", VALID, "nonexistent-xyz")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "")

    def test_search_cli_missing_index_exit_2(self):
        r = self.run_script("search.py", "--index", FIX / "nope", "x")
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
