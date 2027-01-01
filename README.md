---
pretty_name: BudgetIR — Iranian Budget Documents
language:
- fa
license: unknown
tags:
- iran
- public-finance
- government-budgets
- legislation
- historical-documents
- ocr
size_categories:
- 1K<n<10K
configs:
- config_name: default
  data_files:
  - split: documents
    path: index.parquet
---

# BudgetIR · اسناد بودجه ایران

**1303–1406 Solar Hijri · 104 fiscal years · 1,332 catalogued files · 4.39 GB in the source archive**

BudgetIR collects Persian-language budget laws, bills, annexes, preparation circulars, implementation rules and supporting material from Iran. Use the catalogue to locate a particular edition, compare published tables across years or select page images for Persian OCR research.

**v0.1.0 · Inventory reviewed 2027-01-01.** See the [rights and attribution guide](docs/RIGHTS.md) and [file-level evidence register](metadata/rights.csv) before reuse. The v0.1.0 Hugging Face selection includes all 1,332 original files. Source-specific rights and attribution requirements still apply.

## دربارهٔ مجموعه

این مجموعه شامل قوانین و لوایح بودجهٔ ایران، پیوست‌ها، بخشنامه‌های تهیه و تنظیم بودجه، ضوابط اجرایی و اسناد پشتیبان از سال ۱۳۰۳ تا ۱۴۰۶ هجری شمسی است. برای هر سال دست‌کم یک سند در فهرست ثبت شده است. هر ۱٬۳۳۲ پرونده برای انتشار در نسخهٔ ۰٫۱٫۰ در هاگینگ‌فیس انتخاب شده‌اند. شرایط بازنشر و ذکر منبع هر پرونده همچنان به منبع آن بستگی دارد. در برخی سال‌ها فقط مجوزهای موقت پرداخت شناسایی شده‌اند و ممکن است جداول یا پیوست‌های بودجه در مجموعه موجود نباشند.

برای جست‌وجوی اسناد از [فهرست پرونده‌ها](index.csv) و برای بررسی وضعیت هر سال از [جدول پوشش سالانه](metadata/coverage.csv) استفاده کنید. شمارهٔ پیوست در ستون `annex_number` و شمارهٔ بخش در ستون `part_number` آمده است. پیش از استخراج داده یا آموزش مدل، [مشکلات شناخته‌شده](docs/KNOWN_ISSUES.md) و وضعیت حقوق بازنشر را بررسی کنید.

## What is available?

| Files | Contents |
| ---: | --- |
| 726 PDFs | 90,168 pages across books, excerpts, tables, annexes and official correspondence |
| 261 ZIPs | 5,584 original scan images with an internal page manifest |
| 345 HTML files | Captured legal pages and parliamentary transcriptions |

The 1,332 files represent 824 source records and 614 document groups. There are 1,331 distinct file hashes. Formats and editions can overlap, so adding PDF pages and images overstates unique page coverage.

### Find a year

[Annual coverage](metadata/coverage.csv) has one row per fiscal year. The status describes evidence in this collection. A printed law may consist of a short gazette publication with no detailed tables.

| Status | Years | Interpretation |
| --- | ---: | --- |
| `annual_law_printed_representation` | 93 | A national annual law appears in PDF or scanned form. |
| `interim_authorizations_only` | 10 | Interim spending authority was identified for 1305, 1323–1327, 1329–1331 and 1333. No conventional national annual law was identified for those years. |
| `bill_year_pending_enactment` | 1 | 1406 was a prospective bill year at capture. |

For the ten interim years, [monthly coverage](metadata/interim-month-coverage.csv) records explicit authorizations for 96 of 120 months, four catalogue leads awaiting retrieval and 20 months without an identified authorization. This measures documentary evidence of authority to spend. Actual expenditure requires separate evidence.

Use `main_volume_candidates` to find possible budget books. Check `enacted_annex_numbers`, `bill_annex_numbers` and `circular_annex_numbers` separately. Lists use a semicolon delimiter. Combined volumes can contain additional annexes. An empty list means no separate numbered file was identified. Counts include alternate editions and duplicate files.

## Work with the catalogue

