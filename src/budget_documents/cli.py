"""Command-line interface for budget_documents."""

import argparse
import json
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from zipfile import BadZipFile

import duckdb
import httpx
import yaml
from huggingface_hub.errors import HFValidationError

from .catalogue import Catalogue, Filters
from .schema import FORMATS, KINDS


def year_range(value):
    try:
        first, last = map(int, value.split("-"))
        if 0 < first <= last:
            return first, last
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Expected an inclusive range such as 1390-1404")


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("Expected a positive integer")
    return number


def parser():
    try:
        release = version("budget-documents")
    except PackageNotFoundError:
        release = "source checkout"
    common = argparse.ArgumentParser(add_help=False, argument_default=argparse.SUPPRESS)
    common.add_argument("--root", type=Path, help="catalogue directory (default: current directory)")
    common.add_argument("--json", action="store_true", help="write machine-readable JSON")
    app = argparse.ArgumentParser(
        prog="budget-documents",
        parents=[common],
        description="Explore, validate and distribute Iranian budget documents.",
        epilog="Examples:\n  budget-documents search --year 1403 --kind law\n"
        "  budget-documents coverage --years 1390-1404 --json\n"
        "  budget-documents download --source mporg --dry-run",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    app.add_argument("--version", action="version", version=f"%(prog)s {release}")
    commands = app.add_subparsers(dest="command", required=True)
    for name, description in [
        ("summary", "Count files, pages, bytes and document groups."),
        ("search", "Find files by year, type, title or identifier."),
        ("coverage", "Show annual coverage and annex numbers."),
        ("issues", "List known file issues and scan gaps."),
        ("build", "Regenerate the catalogue and reports from manifests."),
        ("check", "Verify metadata and generated outputs without rewriting them."),
        ("download", "Restore verified assets from a Hub revision."),
        ("publish", "Preview a release locally or update an existing private dataset."),
    ]:
        cmd = commands.add_parser(
            name, allow_abbrev=False, parents=[common], help=description, description=description
        )
        if name in {"build", "check"}:
            cmd.add_argument("--full", action="store_true", help="also verify original files and ZIP pages")
            if name == "build":
                cmd.add_argument("--check", action="store_true", help=argparse.SUPPRESS)
            continue
        if name == "publish":
            cmd.add_argument(
                "--upload", metavar="OWNER/DATASET", help="explicitly upload to this private dataset"
            )
            continue
        years = cmd.add_mutually_exclusive_group()
        years.add_argument("--year", type=positive, help="Solar Hijri fiscal year")
        years.add_argument(
            "--years", type=year_range, metavar="FIRST-LAST", help="inclusive fiscal year range"
        )
        if name == "coverage":
            continue
        cmd.add_argument("--kind", choices=sorted(set(KINDS.values())))
        cmd.add_argument("--source", help="source key, e.g. qavanin or mporg")
        cmd.add_argument(
            "--document-type", choices=sorted(KINDS), metavar="TYPE", help="e.g. budget_law or bill_annex"
        )
        cmd.add_argument("--format", choices=sorted(FORMATS))
        cmd.add_argument("--annex", dest="annex_number", type=positive, help="annex number")
        cmd.add_argument("--record-id", help="exact source:identifier")
        cmd.add_argument("--query", "-q", help="substring in title, IDs or publication path")
        if name in {"search", "issues"}:
            cmd.add_argument("--limit", type=positive, help="maximum rows (default: all)")
        if name == "download":
            cmd.add_argument("--repo", help="dataset ID (default: HF_DATASET_ID or OD4IR/budget-documents)")
            cmd.add_argument("--revision", default="main", help="branch, tag or commit")
            cmd.add_argument(
                "--dry-run", action="store_true", help="inspect local files, never contact the Hub"
            )
    return app


def run(args):
    cat = Catalogue(getattr(args, "root", "."))
    command = args.command
    if command == "check" or getattr(args, "check", False):
        return cat.validate(full=args.full)
    if command == "build":
        return cat.build(full=args.full)
    if command == "publish":
        if args.upload:
            return cat.publish(upload=args.upload, progress=lambda msg: print(msg, file=sys.stderr))
        return cat.publish(upload=None)
    filters = {k: v for k, v in vars(args).items() if k in Filters.__annotations__ and v is not None}
    if args.years:
        filters["year"] = args.years
    if command == "download":
        return cat.download(repo=args.repo, revision=args.revision, dry_run=args.dry_run, **filters)
    if command == "summary":
        return cat.summary(**filters)
    if command == "coverage":
        return cat.coverage(**filters)
    rows = cat.search(**filters) if command == "search" else cat.issues(**filters)
    return rows[: args.limit]


def display(command, data):
    if isinstance(data, dict):
        if data.get("preview"):
            print("Local preview only. No files uploaded.")
        for key, value in data.items():
            if isinstance(value, dict):
                value = ", ".join(f"{k}={v:,}" for k, v in value.items())
            elif type(value) is int and key not in {"first_year", "last_year"}:
                value = f"{value:,}"
            print(f"{key.replace('_', ' '):<16} {value}")
        return
    if not data:
        print("No matches.")
        return
    if command == "coverage":
        print("YEAR  FILES  PDFS  SCANS  LAW ANNEXES     COVERAGE")
        for r in data:
            annexes = r["enacted_annex_numbers"] or "-"
            print(
                f"{r['fiscal_year']}  {r['assets']:5}  {r['pdfs']:4}  {r['scan_images']:5}  "
                f"{annexes:<14}  {r['coverage_status']}"
            )
    elif command == "issues":
        for r in data:
            print(f"{r['issue']}  {r['publication_path']}\n  {r['detail']}")
    else:
        for r in data:
            print(f"{r['publication_path']}\n  {r['title']}  ({r['bytes']:,} bytes)")


def main(argv=None):
    if sys.platform == "win32":
        # Redirected Windows streams may otherwise use a legacy code page.
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8")
    args = parser().parse_args(argv)
    try:
        result = run(args)
        if getattr(args, "json", False):
            print(json.dumps(result, ensure_ascii=False))
        else:
            display(args.command, result)
    except (
        ValueError,
        OSError,
        BadZipFile,
        yaml.YAMLError,
        duckdb.Error,
        httpx.HTTPError,
        HFValidationError,
    ) as exc:
        print(f"budget-documents: {exc}", file=sys.stderr)
        return 1
    return 0
