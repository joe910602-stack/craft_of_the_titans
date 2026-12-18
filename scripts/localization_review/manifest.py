from __future__ import annotations

import copy
from collections import Counter
from pathlib import Path
from typing import Any

from . import SCHEMA_VERSION
from .audits import apply_audits
from .betterquesting import collect_betterquesting, find_cache_only_sources
from .enchiridion import collect_enchiridion


PROJECT_VERSION = "1.30"
SYSTEMS = {"betterquesting", "enchiridion"}
STATUSES = {"pending", "confirmed", "changed", "intentionally_preserved", "needs_user"}
CATEGORIES = {
    "terminology",
    "meaning",
    "game_data",
    "naturalness",
    "zh_tw",
    "format",
    "proper_name",
}
PRIORITIES = {"critical", "high", "medium", "normal"}
AUDIT_FLAGS = {
    "added_english",
    "bilingual_gloss",
    "duplicate_target",
    "format_mismatch",
    "missing_url",
    "newline_mismatch",
    "pure_english",
}
EXPECTED_UNITS = {"betterquesting": 938, "enchiridion": 77}
EXPECTED_LOCATIONS = {"betterquesting": 2844, "enchiridion": 144}
EXPECTED_CACHE_ONLY_SOURCES = [
    "Bauble Breaker",
    "Extreme Crafting",
    "Laser Drill Precharger",
    "Spectral Dragon",
]

TOP_LEVEL_KEYS = {
    "schema_version",
    "project_version",
    "betterquesting_cache_only_sources",
    "entries",
}
ENTRY_KEYS = {
    "id",
    "system",
    "source",
    "baseline_translation",
    "current_translation",
    "contexts",
    "audit",
    "review",
}
AUDIT_KEYS = {"priority", "flags"}
REVIEW_KEYS = {
    "status",
    "categories",
    "approved_translation",
    "reason",
    "evidence",
    "affected_files",
    "affected_rules",
    "overrides",
}
OVERRIDE_KEYS = {"source_file", "json_path", "translation", "reason"}
BQ_CONTEXT_BASE_KEYS = {
    "source_file",
    "translation_file",
    "json_path",
    "field",
    "kind",
    "observed_translation",
    "game_data",
}
BQ_QUEST_CONTEXT_KEYS = BQ_CONTEXT_BASE_KEYS | {"quest_id", "lines"}
BQ_LINE_CONTEXT_KEYS = BQ_CONTEXT_BASE_KEYS | {"line_id", "line_name"}
ENCHIRIDION_CONTEXT_KEYS = {
    "source_file",
    "translation_file",
    "canonical_file",
    "json_path",
    "field",
    "page_number",
    "observed_translation",
}
GAME_DATA_KEYS = {"icon", "tasks", "rewards"}
ITEM_STACK_REQUIRED_KEYS = {"path", "id"}
ITEM_STACK_OPTIONAL_KEYS = {"count", "damage", "ore_dict", "tag"}


def _fail(field: str, detail: str, entry_id: str | None = None) -> None:
    prefix = f"entry {entry_id} " if entry_id is not None else ""
    raise RuntimeError(f"{prefix}field {field}: {detail}")


def _require_exact_keys(
    value: Any,
    expected: set[str],
    field: str,
    entry_id: str | None = None,
) -> dict[str, Any]:
    if type(value) is not dict:
        _fail(field, "must be an object", entry_id)
    missing = sorted(expected - set(value))
    if missing:
        _fail(f"{field}.{missing[0]}", "missing required key", entry_id)
    extra = sorted(set(value) - expected)
    if extra:
        _fail(field, f"contains extra keys: {extra}", entry_id)
    return value


def _require_string(
    value: Any,
    field: str,
    entry_id: str | None = None,
    *,
    nonempty: bool = False,
) -> str:
    if type(value) is not str:
        _fail(field, "must be a string", entry_id)
    if nonempty and not value:
        _fail(field, "must not be empty", entry_id)
    return value


def _require_int(value: Any, field: str, entry_id: str) -> int:
    if type(value) is not int:
        _fail(field, "must be an integer", entry_id)
    return value


