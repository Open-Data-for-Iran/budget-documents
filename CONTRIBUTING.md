# Maintaining the catalogue

| Location | Contents |
| --- | --- |
| `data/` | Original assets, scan bundles and source manifests grouped by year |
| `metadata/` | Generated coverage and issue reports, curated monthly review and rights register |
| `docs/` | Source history, known issues and rights guidance |
| `src/` | [Python API and CLI](docs/USAGE.md), with compatibility launchers |
| Repository root | Dataset card, contribution guide and both file indexes |

Paths in the index start with `data/` and resolve from the publication root. Older audit snapshots used paths beginning with a year. Prefix those historical paths with `data/` and verify the file hash before joining records. Historical acquisition scripts in the parent archive assume the old layout.

The package lives in `src/budget_documents/`. The CLI delegates to `Catalogue`. Keep CLI formatting and argument parsing in `cli.py`, manifest validation in `manifests.py`, column definitions in `schema.py`, coverage and issue calculations in `reports.py`, file output in `indexes.py` and network operations in `hub.py`. Update the release file list in `hub.py` when adding modules.

Run these commands from the publication directory with uv installed.

```powershell
uv run --locked budget-documents build
uv run --locked budget-documents check
uv run --locked python -m unittest discover -s tests
```

The first command regenerates `index.csv`, `index.parquet`, `metadata/coverage.csv` and `metadata/issues.csv`. The second validates manifest metadata and compares those four outputs with the manifests. It also requires one entry in [the rights register](metadata/rights.csv) per current file path and hash. Review and update that register after changing assets. The builder requires no access to the raw archive. The monthly interim review is a curated snapshot. Update it and the documentation separately when new evidence changes a year.

For numbered annexes set `annex_number` to a positive integer and `annex_number_source` to `raw_metadata` or `publication_id` according to the evidence. Use `part_number` for a specific part within that annex. Keep the original document group when multiple parts already share one ID. Where separate IDs encode parts, use `parent_document_id` to group them. Leave uncertain values absent.

The builder reads missing scan numbers from verified bundle sequences and compares corresponding PDF and scan lengths. Add independently verified terminal stream errors to `STREAM_ERRORS` by file hash and page number. Review `YEAR_NOTES` and [known issues](docs/KNOWN_ISSUES.md) whenever editions change.

## Contribution terms

Submit only material you can contribute under the [project licenses](docs/RIGHTS.md). Code uses MIT, original metadata uses CC0 1.0 and documentation uses CC BY 4.0. Include third-party provenance separately. Run `uv run --locked ruff check src tests` and `uv run --locked ruff format --check src tests` before submission.

## Release workflow

1. Run `uv run budget-documents check` and the offline unit tests on the Git checkout. Only `manifest.yaml` files under `data/` should enter Git. Keep all original files in the complete local copy and retain an independent backup.
2. For a complete snapshot, run `uv run budget-documents check --full` to check byte counts, SHA-256, ZIP members and page hashes. Review [rights](docs/RIGHTS.md) before distributing any material. A successful check confirms consistency only.
3. Run `uv run budget-documents publish` for a local preview. The script includes only declared assets, manifests and named release files. It excludes Git history, local configuration and caches.
4. After approval, authenticate with `hf auth login`. For an existing private dataset with an initial commit, use `uv run budget-documents publish --upload OWNER/DATASET`. The uploader resumes by file hash, retries transient failures and sends up to 75 files per commit. It updates the indexes and card last and checks the final inventory. It refuses remote-only files except .gitattributes and .gitignore. It never creates repositories, deletes files or changes visibility.
5. Check the dataset viewer and restore sample files into a fresh checkout. Use matching version tags for both repositories when releasing. Update the card, changelog, project version and citation together. Run `uv build --wheel` to check packaging.

Archive acquisition and historical audit scripts belong to BudgetIR. The standalone project does not import them.

Files are grouped as `data/<fiscal_year>/<kind>/<source>/<record-directory>/<filename>`. The record directory is normally the source ID. For `mporg-archive` only, record directories are normalized by document content: `main`, `main-part-01`, `annex-01`, `annex-04-part-02` and `annex-02-supplement`. Fiscal year and bill/law are already encoded in parent directories. The original source IDs, existing PDF filenames, archive paths and all retrieval metadata are retained in the manifests. The `manifest.yaml` in each year/kind/source directory is the canonical publication metadata. Paths in the YAML are relative to that manifest; the generated indexes use publication-root-relative paths.

- `bill/`: budget bills and their annexes.
- `law/`: enacted budget laws, their annexes, supplementary laws, amendments, corrections and institutional budgets (identified by scope).
- `circular/`: budget preparation circulars and their annexes.
- `implementation-rules/`: executive implementation rules (not the law itself).
- `supporting-documents/`: explanatory and supplementary publications.

## Contributing

1. Add the original PDF, captured HTML or ZIP bundle of numbered original page scans to its year, kind and source directory, with a stable source identifier. Keep the original bytes intact.
2. Add a file entry to the local `manifest.yaml` (create it if the directory is new). Include the source ID, document ID, original title, document type, original source URL, relative path, format, byte count and SHA-256. Add PDF page count or bundle page count and capture evidence when available. For historical MPORG/PBO publications whose original direct URL is unknown, record source_url: null and preserve archive_path and availability_evidence. If a copy was retrieved from a public mirror, set retrieval_source and retrieval_url separately; never use the mirror URL as the original MPORG URL. Law collection PDFs are grouped by their printed collection, not the hosting website: `source_url: null`, `retrieval_source`, `retrieval_url`, and the referring `source_page` when available. Excerpts also require full parent PDF provenance (filename, URL, hash, and 1-based inclusive page ranges). `archive_path` is legacy provenance, not a dependency.
3. Add a row to the rights register with publication_status set to pending. Only approved rows with a recorded decision_basis enter the distribution as original files. For a ZIP with gaps, include the ordered integer list `uncaptured_page_numbers` in both the outer entry and the internal manifest. Rebuild the indexes and run the checks above. Include paths, checksums and evidence in the pull request. Supply original files separately through an agreed transfer channel.

Scan bundles use `gazette-scans.zip` or `letter-scans.zip` in the relevant source-record directory. Each contains `manifest.yaml` and `pages/001.gif`, `pages/002.gif`, etc. (JPEG pages retain `.jpg`). The internal manifest preserves the original per-page URLs, SHA-256, bytes, original archive path, source page number and all other original metadata. ZIP files are generated locally, not downloaded as ZIPs from Qavanin. The outer manifest records the bundle checksum and page count. No duplicate loose scan copies are included in the publication. Internal manifests preserve any uncaptured source page ordinals explicitly.

Do not edit the generated indexes by hand. The existing per-file source metadata in the main BudgetIR archive is unchanged; the YAML here describes this selected publication.
