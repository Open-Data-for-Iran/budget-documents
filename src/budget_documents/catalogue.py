"""Public operations for a local budget-documents checkout."""

import os
from collections import Counter
from pathlib import Path
from typing import TypedDict, Unpack

import duckdb

from .indexes import write_indexes
from .manifests import collect
from .reports import annotate_issues, annual_coverage
from .schema import FIELDS

type Year = int | tuple[int, int]
type Row = dict[str, str | int | bool | None]


class Filters(TypedDict, total=False):
    """Exact filters except for an inclusive year range and substring query."""

    year: Year
    kind: str
    source: str
    document_type: str
    format: str
    annex_number: int
    record_id: str
    query: str


def select(rows: list[Row], *, year: Year | None = None, query: str | None = None, **fields) -> list[Row]:
    """Apply the same filters to indexed rows and manifest-backed downloads."""
    unknown = fields.keys() - Filters.__annotations__.keys()
    if unknown:
        raise TypeError(f"Unknown filters: {sorted(unknown)}")
    bounds = None
    if year is not None:
        bounds = (year, year) if type(year) is int else year
        if (
            not isinstance(bounds, tuple)
            or len(bounds) != 2
            or not all(type(v) is int for v in bounds)
            or not 0 < bounds[0] <= bounds[1]
        ):
            raise ValueError("Use a positive year or an inclusive (first, last) tuple")
    matches = []
    for row in rows:
        if bounds is not None and not bounds[0] <= row["fiscal_year"] <= bounds[1]:
            continue
        if any(row[key] != value for key, value in fields.items()):
            continue
        if query and not any(
            query.casefold() in row[key].casefold()
            for key in ("title", "record_id", "document_id", "publication_path")
        ):
            continue
        matches.append(row)
    return matches


def _summary(rows):
    years = sorted({r["fiscal_year"] for r in rows})
    return dict(
        assets=len(rows),
        records=len({r["record_id"] for r in rows}),
        documents=len({r["document_id"] for r in rows}),
        unique_files=len({r["sha256"] for r in rows}),
        bytes=sum(r["bytes"] for r in rows),
        years=len(years),
        first_year=min(years, default=None),
        last_year=max(years, default=None),
        pdf_pages=sum(r["pdf_pages"] or 0 for r in rows),
        scan_images=sum(r["bundle_pages"] or 0 for r in rows),
        formats=dict(Counter(r["format"] for r in rows)),
    )


class Catalogue:
    """A local checkout. Queries read its Parquet index without accessing the network."""

    def __init__(self, root: str | Path = "."):
        self.root = Path(root).expanduser().resolve()

    def search(self, **filters: Unpack[Filters]) -> list[Row]:
        """Return independent index dictionaries ordered by publication path."""
        index = self.root / "index.parquet"
        if not index.is_file():
            raise FileNotFoundError(f"Missing {index}. Check the root or run budget-documents build.")
        with duckdb.connect() as db:
            result = db.execute("SELECT * FROM read_parquet(?) ORDER BY publication_path", [str(index)])
            if tuple(c[0] for c in result.description) != FIELDS:
                raise ValueError("Unexpected index schema. Rebuild the catalogue.")
            rows = [dict(zip(FIELDS, row, strict=True)) for row in result.fetchall()]
        return select(rows, **filters)

    def summary(self, **filters: Unpack[Filters]) -> dict:
        """Count files, records, document groups, pages and bytes for a selection."""
        return _summary(self.search(**filters))

    def coverage(self, year: Year | None = None) -> list[dict]:
        """Return annual coverage for all years or an inclusive selection."""
        return list(annual_coverage(self.search(year=year)))

    def issues(self, **filters: Unpack[Filters]) -> list[dict]:
        """Return observations, preserving comparisons with files outside the selection."""
        rows = self.search()
        paths = {x["publication_path"] for x in select(rows, **filters)}
        return [issue for issue in annotate_issues(rows) if issue["publication_path"] in paths]

    def _process(self, *, full, check):
        rows = collect(self.root, full=full)
        write_indexes(self.root, rows, check=check)
        return dict(action="check" if check else "build", full=full, **_summary(rows))

    def build(self, *, full: bool = False) -> dict:
        """Regenerate both indexes and the coverage and issue reports from manifests."""
        return self._process(full=full, check=False)

    def validate(self, *, full: bool = False) -> dict:
        """Check metadata and generated outputs. Full mode also requires every asset."""
        return self._process(full=full, check=True)

    def download(
        self,
        *,
        repo: str | None = None,
        revision: str = "main",
        dry_run: bool = False,
        **filters: Unpack[Filters],
    ) -> dict:
        """Verify selected files and fetch missing ones unless dry_run is set."""
        from .hub import restore

        all_rows = collect(self.root)
        rows = select(all_rows, **filters)
        if not rows:
            raise ValueError("No matching records")
        repo = repo or os.getenv("HF_DATASET_ID", "OD4IR/budget-documents")
        unavailable = 0
        if (self.root / "metadata/rights.csv").exists() or not dry_run:
            from .indexes import publication_decisions

            decisions = publication_decisions(self.root, all_rows)
            available = [
                row
                for row in rows
                if decisions[row["publication_path"]] == "approved"
                or (self.root / row["publication_path"]).exists()
            ]
            unavailable = len(rows) - len(available)
            if not dry_run:
                if not available:
                    raise ValueError("No approved files available for download. See metadata/rights.csv.")
                rows = available
        report = restore(rows, repo, revision, root=self.root, dry_run=dry_run)
        return dict(report, unavailable=unavailable)

    def publish(self, *, upload: str | None = None, progress=None) -> dict:
        """Preview locally. Only an explicit private dataset ID enables an upload."""
        from .hub import release_files
        from .publication import upload as send

        rows = collect(self.root, full=True)
        write_indexes(self.root, rows, check=True)
        paths, decisions = release_files(rows, self.root)
        report = dict(
            files=len(paths),
            bytes=sum((self.root / name).stat().st_size for name in paths),
            preview=not upload,
            assets=dict(Counter(decisions.values())),
        )
        if upload:
            report.update(send(upload, paths, self.root, progress=progress))
        return report
