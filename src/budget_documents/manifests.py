"""Read and validate source metadata and, optionally, the original files."""

import hashlib
import re
import zipfile
from pathlib import PurePosixPath

import yaml

from .schema import EXTENSIONS, FIELDS, FILE_FIELDS, FORMATS, KINDS, REQUIRED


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


UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, construct_mapping)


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
    if (
        type(count) is not int
        or count <= 0
        or item.get("bundle_manifest") != "manifest.yaml"
        or item.get("scan_page") is not None
        or item.get("pdf_pages") is not None
        or item.get("role") not in {"gazette_scan_bundle", "letter_scan_bundle"}
    ):
        raise ValueError(f"Invalid scan bundle metadata: {path}")
    declared = item.get("uncaptured_page_numbers", [])
    if (
        not isinstance(declared, list)
        or any(type(n) is not int or not 1 <= n < count + len(declared) for n in declared)
        or declared != sorted(set(declared))
    ):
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
            "schema_version",
            "fiscal_year",
            "kind",
            "source",
            "source_id",
            "document_id",
            "role",
            "files",
        }
        if (
            not isinstance(data, dict)
            or not required <= set(data)
            or set(data) - required - {"uncaptured_page_numbers"}
        ):
            raise ValueError(f"Invalid internal manifest: {path}")
        if (
            data["schema_version"],
            str(data["fiscal_year"]),
            data["kind"],
            data["source"],
            data["source_id"],
            data["document_id"],
            data["role"],
        ) != (1, str(year), kind, source, item["source_id"], item["document_id"], item["role"]):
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
            if (
                type(page) is not int
                or page <= 0
                or (observed and page <= observed[-1])
                or file.get("source_id") != item["source_id"]
                or file.get("document_id") != item["document_id"]
                or file.get("role") + "_bundle" != item["role"]
                or not isinstance(file.get("source_url"), str)
                or not file["source_url"]
                or file.get("format") not in {"gif", "jpg", "tif"}
                or not isinstance(file.get("archive_path"), str)
                or not file["archive_path"]
            ):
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


