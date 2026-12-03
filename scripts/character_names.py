from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from japanese_analyzer import KANJI_PATTERN
import html as html_module


SHARED_CHARACTER_WORKS = {
    "game3": ("game2",),
}


def _name_groups(payload: dict, work_id: str | None) -> list:
    if work_id is None:
        return list(payload.values())
    keys = [*SHARED_CHARACTER_WORKS.get(work_id, ()), work_id]
    return [payload.get(key, []) for key in keys]


def load_character_names(path: Path, work_id: str | None = None) -> dict[str, str]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    names: dict[str, str] = {}
    for group in _name_groups(payload, work_id):
        for item in group:
            surface = str(item["surface"])
            reading = str(item["reading"])
            existing = names.get(surface)
            if existing is not None and existing != reading:
                raise ValueError(f"conflicting reading for {surface}")
            names[surface] = reading
    return names


@lru_cache(maxsize=8)
def default_character_names(work_id: str | None = None) -> dict[str, str]:
    path = Path(__file__).with_name("character_names.json")
    # A public clone has no name list. Local study copies keep the file on disk.
    if not path.is_file():
        return {}
    return load_character_names(path, work_id)


def character_name_notes(work_id: str) -> dict[str, tuple[str, str]]:
    """surface → (Korean note, kind such as 등장인물/지명) for names that carry a "ko" note."""
    path = Path(__file__).with_name("character_names.json")
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {
        str(item["surface"]): (str(item["ko"]), str(item.get("pos") or "고유명사"))
        for group in _name_groups(payload, work_id)
        for item in group
        if item.get("ko")
    }


def character_name_spans(
    text: str,
    names: dict[str, str],
    boundaries: set[int] | None = None,
) -> list[tuple[int, int, str, str]]:
    candidates: list[tuple[int, int, str, str]] = []
    for surface, reading in names.items():
        search_from = 0
        while (start := text.find(surface, search_from)) >= 0:
            end = start + len(surface)
            aligned = _aligned_name_span(
                text, start, end, surface, reading, names, boundaries
            )
            if aligned is not None:
                candidates.append(aligned)
            search_from = end
    claimed: list[tuple[int, int]] = []
    spans: list[tuple[int, int, str, str]] = []
    for start, end, surface, reading in sorted(
        candidates, key=lambda item: (-(item[1] - item[0]), item[0])
    ):
        if any(start < claimed_end and claimed_start < end for claimed_start, claimed_end in claimed):
            continue
        spans.append((start, end, surface, reading))
        claimed.append((start, end))
    return sorted(spans, key=lambda item: item[0])


def _aligned_name_span(
    text: str,
    start: int,
    end: int,
    surface: str,
    reading: str,
    names: dict[str, str],
    boundaries: set[int] | None,
) -> tuple[int, int, str, str] | None:
    if boundaries is None:
        return (start, end, surface, reading)
    if start not in boundaries:
        return None
    if end in boundaries:
        return (start, end, surface, reading)
    aligned_end = max((bound for bound in boundaries if start < bound <= end), default=None)
    if aligned_end is None:
        return None
    prefix = text[start:aligned_end]
    prefix_reading = names.get(prefix)
    if prefix_reading is None:
        return None
    return (start, aligned_end, prefix, prefix_reading)


def character_name_html(
    surface: str,
    reading: str,
    css_class: str = "character-name",
) -> str:
    escaped = html_module.escape(surface)
    if reading and KANJI_PATTERN.search(surface):
        content = f"<ruby>{escaped}<rt>{html_module.escape(reading)}</rt></ruby>"
    else:
        content = escaped
    return f'<span class="{css_class}">{content}</span>'
