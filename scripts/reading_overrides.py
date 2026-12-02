"""Fix furigana the analyzer gets wrong in context.

Two sources of corrections:
- Rules in reading_overrides.json, matched by surface plus the text right
  before or after it: 表 before へ/から → おもて, 未だ → いまだ.
- The book's own ruby (Aozora 人体《にんてい》, 未《いま》だ), passed in as
  marked ranges and applied by apply_source_readings().
"""
from __future__ import annotations

import json
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

from glossary_models import JapaneseToken, LearningSpan

RULES_PATH = Path(__file__).with_name("reading_overrides.json")


@lru_cache(maxsize=4)
def load_rules(path: Path = RULES_PATH) -> tuple[dict, ...]:
    if not path.is_file():
        return ()
    rules = json.loads(path.read_text(encoding="utf-8"))["rules"]
    for rule in rules:
        if not rule.get("match") or not rule.get("reading"):
            raise ValueError(f"reading override needs match and reading: {rule!r}")
    return tuple(rules)


def _context_ok(text: str, start: int, end: int, rule: dict) -> bool:
    after = rule.get("after")
    if after is not None and not any(text.startswith(item, end) for item in after):
        return False
    before = rule.get("before")
    if before is not None and not any(text[:start].endswith(item) for item in before):
        return False
    not_after = rule.get("not_after", ())
    return not any(text.startswith(item, end) for item in not_after)


def _overridden_span(
    text: str, start: int, end: int, rule: dict,
    spans: list[LearningSpan], tokens: tuple[JapaneseToken, ...],
) -> LearningSpan:
    reading = rule["reading"]
    exact = next((span for span in spans if span.start == start and span.end == end), None)
    if exact is not None and "lemma" not in rule:
        lemma_reading = rule.get("lemma_reading") or (
            reading if exact.lemma == exact.surface else exact.lemma_reading
        )
        return replace(exact, reading=reading, lemma_reading=lemma_reading)
    first = next((token for token in tokens if token.start == start), None)
    lemma = rule.get("lemma", text[start:end])
    return LearningSpan(
        surface=text[start:end],
        lemma=lemma,
        reading=reading,
        pos=tuple(rule["pos"]) if "pos" in rule else (first.pos if first else ("名詞",)),
        start=start,
        end=end,
        lemma_reading=rule.get("lemma_reading", reading),
        normalized=lemma,
    )


def apply_reading_overrides(
    text: str,
    spans: list[LearningSpan],
    tokens: tuple[JapaneseToken, ...],
    protected: list[tuple[int, int]] = (),
    rules: tuple[dict, ...] | None = None,
) -> list[LearningSpan]:
    """Return spans with context rules applied. Protected ranges (names) are left alone."""
    rules = load_rules() if rules is None else rules
    if not rules:
        return spans
    boundaries = {0, len(text)} | {offset for token in tokens for offset in (token.start, token.end)}
    result = list(spans)
    for rule in rules:
        match = rule["match"]
        position = text.find(match)
        while position >= 0:
            start, end = position, position + len(match)
            position = text.find(match, end)
            if start not in boundaries or end not in boundaries:
                continue
            if not _context_ok(text, start, end, rule):
                continue
            if any(start < p_end and p_start < end for p_start, p_end in protected):
                continue
            new_span = _overridden_span(text, start, end, rule, result, tokens)
            result = [span for span in result if not (span.start < end and start < span.end)]
            result.append(new_span)
    return sorted(result, key=lambda span: span.start)


KANA = set(chr(c) for c in range(0x3041, 0x3097)) | set(chr(c) for c in range(0x30A1, 0x30FB)) | {"ー"}
SOURCE_RUBY_OPEN, SOURCE_RUBY_SEPARATOR, SOURCE_RUBY_CLOSE = "\ue000", "\ue001", "\ue002"


def is_kana(value: str) -> bool:
    return all(character in KANA for character in value)


def hiragana(value: str) -> str:
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in value)


def split_source_ruby(text: str) -> tuple[str, list[tuple[int, int, str]]]:
    """Strip ruby markers (open base separator reading close) from text; return clean text and ranges."""
    clean: list[str] = []
    readings: list[tuple[int, int, str]] = []
    cursor = 0
    length = 0
    while (start := text.find(SOURCE_RUBY_OPEN, cursor)) >= 0:
        middle = text.find(SOURCE_RUBY_SEPARATOR, start)
        end = text.find(SOURCE_RUBY_CLOSE, middle)
        if middle < 0 or end < 0:
            break
        before = text[cursor:start]
        base = text[start + 1:middle]
        clean.extend((before, base))
        length += len(before)
        readings.append((length, length + len(base), text[middle + 1:end].strip()))
        length += len(base)
        cursor = end + 1
    clean.append(text[cursor:])
    return "".join(clean), readings


def apply_source_readings(
    text: str,
    spans: list[LearningSpan],
    tokens: tuple[JapaneseToken, ...],
    source_readings: list[tuple[int, int, str]],
    protected: list[tuple[int, int]] = (),
) -> list[LearningSpan]:
    """Use the book's own ruby (Aozora 人体《にんてい》, 未《いま》だ) for the words it covers."""
    result = list(spans)
    for start, end, reading in source_readings:
        if not reading or any(start < p_end and p_start < end for p_start, p_end in protected):
            continue
        overlapping = [span for span in result if span.start < end and start < span.end]
        if len(overlapping) == 1 and overlapping[0].start <= start and end <= overlapping[0].end:
            span = overlapping[0]
            prefix, suffix = text[span.start:start], text[end:span.end]
            if hiragana(span.reading).startswith(hiragana(prefix) + hiragana(reading)) or (
                not prefix and hiragana(span.reading) == hiragana(reading)
            ):
                continue  # the analyzer already agrees with the book (抛《ほう》り出し)
            if is_kana(prefix) and is_kana(suffix):
                full = hiragana(prefix) + reading + hiragana(suffix)
                lemma_reading = span.lemma_reading
                base = text[start:end]
                if span.lemma == span.surface:
                    lemma_reading = full
                elif span.lemma.startswith(prefix + base) and is_kana(span.lemma[len(prefix + base):]):
                    lemma_reading = hiragana(prefix) + reading + hiragana(span.lemma[len(prefix + base):])
                result[result.index(span)] = replace(span, reading=full, lemma_reading=lemma_reading)
                continue
        rule = {"match": text[start:end], "reading": reading, "lemma": text[start:end]}
        new_span = _overridden_span(text, start, end, rule, [], tokens)
        result = [span for span in result if not (span.start < end and start < span.end)]
        result.append(new_span)
    return sorted(result, key=lambda span: span.start)
