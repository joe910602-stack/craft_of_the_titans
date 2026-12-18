from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from localization_review.betterquesting import collect_betterquesting, find_cache_only_sources
from localization_review.manifest import merge_entries, validate_manifest

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_CACHE_ONLY_SOURCES = [
    "Bauble Breaker",
    "Extreme Crafting",
    "Laser Drill Precharger",
    "Spectral Dragon",
]


def write_fixture(root: Path, bad_target: bool = False) -> dict[str, str]:
    source = {
        "questDatabase": [{
            "properties": {"betterquesting": {
                "name": "Quest Name",
                "desc": "Quest Description",
                "icon": {"id": "minecraft:stone", "Count": 1, "Damage": 0},
            }},
            "tasks": [{"taskID": "bq_standard:retrieval", "requiredItems": [
                {"id": "minecraft:log", "Count": 16, "Damage": 0, "OreDict": "logWood"}
            ]}],
            "rewards": [{"rewardID": "bq_standard:item", "rewards": [
                {"id": "minecraft:diamond", "Count": 2, "Damage": 0, "tag": {"ench": 1}}
            ]}],
            "questID": 7,
        }],
        "questLines": [{
            "properties": {"betterquesting": {
                "name": "Line Name", "desc": "Quest Description"
            }},
            "quests": [{"id": 7, "x": 0, "y": 0, "size": 24}],
            "lineID": 3,
            "order": 0,
        }],
    }
    target = json.loads(json.dumps(source))
    replacements = {
        "Quest Name": "隞餃??迂",
        "Quest Description": "隞餃?隤芣?",
        "Line Name": "???迂",
    }

    def translate(value: object) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if key in {"name", "desc"} and isinstance(child, str):
                    value[key] = replacements[child]
                else:
                    translate(child)
        elif isinstance(value, list):
            for child in value:
                translate(child)

    translate(target)
    if bad_target:
        target["questDatabase"][0]["properties"]["betterquesting"]["name"] = "?航炊霅舀?"
    relatives = (
        Path("betterquesting/DefaultQuests.json"),
        Path("betterquesting/resources/craftofthetitans/DefaultQuests.json"),
    )
    for relative in relatives:
        source_path = root / "original" / relative
        target_path = root / "translation" / "config" / relative
        source_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_text(json.dumps(source), encoding="utf-8")
        target_path.write_text(json.dumps(target), encoding="utf-8")
    scripts = root / "scripts"
    scripts.mkdir()
    (scripts / "quest_zh_tw_cache.json").write_text(
        json.dumps(replacements, ensure_ascii=False), encoding="utf-8"
    )
    return replacements


def replace_quest_name(root: Path, source_value: str, target_value: str) -> None:
    relatives = (
        Path("betterquesting/DefaultQuests.json"),
        Path("betterquesting/resources/craftofthetitans/DefaultQuests.json"),
    )
    for relative in relatives:
        source_path = root / "original" / relative
        target_path = root / "translation" / "config" / relative
        source = json.loads(source_path.read_text(encoding="utf-8"))
        target = json.loads(target_path.read_text(encoding="utf-8"))
        source["questDatabase"][0]["properties"]["betterquesting"]["name"] = source_value
        target["questDatabase"][0]["properties"]["betterquesting"]["name"] = target_value
        source_path.write_text(json.dumps(source), encoding="utf-8")
        target_path.write_text(json.dumps(target), encoding="utf-8")


def replace_one_quest_name_target(root: Path, relative: Path, target_value: str) -> None:
    target_path = root / "translation" / "config" / relative
    target = json.loads(target_path.read_text(encoding="utf-8"))
    target["questDatabase"][0]["properties"]["betterquesting"]["name"] = target_value
    target_path.write_text(json.dumps(target, ensure_ascii=False), encoding="utf-8")


def manifest_with(entries: list[dict]) -> dict:
    return {
        "schema_version": 1,
        "project_version": "1.30",
        "betterquesting_cache_only_sources": EXPECTED_CACHE_ONLY_SOURCES,
        "entries": entries,
    }


