"""Cross-check the source checkout, including CI clones with no asset files."""

import re
import tomllib
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


class ReleaseTests(unittest.TestCase):
    def test_release_identity(self):
        version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))["project"]["version"]
        self.assertEqual(
            yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf8"))["version"], version
        )
        card = (ROOT / "README.md").read_text(encoding="utf8")
        self.assertIn("v" + version, card)
        self.assertIn("## " + version, (ROOT / "CHANGELOG.md").read_text(encoding="utf8"))
        self.assertEqual(
            yaml.safe_load(card.split("---", 2)[1])["configs"][0]["data_files"][0]["path"], "index.parquet"
        )

    def test_documentation_links(self):
        for doc in [*ROOT.glob("*.md"), *ROOT.glob("docs/*.md")]:
            for target in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf8")):
                if target.startswith(("https://", "http://", "#")):
                    continue
                path = (doc.parent / target.split("#")[0]).resolve()
                self.assertTrue(path.is_file(), f"{doc.name}: {target}")
                if path.is_relative_to(ROOT / "data"):
                    self.assertEqual(path.name, "manifest.yaml")
