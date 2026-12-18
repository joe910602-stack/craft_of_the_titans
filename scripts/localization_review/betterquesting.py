from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from .core import assert_equal_except_fields, new_entry, stable_id, walk_visible_fields

BOOK_RELATIVES = (
    Path("betterquesting/DefaultQuests.json"),
    Path("betterquesting/resources/craftofthetitans/DefaultQuests.json"),
)
VISIBLE_NAMES = frozenset({"name", "desc"})
NON_SEMANTIC_IDENTITY_VALUES = frozenset({"", "\u00a76"})


def item_stacks(value: Any, path: str = "$") -> list[dict[str, Any]]:
    stacks: list[dict[str, Any]] = []
    if isinstance(value, dict):
        item_id = value.get("id")
        if isinstance(item_id, str) and ":" in item_id:
            stack = {"path": path, "id": item_id}
            for source_key, target_key in (
                ("Count", "count"), ("Damage", "damage"), ("OreDict", "ore_dict"), ("tag", "tag")
            ):
                if source_key in value:
                    stack[target_key] = value[source_key]
            stacks.append(stack)
        for key, child in value.items():
            stacks.extend(item_stacks(child, f"{path}.{key}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            stacks.extend(item_stacks(child, f"{path}[{index}]"))
    return stacks


def quest_game_data(quest: dict[str, Any]) -> dict[str, Any]:
    properties = quest.get("properties", {}).get("betterquesting", {})
    tasks = [
        {"task_id": task.get("taskID", ""), "items": item_stacks(task, f"$.tasks[{index}]")}
        for index, task in enumerate(quest.get("tasks", []))
    ]
    rewards = [
        {"reward_id": reward.get("rewardID", ""), "items": item_stacks(reward, f"$.rewards[{index}]")}
        for index, reward in enumerate(quest.get("rewards", []))
    ]
    return {
        "icon": item_stacks(properties.get("icon", {}), "$.properties.betterquesting.icon"),
        "tasks": tasks,
        "rewards": rewards,
    }


def find_cache_only_sources(project_root: Path) -> list[str]:
    cache_path = project_root / "scripts" / "quest_zh_tw_cache.json"
    cache: dict[str, str] = json.loads(cache_path.read_text(encoding="utf-8"))
    source_values: set[str] = set()
    for relative in BOOK_RELATIVES:
        source_file = project_root / "original" / relative
        source_data = json.loads(source_file.read_text(encoding="utf-8"))
        for collection in ("questDatabase", "questLines"):
            for source_entry in source_data[collection]:
                source_values.update(
                    field.value for field in walk_visible_fields(source_entry, VISIBLE_NAMES)
                )
    return sorted(set(cache) - source_values)


def collect_betterquesting(project_root: Path) -> list[dict[str, Any]]:
    cache_path = project_root / "scripts" / "quest_zh_tw_cache.json"
    cache: dict[str, str] = json.loads(cache_path.read_text(encoding="utf-8"))
    grouped: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)

    for relative in BOOK_RELATIVES:
        source_file = project_root / "original" / relative
        translation_file = project_root / "translation" / "config" / relative
        source_data = json.loads(source_file.read_text(encoding="utf-8"))
        target_data = json.loads(translation_file.read_text(encoding="utf-8"))
        assert_equal_except_fields(source_data, target_data, VISIBLE_NAMES)

        source_ids = {
            key: [entry[id_key] for entry in source_data[key]]
            for key, id_key in (("questDatabase", "questID"), ("questLines", "lineID"))
        }
        target_ids = {
            key: [entry[id_key] for entry in target_data[key]]
            for key, id_key in (("questDatabase", "questID"), ("questLines", "lineID"))
        }
        if source_ids != target_ids:
            raise RuntimeError(f"Better Questing entry order or IDs differ: {relative.as_posix()}")

        quest_to_lines: defaultdict[int, list[int]] = defaultdict(list)
        line_names = {
            line["lineID"]: line.get("properties", {}).get("betterquesting", {}).get("name", "")
            for line in source_data["questLines"]
        }
        for line in source_data["questLines"]:
            for reference in line.get("quests", []):
                quest_to_lines[reference["id"]].append(line["lineID"])

        for collection, id_key, kind in (
            ("questDatabase", "questID", "quest"),
            ("questLines", "lineID", "line"),
        ):
            for index, (source_entry, target_entry) in enumerate(
                zip(source_data[collection], target_data[collection])
            ):
                prefix = f"$.{collection}[{index}]"
                source_fields = list(walk_visible_fields(source_entry, VISIBLE_NAMES, prefix))
                target_fields = list(walk_visible_fields(target_entry, VISIBLE_NAMES, prefix))
                if [field.path for field in source_fields] != [field.path for field in target_fields]:
                    raise RuntimeError(f"visible field paths differ: {relative.as_posix()} {prefix}")
                for source_field, target_field in zip(source_fields, target_fields):
                    if source_field.value in cache:
                        expected_translation = cache[source_field.value]
                    elif source_field.value in NON_SEMANTIC_IDENTITY_VALUES:
                        expected_translation = source_field.value
                        if target_field.value != source_field.value:
                            raise RuntimeError(
                                "non-semantic source target differs: "
                                f"{relative.as_posix()} {source_field.path}"
                            )
                    else:
                        raise RuntimeError(f"uncached source: {source_field.value!r}")
                    entry_id = source_entry[id_key]
                    context: dict[str, Any] = {
                        "source_file": (Path("original") / relative).as_posix(),
                        "translation_file": (Path("translation/config") / relative).as_posix(),
                        "json_path": source_field.path,
                        "field": source_field.key,
                        "kind": kind,
                        "observed_translation": target_field.value,
                    }
                    if kind == "quest":
                        context.update({
                            "quest_id": entry_id,
                            "lines": [
                                {"line_id": line_id, "line_name": line_names[line_id]}
                                for line_id in sorted(quest_to_lines.get(entry_id, []))
                            ],
                            "game_data": quest_game_data(source_entry),
                        })
                    else:
                        context.update({
                            "line_id": entry_id,
                            "line_name": line_names[entry_id],
                            "game_data": {},
                        })
                    grouped[source_field.value].append(context)

    entries: list[dict[str, Any]] = []
    for source, grouped_contexts in grouped.items():
        contexts = sorted(grouped_contexts, key=lambda item: (item["source_file"], item["json_path"]))
        translation = cache.get(source, source)
        entries.append(new_entry(stable_id("bq", [source]), "betterquesting", source, translation, contexts))
    return sorted(entries, key=lambda entry: entry["id"])