def _validate_string_list(
    value: Any,
    field: str,
    entry_id: str | None = None,
    *,
    supported: set[str] | None = None,
    legacy_name: str | None = None,
) -> list[str]:
    if type(value) is not list:
        detail = f"{legacy_name} must be a list" if legacy_name else "must be a list"
        _fail(field, detail, entry_id)
    if not all(type(item) is str for item in value):
        detail = (
            f"{legacy_name} must contain strings"
            if legacy_name
            else "must contain only strings"
        )
        _fail(field, detail, entry_id)
    for index, item in enumerate(value):
        if not item.strip():
            _fail(f"{field}[{index}]", "must not be blank", entry_id)
    if len(value) != len(set(value)):
        _fail(field, "contains duplicate members", entry_id)
    if supported is not None:
        unsupported = sorted(set(value) - supported)
        if unsupported:
            _fail(field, f"contains unsupported values: {unsupported}", entry_id)
    return value


def _validate_json_value(value: Any, field: str, entry_id: str) -> None:
    if value is None or type(value) in {str, int, float, bool}:
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _validate_json_value(item, f"{field}[{index}]", entry_id)
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                _fail(field, "object keys must be strings", entry_id)
            _validate_json_value(item, f"{field}.{key}", entry_id)
        return
    _fail(field, "must contain JSON-compatible data", entry_id)


def _validate_item_stack(value: Any, field: str, entry_id: str) -> None:
    if type(value) is not dict:
        _fail(field, "item_stack must be an object", entry_id)
    missing = sorted(ITEM_STACK_REQUIRED_KEYS - set(value))
    if missing:
        _fail(f"{field}.item_stack.{missing[0]}", "missing required key", entry_id)
    extra = sorted(set(value) - ITEM_STACK_REQUIRED_KEYS - ITEM_STACK_OPTIONAL_KEYS)
    if extra:
        _fail(f"{field}.item_stack", f"contains extra keys: {extra}", entry_id)
    _require_string(value["path"], f"{field}.item_stack.path", entry_id, nonempty=True)
    _require_string(value["id"], f"{field}.item_stack.id", entry_id, nonempty=True)
    for key in ("count", "damage"):
        if key in value:
            _require_int(value[key], f"{field}.item_stack.{key}", entry_id)
    if "ore_dict" in value:
        _require_string(value["ore_dict"], f"{field}.item_stack.ore_dict", entry_id)
    if "tag" in value:
        if type(value["tag"]) is not dict:
            _fail(f"{field}.item_stack.tag", "must be an object", entry_id)
        _validate_json_value(value["tag"], f"{field}.item_stack.tag", entry_id)


def _validate_item_stack_list(value: Any, field: str, entry_id: str) -> None:
    if type(value) is not list:
        _fail(field, "must be a list", entry_id)
    for index, stack in enumerate(value):
        _validate_item_stack(stack, f"{field}[{index}]", entry_id)


def _validate_game_data(value: Any, field: str, entry_id: str) -> None:
    game_data = _require_exact_keys(value, GAME_DATA_KEYS, field, entry_id)
    _validate_item_stack_list(game_data["icon"], f"{field}.icon", entry_id)
    if type(game_data["tasks"]) is not list:
        _fail(f"{field}.tasks", "must be a list", entry_id)
    for index, task in enumerate(game_data["tasks"]):
        task_field = f"{field}.tasks[{index}]"
        task = _require_exact_keys(task, {"task_id", "items"}, task_field, entry_id)
        _require_string(task["task_id"], f"{task_field}.task_id", entry_id)
        _validate_item_stack_list(task["items"], f"{task_field}.items", entry_id)
    if type(game_data["rewards"]) is not list:
        _fail(f"{field}.rewards", "must be a list", entry_id)
    for index, reward in enumerate(game_data["rewards"]):
        reward_field = f"{field}.rewards[{index}]"
        reward = _require_exact_keys(
            reward, {"reward_id", "items"}, reward_field, entry_id
        )
        _require_string(reward["reward_id"], f"{reward_field}.reward_id", entry_id)
        _validate_item_stack_list(reward["items"], f"{reward_field}.items", entry_id)


