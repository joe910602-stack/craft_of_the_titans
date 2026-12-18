from __future__ import annotations

import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, Sequence


@dataclass(frozen=True)
class VisibleField:
    path: str
    key: str
    value: str


def walk_visible_fields(
    value: Any,
    field_names: frozenset[str],
    path: str = "$",
) -> Iterator[VisibleField]:
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            if key in field_names and isinstance(child, str):
                yield VisibleField(child_path, key, child)
            yield from walk_visible_fields(child, field_names, child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk_visible_fields(child, field_names, f"{path}[{index}]")


def stable_id(prefix: str, parts: Sequence[str]) -> str:
    payload = "\0".join(parts).encode("utf-8")
    return f"{prefix}-{hashlib.sha256(payload).hexdigest()[:16]}"


def assert_equal_except_fields(
    source: Any,
    target: Any,
    field_names: frozenset[str],
    path: str = "$",
) -> None:
    if type(source) is not type(target):
        raise RuntimeError(f"value type differs at {path}")
    if isinstance(source, dict):
        if source.keys() != target.keys():
            raise RuntimeError(f"object keys differ at {path}")
        for key in source:
            if (
                key in field_names
                and isinstance(source[key], str)
                and isinstance(target[key], str)
            ):
                continue
            assert_equal_except_fields(source[key], target[key], field_names, f"{path}.{key}")
    elif isinstance(source, list):
        if len(source) != len(target):
            raise RuntimeError(f"list length differs at {path}")
        for index, (source_item, target_item) in enumerate(zip(source, target)):
            assert_equal_except_fields(
                source_item, target_item, field_names, f"{path}[{index}]"
            )
    elif source != target:
        raise RuntimeError(f"non-visible value differs at {path}")


def new_entry(
    entry_id: str,
    system: str,
    source: str,
    translation: str,
    contexts: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "id": entry_id,
        "system": system,
        "source": source,
        "baseline_translation": translation,
        "current_translation": translation,
        "contexts": contexts,
        "audit": {"priority": "normal", "flags": []},
        "review": {
            "status": "pending",
            "categories": [],
            "approved_translation": None,
            "reason": "",
            "evidence": [],
            "affected_files": [],
            "affected_rules": [],
            "overrides": [],
        },
    }


def atomic_write_text(path: Path, content: str, encoding: str = "utf-8") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding=encoding,
            newline="\n",
            prefix=f".{path.name}.",
            suffix=".tmp",
            dir=path.parent,
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            handle.write(normalized)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
