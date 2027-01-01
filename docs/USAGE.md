# Using budget-documents

## Install and choose a checkout

Python 3.12 or newer is required. Run `uv sync --locked` from a checkout. Prefix the examples below with `uv run --locked` when the environment is inactive. For an existing environment, `python -m pip install -e .` also installs the package. The wheel contains code only. Keep the Git catalogue or complete dataset available as a separate directory.

The terminal command and `python -m budget_documents` share one entry point. The default root is the working directory. Pass `--root PATH` before or after a command to work elsewhere.

```sh
budget-documents --help
budget-documents summary
budget-documents search --year 1402 --annex 2 --format pdf --limit 5
budget-documents coverage --years 1390-1404
budget-documents issues --year 1394 --json
budget-documents search -q "بودجه" --source majlis --limit 3
```

## Python

```python
from budget_documents import Catalogue, Filters

catalogue = Catalogue(".")
selection: Filters = {"year": (1395, 1402), "kind": "bill", "annex_number": 2}
print(catalogue.summary(**selection))

for row in catalogue.search(**selection):
    path = catalogue.root / row["publication_path"]
    print(row["fiscal_year"], row["title"], path.is_file())

for year in catalogue.coverage((1399, 1403)):
    print(year["fiscal_year"], year["coverage_status"])

gaps = catalogue.issues(year=1394, format="zip")
plan = catalogue.download(**selection, dry_run=True)
print(plan["missing"], plan["missing_bytes"])
```

## Command and API reference

| Command | Method | Result |
| --- | --- | --- |
| `summary` | `summary(**filters)` | Counts and byte totals for the matching files |
| `search` | `search(**filters)` | List of [index rows](SCHEMA.md) sorted by publication path |
| `coverage` | `coverage(year=None)` | Annual rows for the selected years, always calculated from all sources |
| `issues` | `issues(**filters)` | Issue rows including links to related files outside the selection |
| `build` | `build(full=False)` | Writes both indexes, coverage and issues, then returns a summary |
| `check` | `validate(full=False)` | Verifies the manifests, generated tables and rights register, returning a summary |
| `download` | `download(repo=None, revision="main", dry_run=False, **filters)` | Verifies local files and restores missing files. Returns selection, verified, missing and downloaded counts |
| `publish` | `publish(upload=None)` | Validates the complete archive and reports release file count and size. An explicit private dataset ID enables upload |

The API returns plain dictionaries or lists and never prints reports. Reading uses the local Parquet snapshot. After editing YAML, run `build` before querying and `check` before committing. Validation failures raise exceptions such as `ValueError` or `FileNotFoundError`. A search with no matches returns an empty list. A download with no matches fails.

### Filters

Filters combine by intersection. Omit a filter to include all values. See [the schema](SCHEMA.md) for document types.

| Terminal | Python | Meaning |
| --- | --- | --- |
| `--year 1403` or `--years 1390-1404` | `year=1403` or `year=(1390, 1404)` | Solar Hijri year or inclusive range |
| `--kind law` | `kind="law"` | Publication family |
| `--source mporg` | `source="mporg"` | Catalogue source |
| `--document-type budget_law` | `document_type="budget_law"` | Specific document classification |
| `--format pdf` | `format="pdf"` | File format |
| `--annex 2` | `annex_number=2` | Number within the annex series |
| `--record-id majlis:98864` | `record_id="majlis:98864"` | Exact source record key |
| `-q بودجه` | `query="بودجه"` | Case-insensitive substring in title, record ID, document ID or path |

Use `--limit N` with search or issues, or slice the Python result. Use `--json` for full field names and UTF-8 output. Exit codes are 0 for success, 1 for operational errors and 2 for command syntax errors.

## Local checks and transfer boundaries

```sh
budget-documents check
budget-documents download --year 1403 --dry-run
budget-documents check --full
budget-documents publish
```

A metadata checkout supports the first two commands. The last two require all assets. The dry run counts all missing files and reports how many are unavailable. Restoration verifies existing files and downloads approved missing assets only. A complete local archive is required for full validation and publication. Without `--dry-run`, downloads use the selected Hub revision, preserve existing files and stop on a checksum mismatch. The repository ID defaults to `HF_DATASET_ID`, then `OD4IR/budget-documents`. Set `--repo` and `--revision` to override it.

Publishing only contacts the Hub with `--upload OWNER/DATASET` or `catalogue.publish(upload="OWNER/DATASET")`. Review [release instructions](../CONTRIBUTING.md) and [rights](RIGHTS.md) before transferring files. Progress messages go to standard error. Uploads compare file hashes, skip unchanged files, and commit groups of at most 75 files before updating the indexes and card. Rerun the same command after an interruption to resume. Final verification checks the remote path inventory and file hashes at the reported commit. The older scripts under `src/` remain available as command launchers and use the directory containing that checkout.
