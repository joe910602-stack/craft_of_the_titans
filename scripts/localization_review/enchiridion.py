from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from .core import assert_equal_except_fields, new_entry, stable_id, walk_visible_fields

VISIBLE_NAMES = frozenset({"displayName", "text", "templatename"})
PAGE_INDEX = re.compile(r"^\$\.book\[(\d+)]")


def canonical_file(relative: Path) -> str:
    parts = relative.parts
    index = parts.index("enchiridion")
    return Path(*parts[index + 1 :]).as_posix()


def collect_enchiridion(project_root: Path) -> list[dict[str, Any]]:
    grouped: defaultdict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    original_root = project_root / "original"
    source_files = sorted(original_root.glob("**/enchiridion/**/*.json"))
    if not source_files:
        raise RuntimeError("no Enchiridion source files found")

    for source_file in source_files:
        relative = source_file.relative_to(original_root)
        target_file = project_root / "translation" / "config" / relative
        if not target_file.is_file():
            raise FileNotFoundError(f"missing Enchiridion translation: {target_file}")
        source_data = json.loads(source_file.read_text(encoding="utf-8"))
        target_data = json.loads(target_file.read_text(encoding="ascii"))
        assert_equal_except_fields(source_data, target_data, VISIBLE_NAMES)
        source_fields = list(walk_visible_fields(source_data, VISIBLE_NAMES))
        target_fields = list(walk_visible_fields(target_data, VISIBLE_NAMES))
        if [field.path for field in source_fields] != [field.path for field in target_fields]:
            raise RuntimeError(f"Enchiridion visible field paths differ: {relative.as_posix()}")

        canonical = canonical_file(relative)
        for source_field, target_field in zip(source_fields, target_fields):
            page_match = PAGE_INDEX.match(source_field.path)
            page_number = None
            if page_match:
                page_number = source_data["book"][int(page_match.group(1))].get("pageNumber")
            key = (canonical, source_field.path, source_field.value)
            grouped[key].append({
                "source_file": (Path("original") / relative).as_posix(),
                "translation_file": (Path("translation/config") / relative).as_posix(),
                "canonical_file": canonical,
                "json_path": source_field.path,
                "field": source_field.key,
                "page_number": page_number,
                "observed_translation": target_field.value,
            })

    entries: list[dict[str, Any]] = []
    for (canonical, json_path, source), grouped_contexts in grouped.items():
        contexts = sorted(
            grouped_contexts, key=lambda item: (item["source_file"], item["json_path"])
        )
        translation = contexts[0]["observed_translation"]
        entries.append(new_entry(
            stable_id("ench", [canonical, json_path, source]),
            "enchiridion",
            source,
            translation,
            contexts,
        ))
    return sorted(entries, key=lambda entry: entry["id"])