class BetterQuestingTests(unittest.TestCase):
    def test_collects_unique_sources_with_all_context_and_game_data(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            replacements = write_fixture(root)
            entries = collect_betterquesting(root)

        by_source = {entry["source"]: entry for entry in entries}
        self.assertEqual(set(by_source), set(replacements))
        self.assertEqual(len(by_source["Quest Description"]["contexts"]), 4)
        quest_context = next(
            context for context in by_source["Quest Name"]["contexts"]
            if context["kind"] == "quest"
        )
        self.assertEqual(quest_context["quest_id"], 7)
        self.assertEqual(quest_context["lines"], [{"line_id": 3, "line_name": "Line Name"}])
        reward = quest_context["game_data"]["rewards"][0]["items"][0]
        self.assertEqual(reward["id"], "minecraft:diamond")
        self.assertEqual(reward["tag"], {"ench": 1})

    def test_collects_observed_translation_that_differs_from_cache(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            replacements = write_fixture(root, bad_target=True)
            entries = collect_betterquesting(root)

        entry = next(entry for entry in entries if entry["source"] == "Quest Name")
        self.assertEqual(entry["current_translation"], replacements["Quest Name"])
        self.assertEqual(
            {context["observed_translation"] for context in entry["contexts"]},
            {"?航炊霅舀?"},
        )

    def test_initial_manifest_rejects_unapproved_observed_context_translation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_fixture(root, bad_target=True)
            entries = collect_betterquesting(root)

        with self.assertRaisesRegex(RuntimeError, "observed translation"):
            validate_manifest(manifest_with(entries), require_applied=True)

    def test_contextual_override_round_trip_and_rejects_unapproved_or_wrong_entry(self) -> None:
        relative = Path("betterquesting/DefaultQuests.json")
        override_translation = "單一情境譯文"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            replacements = write_fixture(root)
            previous_entries = collect_betterquesting(root)
            previous_manifest = manifest_with(previous_entries)
            quest_name = next(
                entry for entry in previous_entries if entry["source"] == "Quest Name"
            )
            location = next(
                context
                for context in quest_name["contexts"]
                if context["source_file"]
                == "original/betterquesting/DefaultQuests.json"
            )
            quest_name["review"].update({
                "status": "changed",
                "categories": ["meaning"],
                "approved_translation": replacements["Quest Name"],
                "reason": "此任務位置需要情境化譯法",
                "evidence": ["任務內容"],
                "affected_files": ["translation/config/betterquesting/DefaultQuests.json"],
                "overrides": [{
                    "source_file": location["source_file"],
                    "json_path": location["json_path"],
                    "translation": override_translation,
                    "reason": "只在這個任務位置使用",
                }],
            })
            validate_manifest(previous_manifest)

            replace_one_quest_name_target(root, relative, override_translation)
            fresh_entries = collect_betterquesting(root)
            merged_entries = merge_entries(fresh_entries, previous_entries)
            merged_manifest = manifest_with(merged_entries)
            validate_manifest(merged_manifest, require_applied=True)

            merged = next(entry for entry in merged_entries if entry["source"] == "Quest Name")
            self.assertEqual(merged["current_translation"], replacements["Quest Name"])
            self.assertEqual(
                next(
                    context["observed_translation"]
                    for context in merged["contexts"]
                    if context["source_file"] == location["source_file"]
                ),
                override_translation,
            )

            unapproved_entries = copy.deepcopy(previous_entries)
            next(
                entry for entry in unapproved_entries if entry["source"] == "Quest Name"
            )["review"]["overrides"] = []
            with self.assertRaisesRegex(RuntimeError, "unapproved translation drift"):
                merge_entries(fresh_entries, unapproved_entries)

            misaddressed = copy.deepcopy(previous_manifest)
            wrong_entry = next(
                entry for entry in misaddressed["entries"]
                if entry["source"] == "Quest Description"
            )
            wrong_location = wrong_entry["contexts"][0]
            wrong_override_entry = next(
                entry for entry in misaddressed["entries"] if entry["source"] == "Quest Name"
            )
            wrong_override_entry["review"]["overrides"][0].update({
                "source_file": wrong_location["source_file"],
                "json_path": wrong_location["json_path"],
            })
            with self.assertRaisesRegex(RuntimeError, "belongs to entry"):
                validate_manifest(misaddressed)

    def test_collects_non_semantic_identity_values(self) -> None:
        for source_value in ("", "\u00a76"):
            with self.subTest(source_value=source_value):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    write_fixture(root)
                    replace_quest_name(root, source_value, source_value)
                    entries = collect_betterquesting(root)

                entry = next(entry for entry in entries if entry["source"] == source_value)
                self.assertEqual(entry["baseline_translation"], source_value)
                self.assertEqual(entry["current_translation"], source_value)
                self.assertEqual(len(entry["contexts"]), 2)

    def test_rejects_changed_non_semantic_identity_value(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_fixture(root)
            replace_quest_name(root, "", "Unexpected text")
            with self.assertRaisesRegex(RuntimeError, "non-semantic source target differs"):
                collect_betterquesting(root)

    def test_rejects_uncached_semantic_source(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_fixture(root)
            replace_quest_name(root, "Uncached semantic text", "Uncached semantic text")
            with self.assertRaisesRegex(RuntimeError, "uncached source"):
                collect_betterquesting(root)

    def test_finds_sorted_cache_only_sources(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            replacements = write_fixture(root)
            cache_path = root / "scripts" / "quest_zh_tw_cache.json"
            cache_path.write_text(
                json.dumps({**replacements, "Zulu Cache Only": "Z", "Alpha Cache Only": "A"}),
                encoding="utf-8",
            )
            cache_only = find_cache_only_sources(root)

        self.assertEqual(cache_only, ["Alpha Cache Only", "Zulu Cache Only"])

    def test_reports_exact_real_cache_only_sources(self) -> None:
        self.assertEqual(
            find_cache_only_sources(ROOT),
            [
                "Bauble Breaker",
                "Extreme Crafting",
                "Laser Drill Precharger",
                "Spectral Dragon",
            ],
        )


if __name__ == "__main__":
    unittest.main()
