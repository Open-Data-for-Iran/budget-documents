# Catalogue schema

Every `data/<fiscal_year>/<kind>/<source>/manifest.yaml` declares `schema_version: 1`, its three directory keys and a nonempty `files` sequence. Each file has a unique local `path` relative to that manifest. The builder flattens entries into the root indexes. A ZIP is one file. Page entries stay inside its own manifest.

## Index columns

CSV uses UTF-8 and blanks for nulls. Parquet stores strings unless specified below. Keep identifiers as strings, including in spreadsheet imports. The primary key is `publication_path`. For reviewed evidence also match `sha256` to avoid silently carrying decisions across replacements.

| Fields | Meaning |
| --- | --- |
| `source`, `source_id`, `record_id` | Catalogue provider, provider-specific ID and derived `source:source_id`. One source record can have multiple files. |
| `document_id`, `parent_document_id` | Curated work group and optional parent work, which may have no separate file. |
| `title`, `language`, `edition`, `category` | Display title, language code, edition and descriptive category. Labels may be provisional. |
| `fiscal_year`, `approved_on`, `authority` | Integer Solar Hijri year, reported approval date as text and approving body. |
| `kind`, `document_type`, `scope`, `role` | Folder family, specific classification, subject scope and file function. |
| `annex_number`, `part_number` | Positive integers. An annex can have multiple ordered parts. |
| `annex_number_source` | Either `raw_metadata` or `publication_id` when a number is known. |
| `publication_path`, `archive_path` | Repository-relative download path and optional legacy provenance path. |
| `format`, `bytes`, `sha256` | Lowercase format, 64-bit byte count and lowercase hexadecimal digest of the exact file. |
| `source_url`, `source_page` | Original download or article URL and referring page. Unknown links may be null. |
| `retrieval_source`, `retrieval_url` | Alternate provider and retrieval link, supplied together. |
| `acquisition`, `availability_evidence` | Notes about collection and source availability. |
| `pdf_pages`, `scan_page`, `bundle_pages` | Integer PDF page count, loose scan ordinal or number of captured ZIP images. |
| `bundle_manifest`, `uncaptured_pages` | Internal manifest path and comma-separated original page ordinals missing within the observed sequence. Derived from outer `uncaptured_page_numbers`, checked against the ZIP in full mode. |
| `preferred`, `later_amendments_mentioned` | Nullable booleans for HTML preference and amendment wording. |
| `qavanin_document_id` | Internal legal database key, separate from the page ID. |
| `parent_pdf_filename`, `parent_pdf_url`, `parent_pdf_sha256` | Parent scan identity for an excerpt. |
| `parent_pdf_pages`, `parent_page_verification` | Inclusive 1-based physical ranges such as `2-5, 9` and verification notes. |
| `quality_flags` | Semicolon-separated issue codes. See [known issues](KNOWN_ISSUES.md). |

## Classifications

The builder's `KINDS` mapping defines accepted type and folder combinations.

| Kind | Document types |
| --- | --- |
| law | budget_law, annex, amendment, correction, supplementary_law, appropriation_authorization, parliament_budget, law_section, tables_and_annexes, foreign_exchange_budget, revised_budget, interim_spending, parliament_only, plan_organization_only |
| bill | budget_bill, bill_annex, proposed_budget |
| circular | circular, circular_annex |
| implementation-rules | implementation_rules |
| supporting-documents | supporting_document, supplementary_information, parliamentary_record, signature_page |

Current scopes are National, Institution, Interim and Proceedings. Roles include publication, budget_law_section, law_book_excerpt, legal_text, gazette_pdf, letter_pdf, gazette_scan_bundle and letter_scan_bundle. Sources are mporg, mporg-archive, qavanin, majlis, majlis-law-collection, mashruteh and wikimedia.

## Related tables

- [Coverage](../metadata/coverage.csv) groups files by fiscal year. Counts include editions. Lists of sources, candidate paths and annex numbers use semicolons.
- [Interim months](../metadata/interim-month-coverage.csv) uses fiscal year and month number as a composite key.
- [Issues](../metadata/issues.csv) can contain multiple observations for one path and hash. A related path identifies the counterpart in a length comparison.
- [Rights](../metadata/rights.csv) has one entry per path and hash. The publication_status field accepts pending, approved or withheld. Approval requires a nonempty decision_basis. See [evidence categories](RIGHTS.md).
