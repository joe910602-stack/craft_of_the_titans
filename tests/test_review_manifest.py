from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from audit_quest_translations import analyze_cache
from localization_review.audits import analyze_translation, apply_audits
from localization_review.core import new_entry
from localization_review.manifest import (
    build_manifest,
    merge_entries,
    validate_coverage,
    validate_manifest,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXPECTED_CACHE_ONLY_SOURCES = [
    "Bauble Breaker",
    "Extreme Crafting",
    "Laser Drill Precharger",
    "Spectral Dragon",
]


def manifest_with(entries: list[dict]) -> dict:
    return {
        "schema_version": 1,
        "project_version": "1.30",
        "betterquesting_cache_only_sources": list(EXPECTED_CACHE_ONLY_SOURCES),
        "entries": entries,
    }


def bq_line_context(
    observed_translation: str = "甲",
    *,
    source_file: str = "original/betterquesting/A.json",
    json_path: str = "$.questLines[0].properties.betterquesting.name",
) -> dict:
    return {
        "source_file": source_file,
        "translation_file": source_file.replace("original/", "translation/config/", 1),
        "json_path": json_path,
        "field": "name",
        "kind": "line",
        "observed_translation": observed_translation,
        "line_id": 3,
        "line_name": "Line Name",
        "game_data": {},
    }


def bq_quest_context(observed_translation: str = "甲") -> dict:
    return {
        "source_file": "original/betterquesting/A.json",
        "translation_file": "translation/config/betterquesting/A.json",
        "json_path": "$.questDatabase[0].properties.betterquesting.name",
        "field": "name",
        "kind": "quest",
        "observed_translation": observed_translation,
        "quest_id": 7,
        "lines": [{"line_id": 3, "line_name": "Line Name"}],
        "game_data": {
            "icon": [{
                "path": "$.properties.betterquesting.icon",
                "id": "minecraft:stone",
                "count": 1,
                "damage": 0,
                "ore_dict": "",
            }],
            "tasks": [{"task_id": "bq_standard:retrieval", "items": []}],
            "rewards": [{"reward_id": "bq_standard:item", "items": []}],
        },
    }


def valid_entry(
    entry_id: str = "bq-a",
    translation: str = "甲",
    *,
    context: dict | None = None,
) -> dict:
    if context is None:
        context = bq_line_context(translation)
    return new_entry(entry_id, "betterquesting", "A", translation, [context])


def approved_override(entry: dict, context: dict, translation: str = "情境譯文") -> dict:
    entry["review"].update({
        "status": "changed",
        "categories": ["meaning"],
        "approved_translation": entry["current_translation"],
        "reason": "核准位置專屬譯法",
        "evidence": ["任務情境"],
        "affected_files": [context["translation_file"]],
        "overrides": [{
            "source_file": context["source_file"],
            "json_path": context["json_path"],
            "translation": translation,
            "reason": "此位置語意不同",
        }],
    })
    return entry


class ManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.real_manifest = build_manifest(PROJECT_ROOT)

    def test_audit_priorities_are_deterministic(self) -> None:
        entries = [new_entry(
            "bq-a", "betterquesting", "Open URL https://a.example", "純中文", []
        )]
        audited = apply_audits(entries)
        self.assertEqual(
            audited[0]["audit"], {"priority": "critical", "flags": ["missing_url"]}
        )

    def test_short_duplicate_targets_are_not_flagged(self) -> None:
        entries = [
            new_entry("bq-a", "betterquesting", "A", "短譯", []),
            new_entry("bq-b", "betterquesting", "B", "短譯", []),
        ]
        self.assertEqual(
            [entry["audit"]["flags"] for entry in apply_audits(entries)],
            [[], []],
        )

    def test_long_duplicate_targets_are_flagged(self) -> None:
        entries = [
            new_entry("bq-a", "betterquesting", "A", "重複譯文", []),
            new_entry("bq-b", "betterquesting", "B", "重複譯文", []),
        ]
        self.assertEqual(
            [entry["audit"] for entry in apply_audits(entries)],
            [
                {"priority": "medium", "flags": ["duplicate_target"]},
                {"priority": "medium", "flags": ["duplicate_target"]},
            ],
        )

    def test_both_consumers_use_shared_duplicate_analysis(self) -> None:
        entries = [
            new_entry("bq-a", "betterquesting", "A", "重複譯文", []),
            new_entry("bq-b", "betterquesting", "B", "重複譯文", []),
        ]
        with patch(
            "localization_review.audits.duplicate_targets",
            return_value=[],
            create=True,
        ):
            audited = apply_audits(entries)
            legacy = analyze_cache({"A": "重複譯文", "B": "重複譯文"})
        self.assertEqual(
            ([entry["audit"]["flags"] for entry in audited], legacy["duplicate_target"]),
            ([[], []], []),
        )

    def test_duplicate_analysis_uses_four_character_boundary_for_both_consumers(self) -> None:
        entries = [
            new_entry("bq-a", "betterquesting", "A", "短譯", []),
            new_entry("bq-b", "betterquesting", "B", "短譯", []),
            new_entry("bq-c", "betterquesting", "C", "四字譯文", []),
            new_entry("bq-d", "betterquesting", "D", "四字譯文", []),
        ]
        audited = apply_audits(entries)
        legacy = analyze_cache({
            "A": "短譯",
            "B": "短譯",
            "C": "四字譯文",
            "D": "四字譯文",
        })
        self.assertEqual(
            [entry["audit"]["flags"] for entry in audited],
            [[], [], ["duplicate_target"], ["duplicate_target"]],
        )
        self.assertEqual(legacy["duplicate_target"], [("四字譯文", ["C", "D"])])

    def test_structured_analysis_reports_added_words(self) -> None:
        self.assertEqual(
            analyze_translation("Use the machine", "使用 machine 並按下 Start"),
            {"flags": ["added_english"], "added_words": ["start"]},
        )

    def test_legacy_audit_consumes_shared_analysis(self) -> None:
        shared_result = {"flags": ["missing_url"], "added_words": []}
        with patch("audit_quest_translations.analyze_translation", return_value=shared_result):
            findings = analyze_cache({"source": "target"})
        self.assertEqual(findings["missing_url"], [("source", "target")])

    def test_merge_preserves_review_and_baseline(self) -> None:
        old = valid_entry("bq-a", "舊譯", context=bq_line_context("舊譯"))
        old["review"].update({
            "status": "changed",
            "categories": ["terminology"],
            "approved_translation": "新譯",
            "reason": "統一術語",
            "evidence": ["Minecraft 慣用譯名"],
            "affected_files": ["translation/config/betterquesting/DefaultQuests.json"],
        })
        fresh = valid_entry("bq-a", "新譯", context=bq_line_context("新譯"))
        merged = merge_entries([fresh], [old])
        self.assertEqual(merged[0]["baseline_translation"], "舊譯")
        self.assertEqual(merged[0]["review"], old["review"])

    def test_merge_rejects_unexplained_translation_change(self) -> None:
        old = valid_entry("bq-a", "原譯", context=bq_line_context("原譯"))
        fresh = valid_entry("bq-a", "被改動", context=bq_line_context("被改動"))
        with self.assertRaisesRegex(RuntimeError, "unapproved translation drift"):
            merge_entries([fresh], [old])

    def test_merge_rejects_missing_old_id(self) -> None:
        old = valid_entry("bq-old", "甲")
        fresh = new_entry(
            "bq-new",
            "betterquesting",
            "B",
            "乙",
            [bq_line_context("乙", json_path="$.questLines[1].properties.betterquesting.name")],
        )
        with self.assertRaisesRegex(RuntimeError, "manifest IDs changed"):
            merge_entries([fresh], [old])

    def test_merge_rejects_duplicate_id_before_mapping_entries(self) -> None:
        entry = valid_entry()
        with self.assertRaisesRegex(RuntimeError, "duplicate stable ID"):
            merge_entries([entry, copy.deepcopy(entry)], [entry])

    def test_validation_rejects_duplicate_id(self) -> None:
        entry = valid_entry()
        with self.assertRaisesRegex(RuntimeError, "duplicate stable ID"):
            validate_manifest(manifest_with([entry, entry]))

    def test_validation_can_require_approved_translation_to_be_applied(self) -> None:
        entry = valid_entry("bq-a", "舊譯", context=bq_line_context("舊譯"))
        entry["review"].update({
            "status": "changed",
            "categories": ["meaning"],
            "approved_translation": "新譯",
            "reason": "修正誤譯",
            "evidence": ["任務獎勵資料"],
            "affected_files": ["translation/config/betterquesting/DefaultQuests.json"],
        })
        manifest = manifest_with([entry])
        validate_manifest(manifest)
        with self.assertRaisesRegex(RuntimeError, "approved translation is not applied"):
            validate_manifest(manifest, require_applied=True)

    def test_validation_rejects_invalid_cache_only_diagnostics(self) -> None:
        invalid_values = [
            None,
            EXPECTED_CACHE_ONLY_SOURCES[:-1],
            EXPECTED_CACHE_ONLY_SOURCES + [EXPECTED_CACHE_ONLY_SOURCES[-1]],
            list(reversed(EXPECTED_CACHE_ONLY_SOURCES)),
        ]
        for value in invalid_values:
            with self.subTest(value=value):
                manifest = manifest_with([])
                manifest["betterquesting_cache_only_sources"] = value
                with self.assertRaisesRegex(RuntimeError, "cache-only sources"):
                    validate_manifest(manifest)

    def test_validation_rejects_non_list_review_containers(self) -> None:
        for field in ("categories", "overrides"):
            for value in ({}, ""):
                with self.subTest(field=field, value=value):
                    entry = new_entry("bq-a", "betterquesting", "A", "甲", [])
                    entry["contexts"] = [bq_line_context("甲")]
                    entry["review"][field] = value
                    with self.assertRaisesRegex(RuntimeError, f"review {field} must be a list"):
                        validate_manifest(manifest_with([entry]))

    def test_validation_rejects_invalid_review_container_members(self) -> None:
        cases = [
            ("categories", [1], "review categories must contain strings"),
            ("overrides", [""], "review overrides must contain objects"),
            (
                "overrides",
                [{
                    "source_file": 1,
                    "json_path": "$.name",
                    "translation": "譯文",
                    "reason": "context",
                }],
                "contextual override fields must be strings",
            ),
        ]
        for field, value, message in cases:
            with self.subTest(field=field, value=value):
                entry = new_entry("bq-a", "betterquesting", "A", "甲", [])
                entry["contexts"] = [bq_line_context("甲")]
                entry["review"][field] = value
                with self.assertRaisesRegex(RuntimeError, message):
                    validate_manifest(manifest_with([entry]))

    def test_validation_rejects_cache_only_source_mixed_into_entries(self) -> None:
        entry = new_entry(
            "bq-a",
            "betterquesting",
            "Bauble Breaker",
            "飾品破壞者",
            [bq_line_context("飾品破壞者")],
        )
        with self.assertRaisesRegex(RuntimeError, "cache-only source appears in review entries"):
            validate_manifest(manifest_with([entry]))

    def test_validation_rejects_malformed_manifest_schema_with_runtime_errors(self) -> None:
        cases = [
            (
                "wrong project version",
                lambda manifest: manifest.__setitem__("project_version", "1.29"),
                "project_version",
            ),
            (
                "boolean schema version",
                lambda manifest: manifest.__setitem__("schema_version", True),
                "schema_version",
            ),
            (
                "extra top-level key",
                lambda manifest: manifest.__setitem__("unexpected", []),
                "manifest",
            ),
            (
                "missing review key",
                lambda manifest: manifest["entries"][0]["review"].pop("reason"),
                "review.reason",
            ),
            (
                "extra review key",
                lambda manifest: manifest["entries"][0]["review"].__setitem__(
                    "unexpected", "value"
                ),
                "review",
            ),
            (
                "numeric needs-user reason",
                lambda manifest: manifest["entries"][0]["review"].update({
                    "status": "needs_user", "reason": 7,
                }),
                "review.reason",
            ),
            (
                "wrong audit type",
                lambda manifest: manifest["entries"][0].__setitem__("audit", []),
                "audit",
            ),
            (
                "wrong audit flags type",
                lambda manifest: manifest["entries"][0]["audit"].__setitem__(
                    "flags", "missing_url"
                ),
                "audit.flags",
            ),
            (
                "wrong contexts type",
                lambda manifest: manifest["entries"][0].__setitem__("contexts", {}),
                "contexts",
            ),
            (
                "boolean line id",
                lambda manifest: manifest["entries"][0]["contexts"][0].__setitem__(
                    "line_id", True
                ),
                "contexts.*line_id",
            ),
            (
                "numeric current translation",
                lambda manifest: manifest["entries"][0].__setitem__(
                    "current_translation", 1
                ),
                "current_translation",
            ),
            (
                "unsupported system",
                lambda manifest: manifest["entries"][0].__setitem__("system", "unknown"),
                "system.*unsupported",
            ),
            (
                "unsupported priority",
                lambda manifest: manifest["entries"][0]["audit"].__setitem__(
                    "priority", "urgent"
                ),
                "audit.priority.*unsupported",
            ),
            (
                "unsupported status",
                lambda manifest: manifest["entries"][0]["review"].__setitem__(
                    "status", "approved"
                ),
                "review.status.*invalid",
            ),
            (
                "unsupported category",
                lambda manifest: manifest["entries"][0]["review"].__setitem__(
                    "categories", ["spelling"]
                ),
                "review.categories.*unsupported",
            ),
            (
                "extra context key",
                lambda manifest: manifest["entries"][0]["contexts"][0].__setitem__(
                    "unexpected", "value"
                ),
                r"contexts\[0\].*extra",
            ),
            (
                "wrong evidence member type",
                lambda manifest: manifest["entries"][0]["review"].__setitem__(
                    "evidence", [1]
                ),
                "review.evidence.*strings",
            ),
        ]
        for name, mutate, message in cases:
            with self.subTest(name=name):
                manifest = manifest_with([valid_entry()])
                mutate(manifest)
                with self.assertRaisesRegex(RuntimeError, message):
                    validate_manifest(manifest)

    def test_validation_rejects_duplicate_string_list_members(self) -> None:
        values = {
            "categories": ["meaning", "meaning"],
            "evidence": ["source", "source"],
            "affected_files": ["translation/config/a.json", "translation/config/a.json"],
            "affected_rules": ["A -> 甲", "A -> 甲"],
        }
        for field, value in values.items():
            with self.subTest(field=field):
                entry = valid_entry()
                entry["review"][field] = value
                with self.assertRaisesRegex(RuntimeError, f"review.{field}.*duplicate"):
                    validate_manifest(manifest_with([entry]))

    def test_validation_rejects_duplicate_context_identity(self) -> None:
        context = bq_line_context()
        entry = new_entry(
            "bq-a", "betterquesting", "A", "甲", [context, copy.deepcopy(context)]
        )
        with self.assertRaisesRegex(RuntimeError, "contexts.*duplicate"):
            validate_manifest(manifest_with([entry]))

    def test_changed_review_rejects_blank_string_list_members(self) -> None:
        for field in ("evidence", "affected_files", "affected_rules", "categories"):
            for blank in ("", "   ", "\t\n"):
                with self.subTest(field=field, blank=blank):
                    entry = valid_entry()
                    entry["review"].update({
                        "status": "changed",
                        "categories": ["meaning"],
                        "approved_translation": "甲",
                        "reason": "Reviewed translation",
                        "evidence": ["Quest context"],
                        "affected_files": ["translation/config/betterquesting/A.json"],
                    })
                    entry["review"][field] = [blank]
                    with self.assertRaisesRegex(RuntimeError, f"review.{field}.*blank"):
                        validate_manifest(manifest_with([entry]), require_applied=True)

    def test_validation_rejects_malformed_game_data_and_item_stacks(self) -> None:
        cases = [
            (
                "wrong game-data type",
                lambda context: context.__setitem__("game_data", []),
                "game_data",
            ),
            (
                "missing game-data key",
                lambda context: context["game_data"].pop("tasks"),
                "game_data.tasks",
            ),
            (
                "numeric task id",
                lambda context: context["game_data"]["tasks"][0].__setitem__(
                    "task_id", 1
                ),
                "task_id",
            ),
            (
                "boolean item count",
                lambda context: context["game_data"]["icon"][0].__setitem__(
                    "count", True
                ),
                "count",
            ),
            (
                "missing item id",
                lambda context: context["game_data"]["icon"][0].pop("id"),
                "item_stack.id",
            ),
            (
                "extra item key",
                lambda context: context["game_data"]["icon"][0].__setitem__(
                    "unexpected", 1
                ),
                "item_stack",
            ),
        ]
        for name, mutate, message in cases:
            with self.subTest(name=name):
                context = bq_quest_context()
                mutate(context)
                with self.assertRaisesRegex(RuntimeError, message):
                    validate_manifest(manifest_with([valid_entry(context=context)]))

    def test_contextual_override_must_match_one_context_on_its_own_entry(self) -> None:
        own_context = bq_line_context()
        other_context = bq_line_context(
            "乙",
            source_file="original/betterquesting/B.json",
            json_path="$.questLines[1].properties.betterquesting.name",
        )

        zero_match = approved_override(valid_entry(context=own_context), own_context)
        zero_match["review"]["overrides"][0]["json_path"] = "$.missing.name"
        with self.assertRaisesRegex(RuntimeError, "review.overrides.*matches no context"):
            validate_manifest(manifest_with([zero_match]))

        multiple_match = approved_override(
            new_entry(
                "bq-a",
                "betterquesting",
                "A",
                "甲",
                [own_context, copy.deepcopy(own_context)],
            ),
            own_context,
        )
        with self.assertRaisesRegex(RuntimeError, "review.overrides.*matches multiple contexts"):
            validate_manifest(manifest_with([multiple_match]))

        duplicate_override = approved_override(valid_entry(context=own_context), own_context)
        duplicate_override["review"]["overrides"].append(
            copy.deepcopy(duplicate_override["review"]["overrides"][0])
        )
        with self.assertRaisesRegex(RuntimeError, "review.overrides.*duplicate location"):
            validate_manifest(manifest_with([duplicate_override]))

        wrong_entry = approved_override(valid_entry(context=own_context), other_context)
        second = new_entry("bq-b", "betterquesting", "B", "乙", [other_context])
        with self.assertRaisesRegex(RuntimeError, "review.overrides.*belongs to entry bq-b"):
            validate_manifest(manifest_with([wrong_entry, second]))

    def test_require_applied_checks_common_and_contextual_override_translations(self) -> None:
        override_context = bq_line_context()
        common_context = bq_line_context(
            source_file="original/betterquesting/B.json",
            json_path="$.questLines[1].properties.betterquesting.name",
        )
        entry = approved_override(
            new_entry(
                "bq-a",
                "betterquesting",
                "A",
                "甲",
                [override_context, common_context],
            ),
            override_context,
        )
        validate_manifest(manifest_with([entry]))
        with self.assertRaisesRegex(RuntimeError, "contextual override is not applied"):
            validate_manifest(manifest_with([entry]), require_applied=True)

        entry["contexts"][0]["observed_translation"] = "情境譯文"
        validate_manifest(manifest_with([entry]), require_applied=True)

        entry["contexts"][1]["observed_translation"] = "未核准共用譯文"
        with self.assertRaisesRegex(RuntimeError, "common translation is not applied"):
            validate_manifest(manifest_with([entry]), require_applied=True)

    def test_real_manifest_has_exact_units_locations_and_diagnostics(self) -> None:
        entries = self.real_manifest["entries"]
        units = {
            system: sum(entry["system"] == system for entry in entries)
            for system in ("betterquesting", "enchiridion")
        }
        locations = {
            system: sum(
                len(entry["contexts"]) for entry in entries if entry["system"] == system
            )
            for system in ("betterquesting", "enchiridion")
        }
        self.assertEqual(units, {"betterquesting": 938, "enchiridion": 77})
        self.assertEqual(locations, {"betterquesting": 2844, "enchiridion": 144})
        self.assertEqual(
            self.real_manifest["betterquesting_cache_only_sources"],
            EXPECTED_CACHE_ONLY_SOURCES,
        )
        self.assertEqual({entry["review"]["status"] for entry in entries}, {"pending"})

    def test_coverage_validation_independently_checks_diagnostics(self) -> None:
        manifest = copy.deepcopy(self.real_manifest)
        manifest["betterquesting_cache_only_sources"] = EXPECTED_CACHE_ONLY_SOURCES[:-1]
        with self.assertRaisesRegex(RuntimeError, "cache-only sources"):
            validate_coverage(manifest)


if __name__ == "__main__":
    unittest.main()
