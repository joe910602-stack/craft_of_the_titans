from __future__ import annotations

import copy
import re
from collections import defaultdict
from typing import Any, Iterable


FORMAT_CODE = re.compile(r"§[0-9A-FK-ORa-fk-or]")
URL = re.compile(
    r"(?:https?://|www\.)[^\s，。；）]+|"
    r"(?:[A-Za-z0-9-]+\.)+(?:com|net|org|io|wiki)(?:/[^\s，。；）]*)?",
    re.IGNORECASE,
)
ASCII_WORD = re.compile(r"[A-Za-z][A-Za-z0-9'’+./_-]*")
CJK = re.compile(r"[\u3400-\u9fff]")
BILINGUAL_GLOSS = re.compile(
    r"[A-Za-z][A-Za-z0-9'’+./_-]*(?: +[A-Za-z0-9][A-Za-z0-9'’+./_-]*)*"
    r"[（(][^）)\n]*[\u3400-\u9fff][^）)\n]*[）)]"
)
NON_GLOSS_IDENTIFIERS = {"IC2", "EU", "RF", "GP", "LP", "XP", "GUI", "JEI", "NEI"}


def normalized_words(text: str) -> set[str]:
    text = URL.sub("", text)
    return {word.casefold() for word in ASCII_WORD.findall(text)}


def analyze_translation(source: str, target: str) -> dict[str, Any]:
    flags: list[str] = []
    visible = FORMAT_CODE.sub("", URL.sub("", target)).strip()
    if visible and ASCII_WORD.search(visible) and not CJK.search(visible):
        flags.append("pure_english")
    if FORMAT_CODE.findall(source) != FORMAT_CODE.findall(target):
        flags.append("format_mismatch")
    if source.count("\n") != target.count("\n"):
        flags.append("newline_mismatch")
    if any(url not in target for url in URL.findall(source)):
        flags.append("missing_url")
    for match in BILINGUAL_GLOSS.finditer(target):
        head = re.split(r"[（(]", match.group(0), maxsplit=1)[0]
        if match.start() > 0 and target[match.start() - 1] == "§":
            continue
        if head in NON_GLOSS_IDENTIFIERS or re.fullmatch(r"[A-Za-z]+\d+", head):
            continue
        flags.append("bilingual_gloss")
        break
    added_words = sorted(normalized_words(target) - normalized_words(source))
    if added_words:
        flags.append("added_english")
    return {"flags": sorted(flags), "added_words": added_words}


def priority_for(flags: list[str]) -> str:
    flag_set = set(flags)
    if flag_set & {"format_mismatch", "newline_mismatch", "missing_url"}:
        return "critical"
    if flag_set & {"pure_english", "bilingual_gloss"}:
        return "high"
    if flag_set & {"added_english", "duplicate_target"}:
        return "medium"
    return "normal"


def duplicate_targets(
    source_targets: Iterable[tuple[str, str]],
) -> list[tuple[str, list[str]]]:
    targets: defaultdict[str, list[str]] = defaultdict(list)
    for source, target in source_targets:
        targets[target].append(source)
    return [
        (target, sources)
        for target, sources in targets.items()
        if len(sources) > 1 and len(target) >= 4
    ]


def apply_audits(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = copy.deepcopy(entries)
    duplicated = {
        target
        for target, _sources in duplicate_targets(
            (entry["source"], entry["current_translation"])
            for entry in result
            if entry["system"] == "betterquesting"
        )
    }
    for entry in result:
        target = entry["current_translation"]
        flags = analyze_translation(entry["source"], target)["flags"]
        if entry["system"] == "betterquesting" and target in duplicated:
            flags.append("duplicate_target")
        flags = sorted(set(flags))
        entry["audit"] = {"priority": priority_for(flags), "flags": flags}
    return result