def _context_identity(context: dict[str, Any]) -> tuple[str, str]:
    return context["source_file"], context["json_path"]


def _validate_context(
    value: Any,
    system: str,
    index: int,
    entry_id: str,
) -> dict[str, Any]:
    field = f"contexts[{index}]"
    if type(value) is not dict:
        _fail(field, "must be an object", entry_id)
    if system == "betterquesting":
        kind = value.get("kind")
        if type(kind) is not str:
            _fail(f"{field}.kind", "must be a string", entry_id)
        if kind == "quest":
            context = _require_exact_keys(value, BQ_QUEST_CONTEXT_KEYS, field, entry_id)
        elif kind == "line":
            context = _require_exact_keys(value, BQ_LINE_CONTEXT_KEYS, field, entry_id)
        else:
            _fail(f"{field}.kind", f"unsupported value: {kind!r}", entry_id)
        for key in (
            "source_file",
            "translation_file",
            "json_path",
            "field",
            "kind",
            "observed_translation",
        ):
            _require_string(
                context[key],
                f"{field}.{key}",
                entry_id,
                nonempty=key != "observed_translation",
            )
        if context["field"] not in {"name", "desc"}:
            _fail(f"{field}.field", "unsupported Better Questing field", entry_id)
        if kind == "quest":
            _require_int(context["quest_id"], f"{field}.quest_id", entry_id)
            if type(context["lines"]) is not list:
                _fail(f"{field}.lines", "must be a list", entry_id)
            line_ids: list[int] = []
            for line_index, line in enumerate(context["lines"]):
                line_field = f"{field}.lines[{line_index}]"
                line = _require_exact_keys(
                    line, {"line_id", "line_name"}, line_field, entry_id
                )
                line_ids.append(
                    _require_int(line["line_id"], f"{line_field}.line_id", entry_id)
                )
                _require_string(line["line_name"], f"{line_field}.line_name", entry_id)
            if len(line_ids) != len(set(line_ids)):
                _fail(f"{field}.lines", "contains duplicate line identities", entry_id)
            _validate_game_data(context["game_data"], f"{field}.game_data", entry_id)
        else:
            _require_int(context["line_id"], f"{field}.line_id", entry_id)
            _require_string(context["line_name"], f"{field}.line_name", entry_id)
            _require_exact_keys(context["game_data"], set(), f"{field}.game_data", entry_id)
        return context

    context = _require_exact_keys(value, ENCHIRIDION_CONTEXT_KEYS, field, entry_id)
    for key in (
        "source_file",
        "translation_file",
        "canonical_file",
        "json_path",
        "field",
        "observed_translation",
    ):
        _require_string(
            context[key],
            f"{field}.{key}",
            entry_id,
            nonempty=key != "observed_translation",
        )
    if context["field"] not in {"displayName", "text", "templatename"}:
        _fail(f"{field}.field", "unsupported Enchiridion field", entry_id)
    if context["page_number"] is not None:
        _require_int(context["page_number"], f"{field}.page_number", entry_id)
    return context


