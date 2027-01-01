"""Plan a release locally or explicitly update an existing private Hub dataset."""
import argparse
from huggingface_hub import CommitOperationAdd, HfApi

from build_index import ROOT, collect, write_indexes


def release_files(rows, root=ROOT):
    paths = {"README.md", "CONTRIBUTING.md", "CHANGELOG.md", "LICENSE", "CITATION.cff",
             "pyproject.toml", "uv.lock", "index.csv", "index.parquet",
             "metadata/coverage.csv", "metadata/issues.csv", "metadata/rights.csv",
             "metadata/interim-month-coverage.csv", "docs/SCHEMA.md", "docs/RIGHTS.md",
             "docs/KNOWN_ISSUES.md", "docs/SOURCES.md",
             "src/build_index.py", "src/download.py", "src/publish.py"}
    paths.update(row["publication_path"] for row in rows)
    paths.update(p.relative_to(root).as_posix() for p in root.glob("data/*/*/*/manifest.yaml"))
    for name in paths:
        path = root / name
        if not path.is_file() or path.resolve() != path.absolute():
            raise ValueError(f"Missing or linked release file: {name}")
    return sorted(paths)


def upload(repo, paths):
    api = HfApi()
    info = api.dataset_info(repo)
    if not info.private or not info.sha:
        raise ValueError("Expected an existing private dataset with an initial commit")
    existing = api.list_repo_files(repo, repo_type="dataset", revision=info.sha)
    stale = set(existing) - set(paths) - {".gitattributes", ".gitignore"}
    if stale:
        raise ValueError(f"Review remote-only files before publishing: {sorted(stale)}")
    operations = [CommitOperationAdd(path_in_repo=name, path_or_fileobj=str(ROOT / name))
                  for name in paths]
    return api.create_commit(repo_id=repo, repo_type="dataset", operations=operations,
                             parent_commit=info.sha, commit_message="Update validated budget document snapshot")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upload", metavar="OWNER/DATASET", help="Send files to this existing private dataset.")
    args = parser.parse_args()
    rows = collect(full=True)
    write_indexes(ROOT, rows, check=True)
    paths = release_files(rows)
    print(f"{len(paths)} files, {sum((ROOT / name).stat().st_size for name in paths):,} bytes")
    if args.upload:
        print(upload(args.upload, paths))
    else:
        print("Local preview only. No Hub requests made.")


if __name__ == "__main__":
    main()