def collect(root, *, full=False):
    root = root.resolve()
    rows = []
    seen = set()
    data_dir = root / "data"
    for manifest in sorted(data_dir.glob("*/*/*/manifest.yaml")):
        year, kind, source = manifest.parent.relative_to(data_dir).parts
        data = yaml.load(manifest.read_text(encoding="utf-8"), Loader=UniqueLoader)
        if not isinstance(data, dict) or set(data) != {
            "schema_version",
            "fiscal_year",
            "kind",
            "source",
            "files",
        }:
            raise ValueError(f"Invalid manifest header: {manifest}")
        if (data["schema_version"], str(data["fiscal_year"]), data["kind"], data["source"]) != (
            1,
            year,
            kind,
            source,
        ) or type(data["fiscal_year"]) is not int:
            raise ValueError(f"Manifest header does not match directory: {manifest}")
        if not isinstance(data["files"], list) or not data["files"]:
            raise ValueError(f"No files: {manifest}")
        for item in data["files"]:
            if not isinstance(item, dict) or REQUIRED - item.keys() or item.keys() - FILE_FIELDS:
                raise ValueError(f"Invalid file fields: {manifest}: {item!r}")
            if any(
                not isinstance(item[key], str) or not item[key]
                for key in ("source_id", "document_id", "title", "document_type")
            ):
                raise ValueError(f"Missing string metadata: {manifest}: {item!r}")
            if item["source_url"] is None:
                if (
                    source not in {"mporg-archive", "majlis-law-collection"}
                    or not isinstance(item.get("archive_path"), str)
                    or not item["archive_path"]
                    or not isinstance(item.get("availability_evidence"), str)
                    or not item["availability_evidence"]
                ):
                    raise ValueError(
                        f"Unknown original URL requires documented archive provenance: {manifest}"
                    )
            elif not isinstance(item["source_url"], str) or not item["source_url"]:
                raise ValueError(f"Invalid source URL: {manifest}")
            retrieval_source, retrieval_url = item.get("retrieval_source"), item.get("retrieval_url")
            if retrieval_source is not None or retrieval_url is not None:
                if (
                    not isinstance(retrieval_source, str)
                    or not retrieval_source
                    or not isinstance(retrieval_url, str)
                    or not retrieval_url.startswith(("https://", "http://"))
                ):
                    raise ValueError(f"Invalid retrieval provenance: {manifest}")
            if source == "majlis-law-collection":
                if (
                    item["format"] != "pdf"
                    or item.get("role") not in {"law_book_excerpt", "budget_law_section", "publication"}
                    or not retrieval_source
                    or not retrieval_url
                    or item["source_url"] is not None
                ):
                    raise ValueError(f"Law collection PDFs require separate retrieval provenance: {manifest}")
                if item["role"] == "law_book_excerpt" and not item.get("parent_pdf_sha256"):
                    raise ValueError(f"Law book excerpt requires parent provenance: {manifest}")
            if KINDS.get(item["document_type"]) != kind:
                raise ValueError(f"Incorrect document kind: {manifest}: {item['document_type']}")
            rel = relative_path(item["path"])
            path = manifest.parent.joinpath(*rel.parts)
            name = path.relative_to(root).as_posix()
            if (
                not path.resolve().is_relative_to(manifest.parent.resolve())
                or not path.resolve().is_relative_to(root)
                or name.casefold() in seen
                or (full and not path.is_file())
                or path.suffix.lower() not in FORMATS.get(item["format"], set())
            ):
                raise ValueError(f"Missing, duplicate or invalid asset path: {name}")
            if (
                type(item["bytes"]) is not int
                or item["bytes"] <= 0
                or (full and path.stat().st_size != item["bytes"])
            ):
                raise ValueError(f"File size mismatch: {name}")
            if (
                not isinstance(item["sha256"], str)
                or not re.fullmatch("[0-9a-f]{64}", item["sha256"])
                or (full and digest(path) != item["sha256"])
            ):
                raise ValueError(f"SHA-256 mismatch: {name}")
            if item.get("pdf_pages") is not None and (
                type(item["pdf_pages"]) is not int or item["pdf_pages"] <= 0
            ):
                raise ValueError(f"Invalid PDF page count: {name}")
            number = item.get("annex_number")
            origin = item.get("annex_number_source")
            if number is not None or origin is not None:
                if (
                    type(number) is not int
                    or number < 1
                    or item["document_type"] not in {"annex", "bill_annex", "circular_annex"}
                    or origin not in {"raw_metadata", "publication_id"}
                ):
                    raise ValueError(f"Invalid annex metadata: {name}")
            match = re.search(r"-annex-(\d+)\b", item["document_id"])
            if (match and int(match[1]) != number) or (origin == "publication_id" and not match):
                raise ValueError(f"Annex number disagrees with publication ID: {name}")
            missing = []
            if item["format"] == "zip":
                missing = validate_bundle(path, item, year, kind, source, full=full)
            elif item["format"] in {"gif", "jpg"}:
                if (
                    item.get("pdf_pages") is not None
                    or type(item.get("scan_page")) is not int
                    or item["scan_page"] <= 0
                ):
                    raise ValueError(f"Invalid image page metadata: {name}")
            elif item["format"] == "html":
                if (
                    item.get("pdf_pages") is not None
                    or item.get("scan_page") is not None
                    or item.get("role") != "legal_text"
                    or type(item.get("preferred")) is not bool
                ):
                    raise ValueError(f"Invalid legal HTML metadata: {name}")
            elif item.get("scan_page") is not None:
                raise ValueError(f"Unexpected image page number for PDF: {name}")
            if item["format"] != "zip" and (
                "uncaptured_page_numbers" in item
                or item.get("bundle_pages") is not None
                or item.get("bundle_manifest") is not None
            ):
                raise ValueError(f"Unexpected bundle metadata: {name}")
            for flag in ("preferred", "later_amendments_mentioned"):
                if item.get(flag) is not None and type(item[flag]) is not bool:
                    raise ValueError(f"Invalid {flag} flag: {name}")
            parent_fields = (
                "parent_pdf_filename",
                "parent_pdf_url",
                "parent_pdf_sha256",
                "parent_pdf_pages",
                "parent_page_verification",
            )
            if any(item.get(k) is not None for k in parent_fields):
                if (
                    item["format"] != "pdf"
                    or item.get("role") != "law_book_excerpt"
                    or not all(isinstance(item.get(k), str) and item[k] for k in parent_fields)
                    or not re.fullmatch("[0-9a-f]{64}", item["parent_pdf_sha256"])
                ):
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
                type(item["part_number"]) is not int
                or item["part_number"] < 1
                or (not item.get("parent_document_id") and number is None)
            ):
                raise ValueError(f"Invalid section metadata: {name}")
            seen.add(name.casefold())
            row = {field: item.get(field) for field in FIELDS}
            row.update(
                record_id=f"{source}:{item['source_id']}",
                source=source,
                fiscal_year=int(year),
                kind=kind,
                publication_path=name,
                uncaptured_pages=", ".join(map(str, missing)) or None,
            )
            rows.append(row)
    if not rows:
        raise ValueError("No publication files found")
    actual = {
        p.relative_to(root).as_posix().casefold()
        for p in data_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in EXTENSIONS
    }
    if actual - seen or (full and actual != seen):
        raise ValueError(
            f"Asset inventory mismatch: unlisted={sorted(actual - seen)}, missing={sorted(seen - actual)}"
        )
    return sorted(rows, key=lambda row: row["publication_path"])
