from __future__ import annotations

import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import review_localization
from build_release import package_files
from localization_review.manifest import build_manifest


class ReviewIntegrationTests(unittest.TestCase):
    def test_installation_directory_matches_release_paths(self) -> None:
        translation_root = ROOT / "translation"
        files = package_files()
        self.assertEqual(len(files), 9)
        self.assertEqual({p.name for p in translation_root.iterdir()}, {"config"})
        for source, destination in files:
            self.assertEqual(source.relative_to(translation_root), destination)
            self.assertEqual(destination.parts[0], "config")

    def test_manifest_covers_every_real_visible_field(self) -> None:
        manifest = build_manifest(ROOT)
        entries = manifest["entries"]
        units = Counter(entry["system"] for entry in entries)
        contexts = Counter(entry["system"] for entry in entries for _ in entry["contexts"])
        statuses = Counter(entry["review"]["status"] for entry in entries)
        self.assertEqual(units, {"betterquesting": 938, "enchiridion": 77})
        self.assertEqual(contexts, {"betterquesting": 2844, "enchiridion": 144})
        self.assertEqual(statuses, {"pending": 1015})
        self.assertEqual(len({entry["id"] for entry in entries}), 1015)
        for entry in entries:
            for context in entry["contexts"]:
                self.assertTrue(context["translation_file"].startswith("translation/config/"))
                self.assertTrue((ROOT / context["translation_file"]).is_file())
        self.assertEqual(
            manifest["betterquesting_cache_only_sources"],
            [
                "Bauble Breaker",
                "Extreme Crafting",
                "Laser Drill Precharger",
                "Spectral Dragon",
            ],
        )

    def test_check_mode_is_read_only_and_succeeds(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "review"
            with patch.object(review_localization, "REVIEW_ROOT", root), patch.object(
                review_localization, "MANIFEST_PATH", root / "review-manifest.json"
            ):
                review_localization.generate()
                before = {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}
                self.assertEqual(len(before), 26)
                review_localization.check()
                after = {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}
                self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
