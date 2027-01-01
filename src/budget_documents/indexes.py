"""Generate and check the flat catalogue and its metadata tables."""
from collections import Counter
import csv
from pathlib import Path
import tempfile

import duckdb

from .reports import annotate_issues, annual_coverage
from .schema import FIELDS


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
    with tempfile.TemporaryDirectory(dir=None if check else root) as tmp:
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
                    raise ValueError(f"Stale or missing {report.name}. Rebuild with budget-documents build")
            with duckdb.connect() as db:
                result = db.execute("SELECT * FROM read_parquet(?) ORDER BY publication_path",
                                    [str(root / "index.parquet")])
                if tuple(col[0] for col in result.description) != FIELDS or result.fetchall() != [
                        tuple(row[field] for field in FIELDS) for row in rows]:
                    raise ValueError("Stale index.parquet. Rebuild with budget-documents build")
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