def _validate_review(value: Any, entry_id: str) -> list[dict[str, str]]:
    review = _require_exact_keys(value, REVIEW_KEYS, "review", entry_id)
    status = _require_string(review["status"], "review.status", entry_id)
    if status not in STATUSES:
        _fail("review.status", f"invalid review status: {status!r}", entry_id)
    categories = _validate_string_list(
        review["categories"],
        "review.categories",
        entry_id,
        supported=CATEGORIES,
        legacy_name="review categories",
    )
    approved = review["approved_translation"]
    if approved is not None:
        _require_string(approved, "review.approved_translation", entry_id)
    reason = _require_string(review["reason"], "review.reason", entry_id)
    evidence = _validate_string_list(review["evidence"], "review.evidence", entry_id)
    affected_files = _validate_string_list(
        review["affected_files"], "review.affected_files", entry_id
    )
    _validate_string_list(review["affected_rules"], "review.affected_rules", entry_id)

    overrides = review["overrides"]
    if type(overrides) is not list:
        _fail("review.overrides", "review overrides must be a list", entry_id)
    if not all(type(override) is dict for override in overrides):
        _fail("review.overrides", "review overrides must contain objects", entry_id)
    validated_overrides: list[dict[str, str]] = []
    override_identities: set[tuple[str, str]] = set()
    for index, raw_override in enumerate(overrides):
        override_field = f"review.overrides[{index}]"
        override = _require_exact_keys(raw_override, OVERRIDE_KEYS, override_field, entry_id)
        if not all(type(override[key]) is str for key in OVERRIDE_KEYS):
            _fail(
                override_field,
                "contextual override fields must be strings",
                entry_id,
            )
        for key in ("source_file", "json_path", "reason"):
            if not override[key]:
                _fail(f"{override_field}.{key}", "must not be empty", entry_id)
        identity = (override["source_file"], override["json_path"])
        if identity in override_identities:
            _fail("review.overrides", "contains duplicate location", entry_id)
        override_identities.add(identity)
        validated_overrides.append(override)

    if status == "changed":
        if approved is None:
            _fail("review.approved_translation", "changed entry lacks approved translation", entry_id)
        if not reason:
            _fail("review.reason", "changed entry lacks reason", entry_id)
        if not categories:
            _fail("review.categories", "changed entry lacks category", entry_id)
        if not evidence:
            _fail("review.evidence", "changed entry lacks evidence", entry_id)
        if not affected_files:
            _fail("review.affected_files", "changed entry lacks affected files", entry_id)
    elif approved is not None:
        _fail(
            "review.approved_translation",
            "is only allowed when review.status is changed",
            entry_id,
        )
    if status in {"intentionally_preserved", "needs_user"} and not reason:
        _fail("review.reason", "review decision lacks reason", entry_id)
    if validated_overrides and status in {"pending", "needs_user"}:
        _fail("review.overrides", "approved overrides require a resolved status", entry_id)
    return validated_overrides


def _validate_entry(value: Any, index: int) -> tuple[dict[str, Any], list[dict[str, str]]]:
    fallback = f"entries[{index}]"
    if type(value) is not dict:
        _fail(fallback, "must be an object")
    raw_id = value.get("id")
    entry_id = raw_id if type(raw_id) is str and raw_id else fallback
    entry = _require_exact_keys(value, ENTRY_KEYS, "entry", entry_id)
    _require_string(entry["id"], "id", entry_id, nonempty=True)
    system = _require_string(entry["system"], "system", entry_id)
    if system not in SYSTEMS:
        _fail("system", f"unsupported value: {system!r}", entry_id)
    _require_string(entry["source"], "source", entry_id)
    _require_string(entry["baseline_translation"], "baseline_translation", entry_id)
    _require_string(entry["current_translation"], "current_translation", entry_id)
    contexts = entry["contexts"]
    if type(contexts) is not list:
        _fail("contexts", "must be a list", entry_id)
    if not contexts:
        _fail("contexts", "must contain at least one physical context", entry_id)
    for context_index, context in enumerate(contexts):
        _validate_context(context, system, context_index, entry_id)
    audit = _require_exact_keys(entry["audit"], AUDIT_KEYS, "audit", entry_id)
    priority = _require_string(audit["priority"], "audit.priority", entry_id)
    if priority not in PRIORITIES:
        _fail("audit.priority", f"unsupported value: {priority!r}", entry_id)
    _validate_string_list(
        audit["flags"], "audit.flags", entry_id, supported=AUDIT_FLAGS
    )
    overrides = _validate_review(entry["review"], entry_id)
    return entry, overrides


