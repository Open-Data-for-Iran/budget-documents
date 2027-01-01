import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import build_index as catalogue
import download
import publish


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
        rows = catalogue.collect(self.root)
        self.assertEqual(rows[0]["publication_path"], "data/1402/law/mporg/id/original.pdf")
        with self.assertRaisesRegex(ValueError, "Missing"):
            catalogue.collect(self.root, full=True)
        self.asset.parent.mkdir()
        self.asset.write_bytes(self.content)
        self.assertEqual(rows, catalogue.collect(self.root, full=True))
        self.asset.write_bytes(b"x" * len(self.content))
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            catalogue.collect(self.root, full=True)

    def test_manifest_path_and_annex(self):
        for field, value in (("path", "../outside.pdf"), ("annex_number", 2)):
            with self.subTest(field=field), patch.dict(self.item, {field: value}):
                self.save()
                with self.assertRaises(ValueError):
                    catalogue.collect(self.root)

    def test_metadata_scan_gap(self):
        self.item.pop("pdf_pages")
        self.item.update(format="zip", path="id/letter-scans.zip", role="letter_scan_bundle",
                         bundle_pages=2, bundle_manifest="manifest.yaml", uncaptured_page_numbers=[2, 3])
        self.save()
        rows = catalogue.collect(self.root)
        self.assertEqual(rows[0]["uncaptured_pages"], "2, 3")
        self.assertEqual(catalogue.annotate_issues(rows)[0]["issue"], "scan_gap")

    def test_output_checks(self):
        rows = catalogue.collect(self.root)
        catalogue.write_indexes(self.root, rows)
        rights = self.root / "metadata/rights.csv"
        rights.write_text("publication_path,sha256\n" + rows[0]["publication_path"] + "," +
                          rows[0]["sha256"] + "\n", encoding="utf8")
        catalogue.write_indexes(self.root, rows, check=True)
        (self.root / "metadata/coverage.csv").write_text("stale", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "coverage.csv"):
            catalogue.write_indexes(self.root, rows, check=True)
        rights.write_text("publication_path,sha256\n", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "rights.csv"):
            catalogue.write_indexes(self.root, rows, check=True)

    @patch("download.HfApi")
    @patch("download.hf_hub_download")
    def test_restore(self, fetch, api):
        rows = catalogue.collect(self.root)
        self.assertEqual(download.select(rows, years=download.year_range("1390-1402"),
                                         source="mporg", kind="law", document_type="annex"), rows)
        self.assertEqual(download.select(rows, source="qavanin"), [])
        download.restore(rows, "demo/test", "v1", root=self.root, dry_run=True)
        api.assert_not_called()
        api.return_value.dataset_info.return_value.sha = "revision"
        cache = self.root / "cache"
        fetch.return_value = cache
        cache.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            download.restore(rows, "demo/test", "v1", root=self.root)
        self.assertFalse(self.asset.exists())
        cache.write_bytes(self.content)
        download.restore(rows, "demo/test", "v1", root=self.root)
        self.assertEqual(fetch.call_args.kwargs["revision"], "revision")
        self.assertEqual(self.asset.read_bytes(), self.content)
        fetch.reset_mock()
        download.restore(rows, "demo/test", "v1", root=self.root)
        self.asset.write_bytes(b"preserve")
        with self.assertRaises(ValueError):
            download.restore(rows, "demo/test", "v1", root=self.root)
        self.assertEqual(self.asset.read_bytes(), b"preserve")
        fetch.assert_not_called()

    @patch("publish.HfApi")
    def test_private_publication(self, factory):
        api = factory.return_value
        info = api.dataset_info.return_value
        info.private = False
        with self.assertRaises(ValueError):
            publish.upload("demo/test", ["README.md"])
        info.private, info.sha = True, "base"
        api.list_repo_files.return_value = ["old.pdf"]
        with self.assertRaises(ValueError):
            publish.upload("demo/test", ["README.md"])
        api.create_commit.assert_not_called()
        api.list_repo_files.return_value = [".gitattributes"]
        publish.upload("demo/test", ["README.md"])
        self.assertEqual(api.create_commit.call_args.kwargs["parent_commit"], "base")
        api.create_repo.assert_not_called()


if __name__ == "__main__":
    unittest.main()
