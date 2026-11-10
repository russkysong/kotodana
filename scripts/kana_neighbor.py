"""Fill one Korean gloss when the characters around a blank span pick a single sense.

Homophones such as おく stay blank unless a neighbor rule matches. The glossary
key itself is never given every sense at once.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from glossary_models import GlossaryEntry, JapaneseToken, LearningSpan
from japanese_analyzer import KANJI_PATTERN, katakana_to_hiragana


SOURCE = "kana-neighbor"
SOURCE_ID = "fugu-2026-09-30"
_EDGE = frozenset(" \t\n\r\u3000「」『』（）()【】〈〉《》［］[]\"'")
_PERSON_COUNT = re.compile(r"(?:[0-9０-９]+|[一二三四五六七八九十百千両数何]+)人$")
_SUBARU_NAME = re.compile(r"菜月[・･]?$")
_TEAR_LEMMAS = frozenset({"泣く", "こぼれる", "あふれる"})
_STOP_IT = ("にしろ", "にしなさい", "にしないと")
_ROYAL_AFTER = ("の", "は", "が", "を", "へ", "に", "も")
_NUMERAL_BEFORE = frozenset("0123456789０１２３４５６７８９一二三四五六七八九十百千万")
_IIKAGEN_COMMAND_END = ("ろ", "よ", "なさい", "くれ")


@dataclass(frozen=True)
class NeighborMatch:
    entry: GlossaryEntry
    reading: str | None = None
    category: str | None = None


def promoted_spans(
    text: str,
    tokens: tuple[JapaneseToken, ...],
    covered: list[tuple[int, int]],
) -> tuple[LearningSpan, ...]:
    """Surface a suffix only when a neighbor rule can gloss it.

    とも after a person count is a suffix, so the ordinary span selector drops it.
    """
    promoted: list[LearningSpan] = []
    for token in tokens:
        if token.lemma != "とも" or token.pos[:1] != ("接尾辞",):
            continue
        if any(token.start < end and start < token.end for start, end in covered):
            continue
        span = LearningSpan(
            surface=token.surface,
            lemma=token.lemma,
            reading=token.reading,
            lemma_reading=token.lemma_reading or token.reading,
            normalized=token.normalized,
            pos=token.pos,
            start=token.start,
            end=token.end,
        )
        if neighbor_match(text, span, tokens) is not None:
            promoted.append(span)
    return tuple(promoted)


def neighbor_match(
    text: str,
    span: LearningSpan,
    tokens: tuple[JapaneseToken, ...],
) -> NeighborMatch | None:
    """Return a gloss only when one neighbor rule applies to this span."""
    forms = {
        span.surface,
        span.lemma,
        katakana_to_hiragana(span.surface),
        katakana_to_hiragana(span.lemma),
    }
    before = text[:span.start]
    after = text[span.end:]
    if "おく" in forms and before.endswith(("て", "で")):
        return _gloss(span, "동사", "(…해) 두다")
    if "ゆく" in forms and before.endswith(("て", "で")):
        return _gloss(span, "동사", "(…해) 가다")
    if "すむ" in forms and before.endswith(("ないで", "ずに")):
        return _gloss(span, "동사", "(…하지 않고) 면하다")
    if "とも" in forms and _PERSON_COUNT.search(before):
        return _gloss(span, "접미사", "…모두")
    if "いえ" in forms and _at_sentence_edge(before) and after.startswith("、"):
        return _gloss(span, "감탄사", "아니요")
    if "よし" in forms and _at_sentence_edge(before) and after.startswith("、"):
        return _gloss(span, "감탄사", "좋아!")
    if "もっとも" in forms and _at_sentence_edge(before) and after.startswith("、"):
        return _gloss(span, "접속사", "하긴")
    if "たとえ" in forms and _concessive_tatoe(after):
        return _gloss(span, "부사", "설령")
    if "あう" in forms and _previous_is_verb(tokens, span.start):
        return _gloss(span, "동사", "서로 …하다")
    if forms & {"ボロボロ", "ぼろぼろ"} and _next_lemma(tokens, span.end) in _TEAR_LEMMAS:
        return _gloss(span, "부사", "뚝뚝 떨어지는 모양")
    if "いい加減" in forms and (match := _iikagen(before, after)):
        return match
    if (span.surface.startswith("白黒") or span.lemma.startswith("白黒")) and before.endswith("目を"):
        rest = span.surface[len("白黒"):] + after
        if rest.startswith(("させ", "する", "、")):
            return _gloss(span, "표현", "당황해 눈을 희번덕거리다")
    if span.lemma == "逆立てる":
        return _gloss(span, "동사", "곤두세우다", reading=_rendaku(span.reading, "さかた", "さかだ", "さかだてる"))
    if span.lemma == "嘲笑う":
        return _gloss(span, "동사", "비웃다", reading=_rendaku(span.reading, "あざけわら", "あざわら", "あざわらう"))
    if span.surface == "術" and before.endswith(("為す", "なす")) and after.startswith(("なく", "ない", "なし", "もな", "のな")):
        return _gloss(span, "명사", "도리", reading="すべ")
    if "一振り" in forms and before.endswith("含まれた"):
        return _gloss(span, "명사", "한 자루", reading="ひとふり")
    if span.surface == "余" and after.startswith(_ROYAL_AFTER) and not _preceded_by_numeral(before):
        return _gloss(span, "대명사", "짐", reading="よ")
    if "呪" in forms and after[:1] and KANJI_PATTERN.match(after):
        return _gloss(span, "명사", "주술·주문·저주", reading="じゅ")
    if "昴" in forms and _SUBARU_NAME.search(before):
        return NeighborMatch(
            GlossaryEntry("昴", "すばる", "고유명사", (), "lookup", SOURCE, SOURCE_ID),
            category="name",
        )
    return None


def _gloss(
    span: LearningSpan,
    pos_ko: str,
    meaning: str,
    reading: str | None = None,
) -> NeighborMatch:
    shown = reading or span.lemma_reading or span.reading
    return NeighborMatch(
        GlossaryEntry(span.lemma, shown, pos_ko, (meaning,), "verified", SOURCE, SOURCE_ID),
        reading=reading,
    )


def _iikagen(before: str, after: str) -> NeighborMatch | None:
    if before.endswith("もう") and after.startswith("、"):
        return _gloss_text("いい加減", "いいかげん", "부사", "이제 슬슬")
    if after.startswith("、"):
        return _gloss_text("いい加減", "いいかげん", "부사", "정말이지")
    if _iikagen_command(after):
        return _gloss_text("いい加減", "いいかげん", "부사", "그만 좀")
    if after.startswith("な") and not after.startswith(("など", "なら")):
        return _gloss_text("いい加減", "いいかげん", "연체사", "되는대로인")
    return None


def _iikagen_command(after: str) -> bool:
    if after.startswith(_STOP_IT):
        return True
    if not after.startswith("に"):
        return False
    chunk = after[1:]
    for stopper in "、。！？!?」』）)":
        if stopper in chunk:
            chunk = chunk[:chunk.index(stopper)]
    return chunk.endswith(_IIKAGEN_COMMAND_END)


def _gloss_text(lemma: str, reading: str, pos_ko: str, meaning: str) -> NeighborMatch:
    return NeighborMatch(
        GlossaryEntry(lemma, reading, pos_ko, (meaning,), "verified", SOURCE, SOURCE_ID),
    )


def _rendaku(reading: str, wrong: str, right: str, fallback: str) -> str:
    if wrong in reading:
        return reading.replace(wrong, right, 1)
    return reading or fallback


def _preceded_by_numeral(before: str) -> bool:
    index = len(before) - 1
    while index >= 0 and before[index] in _EDGE:
        index -= 1
    return index >= 0 and before[index] in _NUMERAL_BEFORE


def _at_sentence_edge(before: str) -> bool:
    index = len(before) - 1
    while index >= 0 and before[index] in _EDGE:
        index -= 1
    return index < 0


def _concessive_tatoe(after: str) -> bool:
    if after.startswith("話"):
        return False
    window = after
    for stopper in ("、", "。"):
        if stopper in window:
            window = window[:window.index(stopper)]
    return "ても" in window or "でも" in window


def _previous_is_verb(tokens: tuple[JapaneseToken, ...], start: int) -> bool:
    previous = [token for token in tokens if token.end == start]
    return bool(previous) and previous[-1].pos[:1] == ("動詞",)


def _next_lemma(tokens: tuple[JapaneseToken, ...], end: int) -> str:
    following = [token for token in tokens if token.start == end]
    return following[0].lemma if following else ""
