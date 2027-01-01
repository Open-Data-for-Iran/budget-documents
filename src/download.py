"""Restore selected assets from an existing Hugging Face dataset."""
import argparse
import os
from pathlib import Path
import shutil
import tempfile

from huggingface_hub import HfApi, hf_hub_download

from build_index import ROOT, collect, digest


def year_range(value):
    try:
        first, last = map(int, value.split("-"))
        if 0 < first <= last:
            return first, last
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Expected a range such as 1390-1404")


def select(rows, *, years=None, kind=None, source=None, document_type=None):
    return [row for row in rows
            if (years is None or years[0] <= row["fiscal_year"] <= years[1])
            and (kind is None or row["kind"] == kind)
            and (source is None or row["source"] == source)
            and (document_type is None or row["document_type"] == document_type)]


def verify(path, row):
    if path.stat().st_size != row["bytes"] or digest(path) != row["sha256"]:
        raise ValueError(f"Checksum or size mismatch for {row['publication_path']}. Existing files are preserved.")


def restore(rows, repo, revision, *, root=ROOT, dry_run=False):
    pending = []
    for row in rows:
        path = root / row["publication_path"]
        if path.exists():
            verify(path, row)
        else:
            pending.append((row, path))
    print(f"{len(rows)} selected, {len(rows)-len(pending)} verified locally, "
          f"{len(pending)} missing ({sum(row['bytes'] for row, _ in pending):,} bytes).")
    if dry_run or not pending:
        return
    sha = HfApi().dataset_info(repo, revision=revision).sha
    if not sha:
        raise ValueError("Cannot resolve dataset revision")
    print(f"Using {repo} at {sha}")
    for row, path in pending:
        cached = hf_hub_download(repo, row["publication_path"], repo_type="dataset", revision=sha)
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as folder:
            staged = Path(folder) / "download"
            shutil.copyfile(cached, staged)
            verify(staged, row)
            # Install atomically without overwriting an existing file.
            if os.name == "nt":
                os.rename(staged, path)
            else:
                os.link(staged, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=os.getenv("HF_DATASET_ID", "OD4IR/budget-documents"))
    parser.add_argument("--revision", default="main")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--year", type=int)
    group.add_argument("--years", type=year_range)
    parser.add_argument("--kind")
    parser.add_argument("--source")
    parser.add_argument("--document-type")
    parser.add_argument("--dry-run", action="store_true", help="Check local files without contacting the Hub.")
    args = parser.parse_args()
    years = (args.year, args.year) if args.year is not None else args.years
    rows = select(collect(), years=years, kind=args.kind, source=args.source, document_type=args.document_type)
    if not rows:
        parser.error("No matching records")
    restore(rows, args.repo, args.revision, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
