# hermes-plugin-index

A static, machine-readable index of community plugins for Hermes Agent, with a validator and a search command. It is a starting point for the discovery work proposed in NousResearch/hermes-agent#64181.

**The index is empty.** It ships with no real plugin entries. Each entry has to be a real plugin repo pinned to a commit that exists, and the validator cannot check that the commit exists upstream.

## Layout

```
index/            one JSON file per plugin
validate.py       checks every entry; exits 1 on any error
search.py         searches entries by term or tag
tests/            unit tests and fixtures (no network access)
```

## Entry format

One JSON object per file in `index/`:

```json
{
  "name": "example-plugin",
  "description": "What the plugin does, in one sentence.",
  "author": "Author Name",
  "tags": ["memory", "tools"],
  "repo": "https://github.com/owner/example-plugin",
  "commit": "0123456789abcdef0123456789abcdef01234567",
  "hermes_compat": ">=0.1"
}
```

Rules enforced by `validate.py`:
- All seven fields are required and non-empty.
- `name` is lowercase letters, digits, `.`, `_` or `-`, at most 64 characters, and unique across the index.
- `repo` must be an `https://` URL.
- `commit` must be a 40-character lowercase hex SHA. Branch and tag names are rejected, so an entry always points to one fixed version.
- `tags` must be a list of strings.

## Usage

```
python3 validate.py                      # check index/
python3 search.py memory                 # substring match on name, description or tags
python3 search.py --tag tools --json     # exact tag, JSON output
```

`search.py` exits 1 when nothing matches and 2 when the index directory can't be read.

## Tests

```
python3 -m unittest discover -s tests -v
```

25 tests cover valid and invalid entries, duplicate names, bad JSON, search by term and tag, and exit codes. Tested on Python 3.14. Python 3.10 compatibility is from code review only, not a run.

## Limits

- No install command. Only validation and search are implemented.
- The validator cannot confirm that a commit exists in the upstream repo, or that the plugin works with a given Hermes version.
- `hermes_compat` is free text. It is not parsed or checked against any Hermes release.

## License

MIT. See [LICENSE](LICENSE).
