"""Fix furigana the analyzer gets wrong in context.

Two sources of corrections:
- Rules in reading_overrides.json, matched by surface plus the text right
  before or after it: 表 before へ/から → おもて, 未だ → いまだ.
- The book's own ruby (Aozora 人体《にんてい》, 未《いま》だ), passed in as
  marked ranges and applied by apply_source_readings().
"""
from __future__ import annotations

import json
import re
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
    if any(text[:start].endswith(item) for item in rule.get("not_before", ())):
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
            if rule.get("whole_word") and not any((span.start, span.end) == (start, end) for span in result):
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


def expand_repeat_marks(reading: str) -> str:
    """Write out Aozora's vertical repeat mark, which horizontal furigana cannot show: さむ／″＼ is さむざむ."""
    voiced = str.maketrans("かきくけこさしすせそたちつてとはひふへほ", "がぎぐげござじずぜぞだぢづでどばびぶべぼ")

    def repeat(match: re.Match) -> str:
        part = match[1]
        return part + (part[0].translate(voiced) + part[1:] if match[2] else part)

    return re.sub(r"([ぁ-ゖァ-ヺー]+)／(″?)＼", repeat, reading)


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
        readings.append((length, length + len(base), expand_repeat_marks(text[middle + 1:end].strip())))
        length += len(base)
        cursor = end + 1
    clean.append(text[cursor:])
    return "".join(clean), readings


def _kana_runs(surface: str) -> list[tuple[int, int, bool]]:
    runs: list[tuple[int, int, bool]] = []
    for index, character in enumerate(surface):
        kana = character in KANA
        if runs and runs[-1][2] == kana:
            runs[-1] = (runs[-1][0], index + 1, kana)
        else:
            runs.append((index, index + 1, kana))
    return runs


def _reading_parts(surface: str, reading: str) -> list[tuple[int, int, str]] | None:
    """Cut a word's reading along its kana: 掻き交ぜ read かきまぜ is 掻=か, き, 交=ま, ぜ."""
    runs = _kana_runs(surface)
    pattern = "".join(re.escape(hiragana(surface[start:end])) if kana else "(.+?)" for start, end, kana in runs)
    match = re.fullmatch(pattern, hiragana(reading))
    if match is None:
        return None
    groups = iter(match.groups())
    return [(start, end, hiragana(surface[start:end]) if kana else next(groups)) for start, end, kana in runs]


def _spliced_reading(surface: str, reading: str, start: int, end: int, book_reading: str) -> str | None:
    """The word's reading with the book's reading for surface[start:end] put in; None when they cannot be lined up."""
    book_reading = hiragana(book_reading)
    # 物の数《かず》 read もののかず cuts two ways along its の; the cut that agrees with the book is the right one.
    agreeing = "".join(
        re.escape(book_reading) if run_start == start else
        "" if start < run_start < end else
        re.escape(hiragana(surface[run_start:run_end])) if kana else "(?:.+?)"
        for run_start, run_end, kana in _kana_runs(surface)
    )
    runs_start_and_end = {offset for run in _kana_runs(surface) for offset in run[:2]}
    if {start, end} <= runs_start_and_end and re.fullmatch(agreeing, hiragana(reading)):
        return hiragana(reading)
    parts = _reading_parts(surface, reading)
    if parts is None:
        return None
    covered = [index for index, (part_start, part_end, _) in enumerate(parts) if start < part_end and part_start < end]
    first, last = covered[0], covered[-1]
    if parts[first][0] == start and parts[last][1] == end:
        return "".join(part[2] for part in parts[:first]) + book_reading + "".join(part[2] for part in parts[last + 1:])
    if first == last:
        # The marked kanji are part of a longer run (鎖帷子 with 帷子《かたびら》): fine when the readings agree.
        part_start, part_end, part = parts[first]
        if (part_start == start and part.startswith(book_reading)) or (part_end == end and part.endswith(book_reading)):
            return hiragana(reading)
    return None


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
            book_start = hiragana(prefix) + hiragana(reading)
            if hiragana(span.reading).startswith(book_start):
                # 抛《ほう》り出し: the analyzer already agrees with the book. 昔《むか》し, 蝙蝠傘《こうもり》:
                # the same word, marked shorter. Show what the book prints; the dictionary
                # reading stays, since that is how the meaning is found.
                if not suffix and hiragana(span.reading) != book_start:
                    result[result.index(span)] = replace(span, reading=book_start)
                continue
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
            # 飛び上《あが》る, 掻き交《ま》ぜ: the marked kanji sit inside a longer word. Put the
            # book's reading in its place; cutting the word there left 飛び with no card.
            inside = (start - span.start, end - span.start)
            spliced = _spliced_reading(span.surface, span.reading, *inside, reading)
            if spliced is not None and span.phrase_key is None:
                lemma_reading = span.lemma_reading
                if span.lemma == span.surface:
                    lemma_reading = spliced
                elif span.lemma[:inside[1]] == span.surface[:inside[1]]:
                    lemma_reading = _spliced_reading(span.lemma, span.lemma_reading, *inside, reading) or lemma_reading
                result[result.index(span)] = replace(span, reading=spliced, lemma_reading=lemma_reading)
                continue
            if span.phrase_key is not None:
                # A phrase was typed in by hand with its dictionary reading, which is how its meaning is found.
                if spliced is not None:
                    result[result.index(span)] = replace(span, reading=spliced)
                continue
        rule = {"match": text[start:end], "reading": reading, "lemma": text[start:end]}
        new_span = _overridden_span(text, start, end, rule, [], tokens)
        result = [span for span in result if not (span.start < end and start < span.end)]
        result.append(new_span)
    return sorted(result, key=lambda span: span.start)
