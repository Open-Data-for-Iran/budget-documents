"""Verified downloads and private, explicit publication via Hugging Face."""

import os
import shutil
import tempfile
from pathlib import Path

from huggingface_hub import HfApi, hf_hub_download

from .indexes import publication_decisions
from .manifests import digest


def verify(path, row):
    if path.stat().st_size != row["bytes"] or digest(path) != row["sha256"]:
        raise ValueError(
            f"Checksum or size mismatch for {row['publication_path']}. Existing files are preserved."
        )


def restore(rows, repo, revision, *, root, dry_run=False):
    pending = []
    for row in rows:
        path = root / row["publication_path"]
        if path.exists():
            verify(path, row)
        else:
            pending.append((row, path))
    report = dict(
        selected=len(rows),
        verified=len(rows) - len(pending),
        downloaded=0,
        missing=len(pending),
        missing_bytes=sum(row["bytes"] for row, _ in pending),
        dry_run=dry_run,
    )
    if dry_run or not pending:
        return report
    sha = HfApi().dataset_info(repo, revision=revision).sha
    if not sha:
        raise ValueError("Cannot resolve dataset revision")
    report["revision"] = sha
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
        report["downloaded"] += 1
    return report


def release_files(rows, root):
    paths = {
        "README.md",
        "CONTRIBUTING.md",
        "CHANGELOG.md",
        "LICENSE",
        "LICENSES/CC0-1.0.txt",
        "LICENSES/CC-BY-4.0.txt",
        "CITATION.cff",
        "pyproject.toml",
        "uv.lock",
        "index.csv",
        "index.parquet",
        "metadata/coverage.csv",
        "metadata/issues.csv",
        "metadata/rights.csv",
        "metadata/interim-month-coverage.csv",
        "docs/USAGE.md",
        "docs/SCHEMA.md",
        "docs/RIGHTS.md",
        "docs/KNOWN_ISSUES.md",
        "docs/SOURCES.md",
        "src/build_index.py",
        "src/download.py",
        "src/publish.py",
    }
    modules = (
        "__init__",
        "__main__",
        "catalogue",
        "cli",
        "hub",
        "indexes",
        "manifests",
        "reports",
        "schema",
        "publication",
    )
    paths.update(f"src/budget_documents/{module}.py" for module in modules)
    decisions = publication_decisions(root, rows)
    paths.update(name for name, status in decisions.items() if status == "approved")
    paths.update(p.relative_to(root).as_posix() for p in root.glob("data/*/*/*/manifest.yaml"))
    for name in paths:
        path = root / name
        if not path.is_file() or path.resolve() != path.absolute():
            raise ValueError(f"Missing or linked release file: {name}")
    return sorted(paths), decisions
