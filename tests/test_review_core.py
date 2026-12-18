from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from localization_review.core import (
    assert_equal_except_fields,
    atomic_write_text,
    new_entry,
    stable_id,
    walk_visible_fields,
)


class CoreTests(unittest.TestCase):
    def test_walk_visible_fields_keeps_stable_json_paths(self) -> None:
        data = {"book": [{"name": "A", "nested": {"desc": "B"}}]}
        fields = list(walk_visible_fields(data, frozenset({"name", "desc"}), "$"))
        self.assertEqual(
            [(field.path, field.key, field.value) for field in fields],
            [
                ("$.book[0].name", "name", "A"),
                ("$.book[0].nested.desc", "desc", "B"),
            ],
        )

    def test_stable_id_uses_null_separated_sha256(self) -> None:
        self.assertEqual(stable_id("bq", ["Heart Cannister"]), "bq-154760f6d3e2edc1")
        self.assertEqual(
            stable_id("ench", ["books/Guide.json", "$.displayName", "Guide"]),
            "ench-3d8d5e03ff535bda",
        )

    def test_structure_check_allows_visible_text_only(self) -> None:
        source = {"name": "English", "item": {"id": "minecraft:stone", "Count": 1}}
        target = {"name": "銝剜?", "item": {"id": "minecraft:stone", "Count": 1}}
        assert_equal_except_fields(source, target, frozenset({"name"}))
        target["item"]["id"] = "minecraft:dirt"
        with self.assertRaisesRegex(RuntimeError, "non-visible value differs"):
            assert_equal_except_fields(source, target, frozenset({"name"}))

    def test_structure_check_rejects_visible_field_type_change(self) -> None:
        source = {"name": "English"}
        target = {"name": {"id": "changed"}}
        with self.assertRaisesRegex(RuntimeError, "value type differs at \\$.name"):
            assert_equal_except_fields(source, target, frozenset({"name"}))

    def test_new_entry_has_pending_review_shape(self) -> None:
        entry = new_entry("bq-1", "betterquesting", "Source", "霅舀?", [{"json_path": "$.name"}])
        self.assertEqual(entry["baseline_translation"], "霅舀?")
        self.assertEqual(entry["current_translation"], "霅舀?")
        self.assertEqual(
            entry["review"],
            {
                "status": "pending",
                "categories": [],
                "approved_translation": None,
                "reason": "",
                "evidence": [],
                "affected_files": [],
                "affected_rules": [],
                "overrides": [],
            },
        )

    def test_atomic_write_creates_parent_and_writes_utf8_with_lf_newlines(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "output.txt"
            atomic_write_text(path, "繁體\r\nsecond\rthird\n")

            self.assertEqual(path.read_bytes(), "繁體\nsecond\nthird\n".encode("utf-8"))

    def test_atomic_write_replaces_existing_file_without_using_fixed_temp_name(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "output.txt"
            fixed_temporary = root / "output.txt.tmp"
            path.write_text("old", encoding="utf-8")
            fixed_temporary.write_text("unrelated", encoding="utf-8")

            atomic_write_text(path, "new")

            self.assertEqual(path.read_text(encoding="utf-8"), "new")
            self.assertEqual(fixed_temporary.read_text(encoding="utf-8"), "unrelated")
            self.assertEqual(
                sorted(item.name for item in root.iterdir()),
                ["output.txt", "output.txt.tmp"],
            )

    def test_atomic_write_preserves_original_and_cleans_temp_when_replace_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "output.txt"
            path.write_bytes(b"original")

            with patch(
                "localization_review.core.os.replace",
                side_effect=OSError("forced replacement failure"),
            ):
                with self.assertRaisesRegex(OSError, "forced replacement failure"):
                    atomic_write_text(path, "replacement")

            self.assertEqual(path.read_bytes(), b"original")
            self.assertEqual([item.name for item in root.iterdir()], ["output.txt"])


if __name__ == "__main__":
    unittest.main()
