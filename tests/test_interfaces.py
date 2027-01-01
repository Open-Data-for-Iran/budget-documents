import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from budget_documents import Catalogue
from budget_documents.cli import main

ROOT = Path(__file__).resolve().parents[1]


class InterfaceTests(unittest.TestCase):
    def setUp(self):
        self.catalogue = Catalogue(ROOT)

    def invoke(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = main(["--root", str(ROOT), *args])
        self.assertEqual(status, 0, err.getvalue())
        return out.getvalue()

    def test_index_queries_and_json(self):
        rows = self.catalogue.search(year=1402, query="بودجه", format="pdf", annex_number=2)
        self.assertTrue(rows)
        payload = self.invoke(
            "search",
            "--year",
            "1402",
            "--annex",
            "2",
            "-q",
            "بودجه",
            "--format",
            "pdf",
            "--json",
            "--limit",
            "1",
        )
        self.assertIn("بودجه", payload)
        self.assertEqual(json.loads(payload), rows[:1])
        self.assertEqual(self.catalogue.summary(year=1402)["assets"], len(self.catalogue.search(year=1402)))
        self.assertEqual(json.loads(self.invoke("--json", "summary")), self.catalogue.summary())

    def test_coverage(self):
        years = self.catalogue.coverage((1393, 1395))
        self.assertEqual([r["fiscal_year"] for r in years], [1393, 1394, 1395])
        self.assertEqual(json.loads(self.invoke("coverage", "--years", "1393-1395", "--json")), years)
        self.assertIn("1394", self.invoke("coverage", "--year", "1394"))

    def test_issues_include_counterparts(self):
        rows = self.catalogue.issues(year=1399, format="pdf")
        self.assertTrue(any(r["related_path"].endswith(".zip") for r in rows if r["related_path"]))
        self.assertEqual(
            json.loads(self.invoke("issues", "--year", "1399", "--format", "pdf", "--json")), rows
        )

    def test_invalid_or_empty_filters(self):
        with self.assertRaises(ValueError):
            self.catalogue.search(year=(1401, 1399))
        with self.assertRaises(TypeError):
            self.catalogue.search(typo=1)
        self.assertEqual(self.catalogue.search(year=1), [])
        self.assertEqual(json.loads(self.invoke("search", "--year", "1", "--json")), [])
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            main(["coverage", "--years", "1402-1401"])
        self.assertEqual(error.exception.code, 2)

    def test_wrong_root(self):
        err = io.StringIO()
        with redirect_stderr(err):
            status = main(["search", "--root", str(ROOT / "tests")])
        self.assertEqual(status, 1)
        self.assertIn("Missing", err.getvalue())

    @patch("budget_documents.catalogue.Catalogue.publish")
    def test_publish_default_is_preview(self, publish):
        publish.return_value = {"preview": True, "files": 2}
        self.assertIn("Local preview", self.invoke("publish"))
        publish.assert_called_once_with(upload=None)

    @patch("budget_documents.hub.HfApi")
    def test_download_preview_without_documents(self, api):
        from shutil import copyfile
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as folder:
            source = ROOT / "data/1394/law/qavanin/manifest.yaml"
            target = Path(folder) / source.relative_to(ROOT)
            target.parent.mkdir(parents=True)
            copyfile(source, target)
            with redirect_stdout(io.StringIO()) as out:
                status = main(["download", "--root", folder, "--year", "1394", "--dry-run", "--json"])
            self.assertEqual(status, 0)
            plan = json.loads(out.getvalue())
            self.assertGreater(plan["missing"], 0)
            self.assertEqual(plan["selected"], plan["missing"])
            api.assert_not_called()
