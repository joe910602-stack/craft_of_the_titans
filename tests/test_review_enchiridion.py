from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from localization_review.enchiridion import collect_enchiridion


def write_pairs(root: Path, mismatch: bool = False) -> None:
    source = {
        "displayName": "Guide",
        "book": [{
            "pageNumber": 4,
            "features": [{"feature": {"properties": {"text": "Body"}}}],
        }],
    }
    target = {
        "displayName": "??",
        "book": [{
            "pageNumber": 4,
            "features": [{"feature": {"properties": {"text": "?批捆"}}}],
        }],
    }
    relatives = (
        Path("enchiridion/books/Guide.json"),
        Path("BloodMagic/enchiridion/books/Guide.json"),
    )
    for index, relative in enumerate(relatives):
        source_path = root / "original" / relative
        target_path = root / "translation" / "config" / relative
        source_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_text(json.dumps(source), encoding="utf-8")
        copy = json.loads(json.dumps(target))
        if mismatch and index == 1:
            copy["book"][0]["features"][0]["feature"]["properties"]["text"] = "銝??批捆"
        target_path.write_text(json.dumps(copy, ensure_ascii=True), encoding="ascii")


class EnchiridionTests(unittest.TestCase):
    def test_groups_duplicate_installation_copies(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_pairs(root)
            entries = collect_enchiridion(root)
        by_source = {entry["source"]: entry for entry in entries}
        self.assertEqual(set(by_source), {"Guide", "Body"})
        self.assertEqual(len(by_source["Guide"]["contexts"]), 2)
        self.assertEqual(len(by_source["Body"]["contexts"]), 2)
        self.assertEqual(by_source["Body"]["contexts"][0]["page_number"], 4)
        self.assertEqual(by_source["Body"]["contexts"][0]["canonical_file"], "books/Guide.json")

    def test_preserves_different_observed_duplicate_translations_for_manifest_merge(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_pairs(root, mismatch=True)
            entries = collect_enchiridion(root)

        body = next(entry for entry in entries if entry["source"] == "Body")
        self.assertEqual(
            {context["observed_translation"] for context in body["contexts"]},
            {"?批捆", "銝??批捆"},
        )


if __name__ == "__main__":
    unittest.main()
