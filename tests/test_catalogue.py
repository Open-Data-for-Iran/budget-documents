import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

from budget_documents import Catalogue
from budget_documents import hub
from budget_documents.indexes import write_indexes
from budget_documents.manifests import collect
from budget_documents.reports import annotate_issues


class CatalogueTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "data/1402/law/mporg"
        self.folder.mkdir(parents=True)
        self.manifest = self.folder / "manifest.yaml"
        self.content = b"test asset"
        self.item = dict(path="id/original.pdf", source_id="id", document_id="law-annex-1",
                         document_type="annex", title="Sample", source_url="https://example.org/test",
                         format="pdf", role="publication", pdf_pages=1, bytes=len(self.content),
                         sha256=hashlib.sha256(self.content).hexdigest(),
                         annex_number=1, annex_number_source="publication_id")
        self.asset = self.folder / self.item["path"]
        self.save()

    def save(self):
        data = dict(schema_version=1, fiscal_year=1402, kind="law", source="mporg", files=[self.item])
        self.manifest.write_text(yaml.safe_dump(data), encoding="utf8")

    def test_metadata_only_and_full(self):
        rows = collect(self.root)
        self.assertEqual(rows[0]["publication_path"], "data/1402/law/mporg/id/original.pdf")
        with self.assertRaisesRegex(ValueError, "Missing"):
            collect(self.root, full=True)
        self.asset.parent.mkdir()
        self.asset.write_bytes(self.content)
        self.assertEqual(rows, collect(self.root, full=True))
        self.asset.write_bytes(b"x" * len(self.content))
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            collect(self.root, full=True)

    def test_manifest_path_and_annex(self):
        for field, value in (("path", "../outside.pdf"), ("annex_number", 2)):
            with self.subTest(field=field), patch.dict(self.item, {field: value}):
                self.save()
                with self.assertRaises(ValueError):
                    collect(self.root)

    def test_metadata_scan_gap(self):
        self.item.pop("pdf_pages")
        self.item.update(format="zip", path="id/letter-scans.zip", role="letter_scan_bundle",
                         bundle_pages=2, bundle_manifest="manifest.yaml", uncaptured_page_numbers=[2, 3])
        self.save()
        rows = collect(self.root)
        self.assertEqual(rows[0]["uncaptured_pages"], "2, 3")
        self.assertEqual(annotate_issues(rows)[0]["issue"], "scan_gap")

    def test_output_checks(self):
        rows = collect(self.root)
        write_indexes(self.root, rows)
        rights = self.root / "metadata/rights.csv"
        rights.write_text("publication_path,sha256\n" + rows[0]["publication_path"] + "," +
                          rows[0]["sha256"] + "\n", encoding="utf8")
        write_indexes(self.root, rows, check=True)
        (self.root / "metadata/coverage.csv").write_text("stale", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "coverage.csv"):
            write_indexes(self.root, rows, check=True)
        rights.write_text("publication_path,sha256\n", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "rights.csv"):
            write_indexes(self.root, rows, check=True)

    @patch("budget_documents.hub.HfApi")
    @patch("budget_documents.hub.hf_hub_download")
    def test_restore(self, fetch, api):
        rows = collect(self.root)
        cat = Catalogue(self.root)
        cat.build()
        self.assertEqual(cat.search(year=(1390, 1402), source="mporg", kind="law", document_type="annex"), rows)
        self.assertEqual(cat.search(source="qavanin"), [])
        plan = cat.download(year=1402, dry_run=True)
        self.assertEqual(plan["missing"], 1)
        api.assert_not_called()
        api.return_value.dataset_info.return_value.sha = "revision"
        cache = self.root / "cache"
        fetch.return_value = cache
        cache.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            hub.restore(rows, "demo/test", "v1", root=self.root)
        self.assertFalse(self.asset.exists())
        cache.write_bytes(self.content)
        hub.restore(rows, "demo/test", "v1", root=self.root)
        self.assertEqual(fetch.call_args.kwargs["revision"], "revision")
        self.assertEqual(self.asset.read_bytes(), self.content)
        fetch.reset_mock()
        hub.restore(rows, "demo/test", "v1", root=self.root)
        self.asset.write_bytes(b"preserve")
        with self.assertRaises(ValueError):
            hub.restore(rows, "demo/test", "v1", root=self.root)
        self.assertEqual(self.asset.read_bytes(), b"preserve")
        fetch.assert_not_called()

    @patch("budget_documents.hub.HfApi")
    def test_private_publication(self, factory):
        (self.root / "README.md").write_text("test", encoding="utf8")
        api = factory.return_value
        info = api.dataset_info.return_value
        info.private = False
        with self.assertRaises(ValueError):
            hub.upload("demo/test", ["README.md"], self.root)
        info.private, info.sha = True, "base"
        api.list_repo_files.return_value = ["old.pdf"]
        with self.assertRaises(ValueError):
            hub.upload("demo/test", ["README.md"], self.root)
        api.create_commit.assert_not_called()
        api.list_repo_files.return_value = [".gitattributes"]
        hub.upload("demo/test", ["README.md"], self.root)
        self.assertEqual(api.create_commit.call_args.kwargs["parent_commit"], "base")
        api.create_repo.assert_not_called()


if __name__ == "__main__":
    unittest.main()
