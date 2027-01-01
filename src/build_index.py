"""Validate the publication manifests and rebuild the flat file index."""
from collections import Counter, defaultdict
import argparse
import csv
import hashlib
from pathlib import Path, PurePosixPath
import re
import tempfile
import zipfile

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[1]
KINDS = {
    "budget_bill": "bill",
    "bill_annex": "bill",
    "budget_law": "law",
    "annex": "law",
    "circular": "circular",
    "circular_annex": "circular",
    "implementation_rules": "implementation-rules",
    "supporting_document": "supporting-documents",
    "supplementary_information": "supporting-documents",
    "amendment": "law",
    "correction": "law",
    "supplementary_law": "law",
    "appropriation_authorization": "law",
    "parliament_budget": "law",
    "law_section": "law",
    "tables_and_annexes": "law",
    "foreign_exchange_budget": "law",
    "revised_budget": "law",
    "proposed_budget": "bill",
    "interim_spending": "law",
    "parliament_only": "law",
    "plan_organization_only": "law",
    "parliamentary_record": "supporting-documents",
    "signature_page": "supporting-documents",
}
FORMATS = {"pdf": {".pdf"}, "gif": {".gif"}, "jpg": {".jpg", ".jpeg"}, "zip": {".zip"}, "html": {".html", ".htm"}}
EXTENSIONS = set().union(*FORMATS.values())
FIELDS = (
    "record_id", "document_id", "source", "source_id", "title",
    "fiscal_year", "kind", "document_type", "category", "scope",
    "edition", "language", "source_url", "source_page", "retrieval_source", "retrieval_url", "acquisition",
    "role", "format", "bytes", "sha256", "pdf_pages",
    "publication_path", "archive_path", "availability_evidence",
    "scan_page", "approved_on", "authority", "qavanin_document_id",
    "bundle_pages", "bundle_manifest", "preferred", "later_amendments_mentioned",
    "parent_pdf_filename", "parent_pdf_url", "parent_pdf_sha256", "parent_pdf_pages",
    "parent_page_verification", "parent_document_id", "part_number",
    "annex_number", "annex_number_source", "quality_flags", "uncaptured_pages",
)
FILE_FIELDS = set(FIELDS) - {
    "record_id", "source", "fiscal_year", "kind", "publication_path", "quality_flags", "uncaptured_pages"
} | {"path", "uncaptured_page_numbers"}
REQUIRED = {
    "source_id", "document_id", "title", "document_type",
    "source_url", "format", "bytes", "sha256", "path",
}


class UniqueLoader(yaml.SafeLoader):
    """Reject duplicate mapping keys instead of silently overwriting them."""


def construct_mapping(loader, node):
    pairs = loader.construct_pairs(node)
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate YAML key: {key!r}")
        result[key] = value
    return result


UniqueLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, construct_mapping
)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def relative_path(value):
    if not isinstance(value, str) or "\\" in value or ":" in value:
        raise ValueError(f"Invalid relative path: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute() or not path.parts or ".." in path.parts or path.as_posix() != value:
        raise ValueError(f"Invalid relative path: {value!r}")
    return path


def validate_bundle(path, item, year, kind, source, *, full):
    """Validate the manifest and original image bytes inside a publication ZIP."""
    count = item.get("bundle_pages")
    if (type(count) is not int or count <= 0 or item.get("bundle_manifest") != "manifest.yaml"
            or item.get("scan_page") is not None or item.get("pdf_pages") is not None
            or item.get("role") not in {"gazette_scan_bundle", "letter_scan_bundle"}):
        raise ValueError(f"Invalid scan bundle metadata: {path}")
    declared = item.get("uncaptured_page_numbers", [])
    if (not isinstance(declared, list)
            or any(type(n) is not int or not 1 <= n < count + len(declared) for n in declared)
            or declared != sorted(set(declared))):
        raise ValueError(f"Invalid missing scan numbers: {path}")
    if not full:
        return declared
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        names = [entry.filename for entry in members]
        if len(names) != count + 1 or len({n.casefold() for n in names}) != len(names):
            raise ValueError(f"Invalid scan bundle inventory: {path}")
        data = yaml.load(archive.read("manifest.yaml").decode("utf-8"), Loader=UniqueLoader)
        required = {
            "schema_version", "fiscal_year", "kind", "source", "source_id",
            "document_id", "role", "files"
        }
        if not isinstance(data, dict) or not required <= set(data) or set(data) - required - {"uncaptured_page_numbers"}:
            raise ValueError(f"Invalid internal manifest: {path}")
        if (data["schema_version"], str(data["fiscal_year"]), data["kind"], data["source"],
                data["source_id"], data["document_id"], data["role"]) != (
                    1, str(year), kind, source, item["source_id"], item["document_id"], item["role"]):
            raise ValueError(f"Internal manifest identity mismatch: {path}")
        files = data["files"]
        if not isinstance(files, list) or len(files) != count:
            raise ValueError(f"Invalid internal page count: {path}")
        expected = ["manifest.yaml"]
        observed = []
        for file in files:
            if not isinstance(file, dict):
                raise ValueError(f"Invalid internal page entry: {path}")
            page = file.get("scan_page")
            if (type(page) is not int or page <= 0 or (observed and page <= observed[-1])
                    or file.get("source_id") != item["source_id"]
                    or file.get("document_id") != item["document_id"]
                    or file.get("role") + "_bundle" != item["role"]
                    or not isinstance(file.get("source_url"), str) or not file["source_url"]
                    or file.get("format") not in {"gif", "jpg", "tif"}
                    or not isinstance(file.get("archive_path"), str) or not file["archive_path"]):
                raise ValueError(f"Invalid internal page metadata: {path}, page {page}")
            observed.append(page)
            name = relative_path(file["path"]).as_posix()
            if name != f"pages/{page:03d}.{file['format']}":
                raise ValueError(f"Invalid internal page filename: {name}")
            expected.append(name)
            entry = archive.getinfo(name)
            if type(file.get("bytes")) is not int or file["bytes"] <= 0 or entry.file_size != file["bytes"]:
                raise ValueError(f"Internal page size mismatch: {path}/{name}")
            with archive.open(entry) as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            if actual != file.get("sha256"):
                raise ValueError(f"Internal page hash mismatch: {path}/{name}")
        uncaptured = sorted(set(range(1, observed[-1] + 1)) - set(observed))
        if data.get("uncaptured_page_numbers", []) != uncaptured or declared != uncaptured:
            raise ValueError(f"Unaccounted-for gaps in original page sequence: {path}")
        if names != expected:
            raise ValueError(f"Internal page order or membership mismatch: {path}")

        return uncaptured


def collect(root=ROOT, *, full=False):
    root = root.resolve()
    rows = []
    seen = set()
    data_dir = root / "data"
    for manifest in sorted(data_dir.glob("*/*/*/manifest.yaml")):
        year, kind, source = manifest.parent.relative_to(data_dir).parts
        data = yaml.load(manifest.read_text(encoding="utf-8"), Loader=UniqueLoader)
        if not isinstance(data, dict) or set(data) != {
            "schema_version", "fiscal_year", "kind", "source", "files"
        }:
            raise ValueError(f"Invalid manifest header: {manifest}")
        if (data["schema_version"], str(data["fiscal_year"]), data["kind"], data["source"]) != (
            1, year, kind, source
        ) or type(data["fiscal_year"]) is not int:
            raise ValueError(f"Manifest header does not match directory: {manifest}")
        if not isinstance(data["files"], list) or not data["files"]:
            raise ValueError(f"No files: {manifest}")
        for item in data["files"]:
            if not isinstance(item, dict) or REQUIRED - item.keys() or item.keys() - FILE_FIELDS:
                raise ValueError(f"Invalid file fields: {manifest}: {item!r}")
            if any(not isinstance(item[key], str) or not item[key] for key in
                   ("source_id", "document_id", "title", "document_type")):
                raise ValueError(f"Missing string metadata: {manifest}: {item!r}")
            if item["source_url"] is None:
                if (source not in {"mporg-archive", "majlis-law-collection"}
                        or not isinstance(item.get("archive_path"), str) or not item["archive_path"]
                        or not isinstance(item.get("availability_evidence"), str) or not item["availability_evidence"]):
                    raise ValueError(f"Unknown original URL requires documented archive provenance: {manifest}")
            elif not isinstance(item["source_url"], str) or not item["source_url"]:
                raise ValueError(f"Invalid source URL: {manifest}")
            retrieval_source, retrieval_url = item.get("retrieval_source"), item.get("retrieval_url")
            if retrieval_source is not None or retrieval_url is not None:
                if (not isinstance(retrieval_source, str) or not retrieval_source
                        or not isinstance(retrieval_url, str) or not retrieval_url.startswith(("https://", "http://"))):
                    raise ValueError(f"Invalid retrieval provenance: {manifest}")
            if source == "majlis-law-collection":
                if (item["format"] != "pdf" or item.get("role") not in {"law_book_excerpt", "budget_law_section", "publication"}
                        or not retrieval_source or not retrieval_url or item["source_url"] is not None):
                    raise ValueError(f"Law collection PDFs require separate retrieval provenance: {manifest}")
                if item["role"] == "law_book_excerpt" and not item.get("parent_pdf_sha256"):
                    raise ValueError(f"Law book excerpt requires parent provenance: {manifest}")
            if KINDS.get(item["document_type"]) != kind:
                raise ValueError(f"Incorrect document kind: {manifest}: {item['document_type']}")
            rel = relative_path(item["path"])
            path = manifest.parent.joinpath(*rel.parts)
            name = path.relative_to(root).as_posix()
            if (not path.resolve().is_relative_to(manifest.parent.resolve())
                    or not path.resolve().is_relative_to(root)
                    or name.casefold() in seen or (full and not path.is_file())
                    or path.suffix.lower() not in FORMATS.get(item["format"], set())):
                raise ValueError(f"Missing, duplicate or invalid asset path: {name}")
            if type(item["bytes"]) is not int or item["bytes"] <= 0 or (full and path.stat().st_size != item["bytes"]):
                raise ValueError(f"File size mismatch: {name}")
            if not isinstance(item["sha256"], str) or not re.fullmatch("[0-9a-f]{64}", item["sha256"]) or (full and digest(path) != item["sha256"]):
                raise ValueError(f"SHA-256 mismatch: {name}")
            if item.get("pdf_pages") is not None and (type(item["pdf_pages"]) is not int or item["pdf_pages"] <= 0):
                raise ValueError(f"Invalid PDF page count: {name}")
            number = item.get("annex_number")
            origin = item.get("annex_number_source")
            if number is not None or origin is not None:
                if (type(number) is not int or number < 1
                        or item["document_type"] not in {"annex", "bill_annex", "circular_annex"}
                        or origin not in {"raw_metadata", "publication_id"}):
                    raise ValueError(f"Invalid annex metadata: {name}")
            match = re.search(r"-annex-(\d+)\b", item["document_id"])
            if (match and int(match[1]) != number) or (origin == "publication_id" and not match):
                raise ValueError(f"Annex number disagrees with publication ID: {name}")
            missing = []
            if item["format"] == "zip":
                missing = validate_bundle(path, item, year, kind, source, full=full)
            elif item["format"] in {"gif", "jpg"}:
                if item.get("pdf_pages") is not None or type(item.get("scan_page")) is not int or item["scan_page"] <= 0:
                    raise ValueError(f"Invalid image page metadata: {name}")
            elif item["format"] == "html":
                if (item.get("pdf_pages") is not None or item.get("scan_page") is not None
                        or item.get("role") != "legal_text" or type(item.get("preferred")) is not bool):
                    raise ValueError(f"Invalid legal HTML metadata: {name}")
            elif item.get("scan_page") is not None:
                raise ValueError(f"Unexpected image page number for PDF: {name}")
            if item["format"] != "zip" and ("uncaptured_page_numbers" in item or item.get("bundle_pages") is not None or item.get("bundle_manifest") is not None):
                raise ValueError(f"Unexpected bundle metadata: {name}")
            for flag in ("preferred", "later_amendments_mentioned"):
                if item.get(flag) is not None and type(item[flag]) is not bool:
                    raise ValueError(f"Invalid {flag} flag: {name}")
            parent_fields = ("parent_pdf_filename", "parent_pdf_url", "parent_pdf_sha256", "parent_pdf_pages", "parent_page_verification")
            if any(item.get(k) is not None for k in parent_fields):
                if (item["format"] != "pdf" or item.get("role") != "law_book_excerpt"
                        or not all(isinstance(item.get(k), str) and item[k] for k in parent_fields)
                        or not re.fullmatch("[0-9a-f]{64}", item["parent_pdf_sha256"])):
                    raise ValueError(f"Invalid parent provenance: {name}")
                page_count = 0
                for part in item["parent_pdf_pages"].split(", "):
                    match = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
                    if not match:
                        raise ValueError(f"Invalid parent page range: {name}")
                    start, end = int(match[1]), int(match[2] or match[1])
                    if start < 1 or end < start:
                        raise ValueError(f"Invalid parent page range: {name}")
                    page_count += end - start + 1
                if item.get("pdf_pages") != page_count:
                    raise ValueError(f"Parent page range count mismatch: {name}")
            if item.get("part_number") is not None and (
                type(item["part_number"]) is not int or item["part_number"] < 1
                or (not item.get("parent_document_id") and number is None)
            ):
                raise ValueError(f"Invalid section metadata: {name}")
            seen.add(name.casefold())
            row = {field: item.get(field) for field in FIELDS}
            row.update(record_id=f"{source}:{item['source_id']}", source=source,
                       fiscal_year=int(year), kind=kind, publication_path=name,
                       uncaptured_pages=", ".join(map(str, missing)) or None)
            rows.append(row)
    if not rows:
        raise ValueError("No publication files found")
    actual = {p.relative_to(root).as_posix().casefold() for p in data_dir.rglob("*")
              if p.is_file() and p.suffix.lower() in EXTENSIONS}
    if actual - seen or (full and actual != seen):
        raise ValueError(f"Asset inventory mismatch: unlisted={sorted(actual - seen)}, missing={sorted(seen - actual)}")
    return sorted(rows, key=lambda row: row["publication_path"])


# Final pages with invalid compressed streams in both MuPDF and Poppler.
# Bind each observation to the original bytes, even if a file moves.
STREAM_ERRORS = {
    "35e01886f8fe12d2a9ecdefec532ae15d757a8857538af562c7f870002b2d999": 180,
    "d24b307a4048c224114983f7298c4652d38eda0629908a7ebd34d21e658d3e5d": 694,
    "ad9c929346b08cfef9291857ef1c51e8b44c6f5d616c8d5ac89de92ee4caa106": 428,
    "5d03969d84878a0c4cdfd1fd747854dbb063c8c1b90ce233d1ec7beda473be6f": 322,
}


def annotate_issues(rows):
    pairs = defaultdict(dict)
    for row in rows:
        role = row["role"]
        if role in {"letter_pdf", "gazette_pdf", "letter_scan_bundle", "gazette_scan_bundle"}:
            key = row["record_id"], role.split("_")[0]
            pairs[key][row["format"]] = row

    issues = []
    for row in rows:
        flags = []

        def report(code, pages, detail, related=None):
            flags.append(code)
            issues.append(dict(fiscal_year=row["fiscal_year"], publication_path=row["publication_path"],
                               sha256=row["sha256"], issue=code, pages=pages, detail=detail,
                               related_path=related))

        if page := STREAM_ERRORS.get(row["sha256"]):
            if row["pdf_pages"] != page:
                raise ValueError(f"Unexpected terminal page for {row['publication_path']}")
            report("pdf_stream_error", page, "Final page renders blank in MuPDF and Poppler. Content loss unknown.")
        if missing := row["uncaptured_pages"]:
            report("scan_gap", missing, "Source page numbers absent from the captured sequence.")
        pair = pairs.get((row["record_id"], (row["role"] or "").split("_")[0]), {})
        if row["format"] in pair and len(pair) == 2:
            pdf, scans = pair["pdf"], pair["zip"]
            if pdf["pdf_pages"] != scans["bundle_pages"]:
                other = scans if row is pdf else pdf
                report("length_difference", None,
                       f"PDF page count {pdf['pdf_pages']}, scan count {scans['bundle_pages']}. Check alignment.",
                       other["publication_path"])
        row["quality_flags"] = "; ".join(flags) or None
    return issues


# Reviewed observations supplement the file counts. Revisit when adding material.
YEAR_NOTES = {
    1325: "Only Azar–Dey authorization HTML for national spending. The Parliament PDF is institutional.",
    1332: "National enactment with Gazette PDF, HTML and scans.",
    1353: "Ten named law sections. Annex inventory unverified.",
    1354: "Ten named law sections. Annex inventory unverified.",
    1373: "The additional glossary edition in the archive omits detailed tables.",
    1381: "Only part 2 of the main volume is catalogued.",
    1382: "Main volume parts 1–4 catalogued.",
    1402: "Combined tables and annexes. Do not infer omissions from standalone annex numbers.",
    1406: "Prospective budget year at capture.",
}


def annual_coverage(rows):
    years = defaultdict(list)
    for row in rows:
        years[row["fiscal_year"]].append(row)
    for year, assets in sorted(years.items()):
        types = Counter(x["document_type"] for x in assets)
        formats = Counter(x["format"] for x in assets)

        def values(items, field):
            return "; ".join(map(str, sorted({x[field] for x in items if x[field] is not None})))

        def national(kind):
            return [x for x in assets if x["document_type"] == kind and x["scope"] == "National"]

        laws = national("budget_law")
        sections = national("law_section")
        main = [x for x in laws if x["format"] == "pdf" and x["role"] == "publication"
                and x["source"] in {"mporg", "mporg-archive", "majlis-law-collection"}]
        if any(x["format"] in {"pdf", "zip"} for x in laws):
            status = "annual_law_printed_representation"
        elif laws:
            status = "annual_law_text_only"
        elif types["interim_spending"]:
            status = "interim_authorizations_only"
        elif national("budget_bill"):
            status = "bill_year_pending_enactment"
        else:
            status = "no_annual_law_identified"

        result = dict(
            fiscal_year=year, coverage_status=status,
            source_count=len({x["source"] for x in assets}), sources=values(assets, "source"),
            assets=len(assets), pdfs=formats["pdf"], html=formats["html"], scan_bundles=formats["zip"],
            scan_images=sum(x["bundle_pages"] or 0 for x in assets),
            pdf_pages=sum(x["pdf_pages"] or 0 for x in assets), bytes=sum(x["bytes"] for x in assets),
            national_law_assets=len(laws), national_law_records=len({x["record_id"] for x in laws}),
            law_pdf_pages=sum(x["pdf_pages"] or 0 for x in laws),
            national_law_sources=values(laws, "source"), law_sections=len(sections),
            main_volume_status=("published_main_volume_candidate" if main else
                                "law_sections_only" if sections else "no_separate_main_volume_identified"),
            main_volume_candidates=values(main, "publication_path"),
            combined_tables_annex_assets=types["tables_and_annexes"],
            national_bill_assets=len(national("budget_bill")), proposed_budget_assets=types["proposed_budget"],
            circular_assets=types["circular"], implementation_rules_assets=types["implementation_rules"],
            interim_assets=types["interim_spending"],
            interim_html_records=len({x["record_id"] for x in assets
                                      if x["document_type"] == "interim_spending" and x["format"] == "html"}),
            institutional_assets=sum(x["scope"] == "Institution" for x in assets),
            flagged_assets=sum(bool(x["quality_flags"]) for x in assets), notes=YEAR_NOTES.get(year),
        )
        for prefix, kind in (("enacted", "annex"), ("bill", "bill_annex"), ("circular", "circular_annex")):
            annexes = [x for x in assets if x["document_type"] == kind]
            result[prefix + "_annex_assets"] = len(annexes)
            result[prefix + "_annex_numbers"] = values(annexes, "annex_number")
        yield result


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_indexes(root, rows, check=False):
    issues = annotate_issues(rows)
    coverage = list(annual_coverage(rows))
    metadata = root / "metadata"
    if not check:
        metadata.mkdir(exist_ok=True)

    def destination(report):
        return (root if report.name == "index.csv" else metadata) / report.name

    # Stage all outputs before replacing existing derived indexes.
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        csv_path = Path(tmp) / "index.csv"
        parquet_path = Path(tmp) / "index.parquet"
        write_csv(csv_path, rows, FIELDS)
        reports = [csv_path, Path(tmp) / "coverage.csv", Path(tmp) / "issues.csv"]
        write_csv(reports[1], coverage, list(coverage[0]))
        write_csv(reports[2], issues, ["fiscal_year", "publication_path", "sha256", "issue",
                                       "pages", "detail", "related_path"])
        if check:
            with (metadata / "rights.csv").open(encoding="utf-8-sig", newline="") as stream:
                rights = Counter((x["publication_path"], x["sha256"]) for x in csv.DictReader(stream))
            if rights != Counter((x["publication_path"], x["sha256"]) for x in rows):
                raise ValueError("Review metadata/rights.csv for new, changed or removed files")
            for report in reports:
                current = destination(report)
                if not current.exists() or current.read_text(encoding="utf8") != report.read_text(encoding="utf8"):
                    raise ValueError(f"Stale or missing {report.name}. Rebuild with src/build_index.py")
            with duckdb.connect() as db:
                result = db.execute("SELECT * FROM read_parquet(?) ORDER BY publication_path",
                                    [str(root / "index.parquet")])
                if tuple(col[0] for col in result.description) != FIELDS or result.fetchall() != [
                        tuple(row[field] for field in FIELDS) for row in rows]:
                    raise ValueError("Stale index.parquet. Rebuild with src/build_index.py")
            return
        types = {"annex_number": "INTEGER", "fiscal_year": "INTEGER", "bytes": "BIGINT", "pdf_pages": "INTEGER", "scan_page": "INTEGER", "bundle_pages": "INTEGER", "part_number": "INTEGER", "preferred": "BOOLEAN", "later_amendments_mentioned": "BOOLEAN"}
        with duckdb.connect() as db:
            db.execute("CREATE TABLE files (" + ", ".join(
                f'"{field}" {types.get(field, "VARCHAR")}' for field in FIELDS
            ) + ")")
            db.executemany("INSERT INTO files VALUES (" + ", ".join("?" for _ in FIELDS) + ")",
                           [tuple(row[field] for field in FIELDS) for row in rows])
            db.execute("COPY files TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [str(parquet_path)])
            restored = db.execute("SELECT * FROM read_parquet(?) ORDER BY publication_path",
                                  [str(parquet_path)]).fetchall()
            assert restored == [tuple(row[field] for field in FIELDS) for row in rows]
        for report in reports:
            report.replace(destination(report))
        parquet_path.replace(root / "index.parquet")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare generated reports and rights entries without updating them.")
    parser.add_argument("--full", action="store_true", help="Require every asset and verify hashes and ZIP contents.")
    args = parser.parse_args()
    rows = collect(full=args.full)
    write_indexes(ROOT, rows, check=args.check)
    mode = "Full archive" if args.full else "Metadata only"
    print(f"{mode} validated for {len(rows)} assets ({sum(row['format'] == 'pdf' for row in rows)} PDFs); {sum(row['bytes'] for row in rows):,} bytes; "
          f"{len({row['sha256'] for row in rows})} distinct hashes; "
          f"{sum(row.get('bundle_pages') or 0 for row in rows)} bundled scan pages.")


if __name__ == "__main__":
    main()
