"""Offline publication tests. No remote requests."""

import hashlib
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from huggingface_hub.errors import HfHubHTTPError

from budget_documents.hub import release_files
from budget_documents.indexes import publication_decisions
from budget_documents.publication import upload


class FakeHub:
    def __init__(self):
        self.files = {}
        self.private = True
        self.commits = []
        self.failures = []

    def dataset_info(self, repo):
        return SimpleNamespace(private=self.private, sha=str(len(self.commits)))

    def list_repo_tree(self, repo, *, repo_type, recursive, revision):
        assert repo_type == "dataset" and recursive and revision == str(len(self.commits))
        for path, data in self.files.items():
            sha = hashlib.sha256(data).hexdigest()
            oid = hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()
            yield SimpleNamespace(
                path=path,
                size=len(data),
                blob_id=oid,
                lfs=SimpleNamespace(sha256=sha) if path.endswith(".pdf") else None,
            )

    def create_commit(self, *, repo_id, repo_type, operations, parent_commit, commit_message):
        assert parent_commit == str(len(self.commits))
        failure = self.failures.pop(0) if self.failures else None
        if isinstance(failure, Exception):
            raise failure
        self.commits.append([op.path_in_repo for op in operations])
        for op in operations:
            self.files[op.path_in_repo] = Path(op.path_or_fileobj).read_bytes()
        if failure == "accepted":
            raise httpx.ReadTimeout("response lost")
        if failure == "corrupt":
            self.files[operations[0].path_in_repo] = b"wrong"
        return SimpleNamespace(oid=str(len(self.commits)))


class PublicationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.paths = ["README.md", "index.csv", "index.parquet", "a.pdf", "b.pdf", "c.py"]
        for name in self.paths:
            (self.root / name).write_bytes(name.encode())
        self.api = FakeHub()
        self.enterContext(patch("budget_documents.publication.HfApi", return_value=self.api))
        self.enterContext(patch("budget_documents.publication.BATCH_SIZE", 2))
        self.enterContext(patch("budget_documents.publication.time.sleep"))

    def send(self):
        return upload("owner/demo", self.paths, self.root)

    def test_private_and_remote_only_guards(self):
        self.api.private = False
        with self.assertRaisesRegex(ValueError, "private"):
            self.send()
        self.api.private = True
        self.api.files["old.pdf"] = b"old"
        with self.assertRaisesRegex(ValueError, "remote-only"):
            self.send()
        self.assertFalse(self.api.commits)

    def test_batch_order_and_idempotence(self):
        report = self.send()
        self.assertEqual(report["verified"], len(self.paths))
        self.assertEqual(
            self.api.commits, [["a.pdf", "b.pdf"], ["c.py"], ["index.csv", "index.parquet", "README.md"]]
        )
        self.assertEqual(self.send()["uploaded"], 0)
        self.api.files["b.pdf"] = b"x.pdf"
        self.api.files["c.py"] = b"x.py"
        self.assertEqual(self.send()["uploaded"], 2)

    def test_retry_and_lost_response(self):
        self.api.failures = [
            HfHubHTTPError(
                "busy", response=httpx.Response(503, request=httpx.Request("POST", "https://example.org"))
            ),
            "accepted",
        ]
        self.assertEqual(self.send()["verified"], len(self.paths))
        self.assertEqual(len(self.api.commits), 3)

    def test_resume_and_final_verification(self):
        self.api.failures = [None] + [httpx.ReadTimeout("offline")] * 3
        with self.assertRaises(httpx.ReadTimeout):
            self.send()
        self.assertEqual(self.send()["skipped"], 2)
        self.api.files.pop("a.pdf")
        self.api.failures = ["corrupt"]
        with self.assertRaisesRegex(ValueError, "verification failed"):
            self.send()

    def test_eligibility(self):
        folder = self.root / "metadata"
        folder.mkdir()
        register = folder / "rights.csv"
        rows = [dict(publication_path="a.pdf", sha256="abc")]
        for status in ("", "unknown", "approved"):
            register.write_text(
                "publication_path,sha256,publication_status\na.pdf,abc," + status + "\n", encoding="utf8"
            )
            with self.assertRaises(ValueError):
                publication_decisions(self.root, rows)
        for status in ("approved", "pending", "withheld"):
            register.write_text(
                "publication_path,sha256,publication_status,decision_basis\na.pdf,abc,"
                + status
                + ",review\n",
                encoding="utf8",
            )
            with patch.object(Path, "is_file", return_value=True):
                paths, _ = release_files(rows, self.root.resolve())
            self.assertEqual("a.pdf" in paths, status == "approved")
            self.assertIn("index.parquet", paths)
            self.assertIn("LICENSES/CC-BY-4.0.txt", paths)


if __name__ == "__main__":
    unittest.main()
