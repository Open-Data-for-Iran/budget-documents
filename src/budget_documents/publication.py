"""Incremental publication of a reviewed snapshot to an existing private dataset."""

import hashlib
import time
from itertools import batched

import httpx
from huggingface_hub import CommitOperationAdd, HfApi

from .manifests import digest

FINAL = ("index.csv", "index.parquet", "README.md")
BATCH_SIZE = 75
MAX_ATTEMPTS = 3


def _fingerprint(path, lfs):
    if lfs:
        return digest(path)
    # The Hub reports a Git blob ID for ordinary files, including the object header.
    blob = hashlib.sha1(f"blob {path.stat().st_size}\0".encode(), usedforsecurity=False)
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            blob.update(block)
    return blob.hexdigest()


def _retryable(exc):
    return isinstance(exc, httpx.TransportError) or getattr(
        getattr(exc, "response", None), "status_code", None
    ) in {408, 429, 500, 502, 503, 504}


def _read(operation):
    for attempt in range(MAX_ATTEMPTS):
        try:
            return operation()
        except httpx.HTTPError as exc:
            if attempt + 1 == MAX_ATTEMPTS or not _retryable(exc):
                raise
            time.sleep(2**attempt)


def _head(api, repo):
    info = _read(lambda: api.dataset_info(repo))
    if not info.private or not info.sha:
        raise ValueError("Expected an existing private dataset with an initial commit")
    return info.sha


def _inventory(api, repo, revision):
    def read_tree():
        files = {}
        for entry in api.list_repo_tree(repo, repo_type="dataset", recursive=True, revision=revision):
            if hasattr(entry, "blob_id"):
                files[entry.path] = entry
        return files

    return _read(read_tree)


def _matches(entry, path):
    if entry is None or entry.size != path.stat().st_size:
        return False
    expected = entry.lfs.sha256 if entry.lfs else entry.blob_id
    return expected == _fingerprint(path, bool(entry.lfs))


def _differences(paths, root, tree):
    stale = set(tree) - set(paths) - {".gitattributes", ".gitignore"}
    if stale:
        raise ValueError(f"Review remote-only files before publishing: {sorted(stale)}")
    return [name for name in paths if not _matches(tree.get(name), root / name)]


def _commit(api, repo, parent, names, root, message):
    for attempt in range(MAX_ATTEMPTS):
        if _head(api, repo) != parent:
            raise ValueError("Remote revision changed. Review it before resuming.")
        operations = [
            CommitOperationAdd(path_in_repo=name, path_or_fileobj=str(root / name)) for name in names
        ]
        try:
            result = api.create_commit(
                repo_id=repo,
                repo_type="dataset",
                operations=operations,
                parent_commit=parent,
                commit_message=message,
            )
            return result.oid
        except httpx.HTTPError as exc:
            if not _retryable(exc):
                raise
            # A timeout can occur after the server accepted the entire commit.
            current = _head(api, repo)
            if current != parent:
                tree = _inventory(api, repo, current)
                if all(_matches(tree.get(name), root / name) for name in names):
                    return current
                raise ValueError("Remote revision changed during upload. Review before resuming.") from exc
            if attempt + 1 == MAX_ATTEMPTS:
                raise
            time.sleep(2**attempt)


def upload(repo, paths, root, *, progress=None):
    """Resume using remote checksums and verify all files at the final revision."""
    api = HfApi()
    revision = _head(api, repo)
    pending = _differences(paths, root, _inventory(api, repo, revision))
    batches = list(batched((name for name in pending if name not in FINAL), BATCH_SIZE))
    last = tuple(name for name in FINAL if name in pending)
    if last:
        batches.append(last)
    for i, names in enumerate(batches, 1):
        message = f"Budget documents batch {i}/{len(batches)} ({len(names)} files)"
        if progress:
            progress(message)
        revision = _commit(api, repo, revision, names, root, message)
    if progress:
        progress(f"Verifying {len(paths)} files at {revision}")
    mismatches = _differences(paths, root, _inventory(api, repo, revision))
    if mismatches or _head(api, repo) != revision:
        raise ValueError(f"Remote verification failed or revision changed. Mismatches: {mismatches[:5]}")
    return dict(
        commit=revision,
        uploaded=len(pending),
        skipped=len(paths) - len(pending),
        batches=len(batches),
        verified=len(paths),
    )