def _entries_by_id(entries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    ids: list[str] = []
    for index, entry in enumerate(entries):
        if type(entry) is not dict or type(entry.get("id")) is not str:
            _fail(f"entries[{index}].id", "must be a string")
        ids.append(entry["id"])
    if len(ids) != len(set(ids)):
        raise RuntimeError("duplicate stable ID")
    return {entry["id"]: entry for entry in entries}


def _validate_cache_only_sources(manifest: dict[str, Any]) -> None:
    sources = manifest["betterquesting_cache_only_sources"]
    try:
        _validate_string_list(sources, "betterquesting_cache_only_sources")
    except RuntimeError as error:
        raise RuntimeError(f"Better Questing cache-only sources are invalid: {error}") from error
    if sources != sorted(sources):
        raise RuntimeError("Better Questing cache-only sources are not sorted")
    if sources != EXPECTED_CACHE_ONLY_SOURCES:
        raise RuntimeError("Better Questing cache-only sources changed")


def validate_manifest(manifest: dict[str, Any], require_applied: bool = False) -> None:
    manifest = _require_exact_keys(manifest, TOP_LEVEL_KEYS, "manifest")
    if type(manifest["schema_version"]) is not int:
        _fail("schema_version", "must be an integer")
    if manifest["schema_version"] != SCHEMA_VERSION:
        _fail("schema_version", "unsupported manifest schema version")
    _require_string(manifest["project_version"], "project_version")
    if manifest["project_version"] != PROJECT_VERSION:
        _fail("project_version", f"must equal {PROJECT_VERSION!r}")
    _validate_cache_only_sources(manifest)
    entries = manifest["entries"]
    if type(entries) is not list:
        _fail("entries", "manifest entries must be a list")

    validated: list[tuple[dict[str, Any], list[dict[str, str]]]] = []
    for index, entry in enumerate(entries):
        validated.append(_validate_entry(entry, index))
    _entries_by_id(entries)

    owners: dict[tuple[str, str], list[tuple[str, dict[str, Any]]]] = {}
    for entry, _overrides in validated:
        for context in entry["contexts"]:
            owners.setdefault(_context_identity(context), []).append((entry["id"], context))

    override_maps: dict[str, dict[tuple[str, str], dict[str, str]]] = {}
    for entry, overrides in validated:
        own_contexts: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for context in entry["contexts"]:
            own_contexts.setdefault(_context_identity(context), []).append(context)
        override_map: dict[tuple[str, str], dict[str, str]] = {}
        for override in overrides:
            identity = (override["source_file"], override["json_path"])
            matches = own_contexts.get(identity, [])
            if len(matches) > 1:
                _fail("review.overrides", "location matches multiple contexts", entry["id"])
            if not matches:
                other_entries = sorted({owner for owner, _context in owners.get(identity, [])})
                if other_entries:
                    _fail(
                        "review.overrides",
                        f"location belongs to entry {other_entries[0]}",
                        entry["id"],
                    )
                _fail("review.overrides", "location matches no context", entry["id"])
            override_map[identity] = override
        override_maps[entry["id"]] = override_map

    duplicates = [
        (identity, matches)
        for identity, matches in owners.items()
        if len(matches) > 1
    ]
    if duplicates:
        identity, matches = duplicates[0]
        entry_ids = sorted(owner for owner, _context in matches)
        _fail(
            "contexts",
            f"duplicate physical identity {identity!r} in entries {entry_ids}",
            entry_ids[0],
        )

    entry_sources = {entry["source"] for entry, _overrides in validated}
    if entry_sources.intersection(manifest["betterquesting_cache_only_sources"]):
        raise RuntimeError("Better Questing cache-only source appears in review entries")

    if require_applied:
        for entry, _overrides in validated:
            review = entry["review"]
            if (
                review["status"] == "changed"
                and entry["current_translation"] != review["approved_translation"]
            ):
                raise RuntimeError(
                    f"approved translation is not applied: {entry['id']}"
                )
            override_map = override_maps[entry["id"]]
            common_context_found = False
            for context in entry["contexts"]:
                identity = _context_identity(context)
                override = override_map.get(identity)
                if override is not None:
                    if context["observed_translation"] != override["translation"]:
                        raise RuntimeError(
                            f"contextual override is not applied: {entry['id']} "
                            f"{identity!r}"
                        )
                else:
                    common_context_found = True
                    if context["observed_translation"] != entry["current_translation"]:
                        raise RuntimeError(
                            f"common translation is not applied to observed translation: "
                            f"{entry['id']} {identity!r}"
                        )
            if not common_context_found:
                raise RuntimeError(
                    f"common translation is not present in an actual context: {entry['id']}"
                )


def _context_without_observed(context: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in context.items() if key != "observed_translation"}


def merge_entries(
    fresh_entries: list[dict[str, Any]],
    previous_entries: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    fresh_by_id = _entries_by_id(fresh_entries)
    previous_by_id = _entries_by_id(previous_entries)
    if set(fresh_by_id) != set(previous_by_id):
        missing = sorted(set(previous_by_id) - set(fresh_by_id))
        added = sorted(set(fresh_by_id) - set(previous_by_id))
        raise RuntimeError(f"manifest IDs changed: missing={missing} added={added}")
    merged: list[dict[str, Any]] = []
    for entry_id in sorted(fresh_by_id):
        fresh = copy.deepcopy(fresh_by_id[entry_id])
        previous = previous_by_id[entry_id]
        for key in ("system", "source"):
            if fresh[key] != previous[key]:
                raise RuntimeError(f"source context drift for {entry_id}: {key}")

        fresh_contexts = {
            _context_identity(context): context for context in fresh["contexts"]
        }
        previous_contexts = {
            _context_identity(context): context for context in previous["contexts"]
        }
        if set(fresh_contexts) != set(previous_contexts):
            raise RuntimeError(f"source context drift for {entry_id}: contexts")
        for identity in sorted(fresh_contexts):
            if _context_without_observed(fresh_contexts[identity]) != _context_without_observed(
                previous_contexts[identity]
            ):
                raise RuntimeError(
                    f"source context drift for {entry_id}: context {identity!r}"
                )

        review = previous["review"]
        common_translation = (
            review["approved_translation"]
            if review["status"] == "changed"
            else previous["current_translation"]
        )
        if (
            fresh["system"] == "betterquesting"
            and fresh["current_translation"] != common_translation
        ):
            raise RuntimeError(f"unapproved translation drift for {entry_id}")
        override_map = {
            (override["source_file"], override["json_path"]): override
            for override in review["overrides"]
        }
        common_context_found = False
        for identity, context in fresh_contexts.items():
            override = override_map.get(identity)
            if override is not None:
                if context["observed_translation"] != override["translation"]:
                    raise RuntimeError(
                        f"contextual override drift for {entry_id}: {identity!r}"
                    )
            else:
                common_context_found = True
                if context["observed_translation"] != common_translation:
                    raise RuntimeError(f"unapproved translation drift for {entry_id}")
        if not common_context_found:
            raise RuntimeError(f"approved common translation is absent for {entry_id}")

        fresh["current_translation"] = common_translation
        fresh["baseline_translation"] = previous["baseline_translation"]
        fresh["review"] = copy.deepcopy(review)
        merged.append(fresh)
    return merged


def validate_coverage(manifest: dict[str, Any]) -> None:
    _validate_cache_only_sources(manifest)
    entries = manifest["entries"]
    units = Counter(entry["system"] for entry in entries)
    locations = Counter(
        entry["system"] for entry in entries for _context in entry["contexts"]
    )
    if dict(units) != EXPECTED_UNITS:
        raise RuntimeError(f"review unit coverage differs: {dict(units)}")
    if dict(locations) != EXPECTED_LOCATIONS:
        raise RuntimeError(f"review location coverage differs: {dict(locations)}")


def build_manifest(
    project_root: Path,
    previous: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if previous is not None:
        validate_manifest(previous)
    fresh = collect_betterquesting(project_root) + collect_enchiridion(project_root)
    if previous is not None:
        fresh = merge_entries(fresh, previous["entries"])
    fresh = apply_audits(fresh)
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "project_version": PROJECT_VERSION,
        "betterquesting_cache_only_sources": sorted(find_cache_only_sources(project_root)),
        "entries": sorted(fresh, key=lambda entry: entry["id"]),
    }
    validate_manifest(manifest, require_applied=True)
    validate_coverage(manifest)
    return manifest