The Git repository contains the source manifests, indexes, reports, documentation and tools. The intended project locations are the [GitHub catalogue](https://github.com/Open-Data-for-Iran/budget-documents) and [Hugging Face dataset](https://huggingface.co/datasets/OD4IR/budget-documents). The Hub distribution includes only approved original files. The catalogue works offline.

See the [CLI and Python API guide](docs/USAGE.md) for installation, filters and examples. To explore the local catalogue, run these commands from a checkout.

```sh
uv run budget-documents summary
uv run budget-documents search --year 1402 --annex 2 --limit 5
uv run budget-documents coverage --years 1390-1404 --json
```

Use the same filters in Python after installing the package with `uv sync --locked`.

```python
from budget_documents import Catalogue

catalogue = Catalogue(".")
laws = catalogue.search(year=1403, kind="law", format="pdf")
print(catalogue.summary(source="mporg"))
```

From a Git checkout with [uv](https://docs.astral.sh/uv/) installed, validate the catalogue and preview a selection locally.

```sh
uv run --locked budget-documents check
uv run --locked budget-documents download --year 1403 --dry-run
```

Once approved files are hosted, use the commands below to restore those files. Filters combine by intersection. The downloader skips unavailable files in mixed selections and reports an error if none can be restored or verified.

```sh
uv run budget-documents download --year 1403
uv run budget-documents download --years 1390-1404 --kind law
uv run budget-documents download --source mporg --document-type bill_annex
uv run budget-documents download
```

Use `--repo OWNER/DATASET` or `HF_DATASET_ID` to override the planned destination. Use `--revision` to select a matching dataset tag or commit. The downloader pins a single revision, verifies hashes, skips valid files and stops on mismatches. The local manifests define which bytes are expected. The Hub cache may need additional space. See the [schema](docs/SCHEMA.md) for available filters and fields.

## Check availability

The Hub viewer reads [index.parquet](index.parquet) as one split named `documents`. [index.csv](index.csv) has the same columns. Load identifiers as strings to preserve long numeric IDs. Match each row to [the register](metadata/rights.csv) by both path and checksum. An indexed path may exist only in the curator’s archive.

```python
import duckdb

approved = duckdb.sql("""
    SELECT i.fiscal_year, i.title, i.publication_path
    FROM 'index.parquet' AS i
    JOIN read_csv('metadata/rights.csv', all_varchar = true) AS r
      USING (publication_path, sha256)
    WHERE r.publication_status = 'approved'
    ORDER BY i.publication_path
""").fetchall()
print(len(approved))
```

## Reading the catalogue

| Fields | Meaning |
| --- | --- |
| `publication_path`, `format`, `bytes`, `sha256` | Repository-relative filename, format, size and checksum. Use the path to join [issues.csv](metadata/issues.csv). |
| `record_id`, `source`, `source_id` | A record at one source can contain several files. The record key combines source and its ID. |
| `document_id`, `parent_document_id` | Related editions share a group where identified. A parent can group named parts. Group membership does not guarantee page alignment. |
| `fiscal_year`, `approved_on` | Solar Hijri year and source-reported approval date. Combined years use the later fiscal year. |
| `kind`, `document_type`, `scope`, `role` | Publication family, specific type, scope and file function. For annual national laws select `budget_law` and `National`. |
| `annex_number`, `annex_number_source`, `part_number` | Separate integer fields for annex and part. 183 annex numbers come from raw metadata and 25 from explicit publication IDs. Unknown or inapplicable values are null. |
| `pdf_pages`, `bundle_pages`, `uncaptured_pages` | Local PDF length, captured image count and comma-separated missing source ordinals within a scan sequence. |
| `quality_flags` | Semicolon-separated observations. A blank value means no listed issue was recorded. |
| `preferred`, `later_amendments_mentioned` | HTML selection and a textual amendment indicator. Multiple sources may be preferred. Neither field establishes the original enacted wording. |
| `source_url`, `source_page`, `retrieval_url`, `archive_path` | Original URL, referring page, alternate retrieval location and historical archive path where known. Use `publication_path` for downloads. |

Each year/kind/source folder has a canonical `manifest.yaml`. A scan ZIP contains its own `manifest.yaml` with page numbers, source URLs and checksums. ZIPs were assembled locally from captured images. Excerpts retain parent PDF hashes and 1-based inclusive page ranges where documented.

## Sources and responsible use

The collection draws on Qavanin (765 files), MPORG website (231), Majlis law collections (135), historical MPORG archive (107), Majlis legal texts (83), Mashruteh (8) and other Wikimedia material (3). See [source history](docs/SOURCES.md) and [known issues](docs/KNOWN_ISSUES.md) for provenance, capture gaps and edition differences.

Treat archived HTML as untrusted input and extract text without executing scripts. Check legal text against a specific printed edition before using it as OCR ground truth. Deduplicate by hash and keep related document groups and overlapping excerpts together when creating evaluation splits.

### Licensing

| Material | Terms |
| --- | --- |
| Software, tests and automation | [MIT](LICENSE) |
| Original catalogue metadata, indexes, manifests and reports | [CC0 1.0](LICENSES/CC0-1.0.txt) |
| Original documentation, including this card | [CC BY 4.0](LICENSES/CC-BY-4.0.txt) |
| Third-party documents, extracts, scans and quoted material | [Source-specific rights](docs/RIGHTS.md) |

برای کد از مجوز MIT، برای فراداده‌های تولیدشده در پروژه از CC0 و برای مستندات از CC BY 4.0 استفاده شده است. این مجوزها شامل اصل اسناد گردآوری‌شده نمی‌شوند.

For documentation credit OD4IR contributors, *BudgetIR — Iranian Budget Documents*, v0.1.0, link to the source and [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) and describe changes. We welcome citations of the metadata. Identify original publications separately by title, fiscal year, source, record ID and file hash.

See [maintenance instructions](CONTRIBUTING.md) to reproduce the indexes and coverage report.
