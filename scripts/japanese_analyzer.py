from __future__ import annotations

import json
import re
import warnings
from functools import lru_cache
from collections.abc import Mapping
from pathlib import Path

from sudachipy import dictionary
from sudachipy.tokenizer import Tokenizer

from build_compound_allowlist import should_keep_compound
from glossary_models import JapaneseToken, LearningSpan


EXCLUDED_MAJOR_POS = {"助詞", "助動詞", "補助記号", "空白", "記号", "接尾辞"}
NEVER_WORDS = {"補助記号", "空白", "記号"}
EXCLUDED_SUBPOS = {"接尾辞"}
AUXILIARY_LEMMAS = {"いる", "おる", "れる", "られる", "せる", "させる"}
DAI_COUNTERS = frozenset({"章"})
DAI_ORDINAL_READINGS = {
    "第一章": "だいいっしょう",
    "第二章": "だいにしょう",
    "第三章": "だいさんしょう",
    "第四章": "だいよんしょう",
    "第五章": "だいごしょう",
    "第六章": "だいろくしょう",
    "第七章": "だいななしょう",
    "第八章": "だいはっしょう",
    "第九章": "だいくしょう",
    "第十章": "だいじゅっしょう",
}
JAPANESE_PATTERN = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]")
KANJI_PATTERN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
# Kana letters and the long-vowel mark. The kana block also holds 「・」, which is not a word.
_KANA_SURFACE = re.compile(r"^[\u3041-\u3096\u309d\u309e\u30a1-\u30fa\u30fc\u30fd\u30fe]+$")
_KATAKANA_ONLY = re.compile(r"^[\u30a1-\u30fa\u30fc\u30fd\u30fe]+$")
# Old kana spellings (あゝ) and the long-vowel mark (へえー) are not split scraps.
_REPAIR_SKIP_MARKS = frozenset("ゝゞー")
_SHORT_KANA_MIN = 1
_SHORT_KANA_MAX = 3
# A joined onomatopoeia that ends in と (とんと, ぱっと) is an adverb.
_JOINED_TO_ADVERB_POS = ("副詞", "*", "*", "*", "*", "*")
_JOIN_BLOCKED_POS = frozenset({"助動詞", "接尾辞"})
_HEADWORD_CACHE_PATH = Path(__file__).with_name("daijirin_headwords.json")


def katakana_to_hiragana(value: str) -> str:
    return "".join(
        chr(ord(character) - 0x60)
        if "ァ" <= character <= "ヶ"
        else character
        for character in value
    )


class SudachiAnalyzer:
    def __init__(self):
        self._dictionary = dictionary.Dictionary(dict="core")
        self._tokenizer = self._dictionary.create(Tokenizer.SplitMode.B)

    @lru_cache(maxsize=8192)
    def tokenize(self, text: str) -> tuple[JapaneseToken, ...]:
        result: list[JapaneseToken] = []
        cursor = 0
        for morpheme in self._tokenizer.tokenize(text):
            surface = morpheme.surface()
            start = text.find(surface, cursor)
            if start < 0:
                raise ValueError(f"Sudachi surface not found: {surface!r}")
            end = start + len(surface)
            lemma = morpheme.dictionary_form() or surface
            reading = katakana_to_hiragana(morpheme.reading_form() or surface)
            result.append(JapaneseToken(
                surface=surface,
                lemma=lemma,
                normalized=morpheme.normalized_form() or surface,
                reading=reading,
                pos=tuple(morpheme.part_of_speech()),
                start=start,
                end=end,
                lemma_reading=self._lemma_reading(morpheme, lemma, reading),
            ))
            cursor = end
        return tuple(result)

    def _lemma_reading(self, morpheme, lemma: str, fallback: str) -> str:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            canonical_word_id = morpheme.get_word_info().dictionary_form_word_id

        for candidate in self._dictionary.lookup(lemma):
            if (
                candidate.dictionary_id() == morpheme.dictionary_id()
                and candidate.word_id() == canonical_word_id
            ):
                return katakana_to_hiragana(candidate.reading_form() or lemma)
        return fallback


def is_eligible(token: JapaneseToken, whitelist: frozenset[str]) -> bool:
    if not token.pos or token.pos[0] in NEVER_WORDS:
        return False
    # 可き, 如く, 等, 君, the 人 of 三人: grammar and endings written in kanji
    # still need a reading and a meaning, or the reader meets a bare kanji.
    if KANJI_PATTERN.search(token.surface):
        return True
    if token.pos[0] in EXCLUDED_MAJOR_POS:
        return False
    if any(part in EXCLUDED_SUBPOS for part in token.pos[1:3]):
        return False
    if token.lemma in AUXILIARY_LEMMAS:
        return False
    if (
        len(token.surface) == 1
        and token.surface not in whitelist
        and not KANJI_PATTERN.search(token.surface)
    ):
        return False
    return bool(JAPANESE_PATTERN.search(token.surface))


def is_short_kana_surface(surface: str) -> bool:
    return _SHORT_KANA_MIN <= len(surface) <= _SHORT_KANA_MAX and _KANA_SURFACE.fullmatch(surface) is not None


def _leaves_kana_split(surface: str) -> bool:
    """Katakana, iteration marks, and 「ー」 stay as Sudachi split them.

    Daijirin lists ばった in hiragana, so a katakana バッタ is a cache miss,
    not a scrap to glue onto a neighbour or drop.
    """
    return _KATAKANA_ONLY.fullmatch(surface) is not None or any(
        mark in surface for mark in _REPAIR_SKIP_MARKS
    )


def _is_kana_scrap(token: JapaneseToken, whitelist: frozenset[str]) -> bool:
    """A scrap is a tappable short-kana token that is not its own headword.

    Auxiliaries and particles are not scraps. Daijirin de-inflects, so a
    lookup of られ or らしく would otherwise glue 教えられた and 人間らしく.
    """
    if not is_eligible(token, whitelist) or not is_short_kana_surface(token.surface):
        return False
    if _leaves_kana_split(token.surface):
        return False
    return is_daijirin_headword(token.surface) is False


def _is_filler(token: JapaneseToken) -> bool:
    return bool(token.pos) and token.pos[0] == "感動詞" and "フィラー" in token.pos[1:3]


def _has_blocked_join_pos(token: JapaneseToken) -> bool:
    if not token.pos:
        return False
    if token.pos[0] in _JOIN_BLOCKED_POS:
        return True
    return any(part in _JOIN_BLOCKED_POS for part in token.pos[1:3])


def _is_join_neighbor(token: JapaneseToken, whitelist: frozenset[str]) -> bool:
    """A join may add a particle (と, か) or another short-kana scrap.

    接続助詞 (て, ば) only finishes a conjugation, which Daijirin then
    de-inflects into a false headword such as なくって.
    """
    if token.pos and token.pos[0] == "助詞":
        if len(token.pos) > 1 and token.pos[1] == "接続助詞":
            return False
        return True
    return _is_kana_scrap(token, whitelist)


@lru_cache(maxsize=1)
def daijirin_headwords() -> dict[str, bool]:
    """Yes/no headword cache. Definitions stay out of this file: Daijirin text is copyrighted."""
    if not _HEADWORD_CACHE_PATH.is_file():
        return {}
    loaded = json.loads(_HEADWORD_CACHE_PATH.read_text(encoding="utf-8"))
    return {
        str(word): value
        for word, value in loaded.items()
        if isinstance(value, bool)
    }


def is_daijirin_headword(surface: str) -> bool | None:
    """True/false when this string was checked, None when the cache has no row for it."""
    cache = daijirin_headwords()
    if surface not in cache:
        return None
    return cache[surface]


COMPOUND_MIN_TOKENS = 2
COMPOUND_MAX_TOKENS = 4


def select_learning_spans(
    text: str,
    analyzer: SudachiAnalyzer,
    phrase_entries: Mapping[str, Mapping[str, object]],
    single_kana_whitelist: frozenset[str] = frozenset(),
    compound_entries: Mapping[str, Mapping[str, object]] | None = None,
) -> tuple[LearningSpan, ...]:
    tokens = analyzer.tokenize(text)
    boundaries = {offset for token in tokens for offset in (token.start, token.end)}
    phrase_spans = _select_phrase_spans(text, phrase_entries, boundaries)
    claimed_offsets = [(span.start, span.end) for span in phrase_spans]
    dai_spans = _select_dai_ordinal_spans(text, tokens, claimed_offsets)
    claimed_offsets.extend((span.start, span.end) for span in dai_spans)
    compound_spans = _select_compound_spans(
        text, tokens, claimed_offsets, compound_entries or {}
    )
    claimed_offsets.extend((span.start, span.end) for span in compound_spans)
    spans = [*phrase_spans, *dai_spans, *compound_spans]
    token_index = 0

    while token_index < len(tokens):
        token = tokens[token_index]
        following = tokens[token_index + 1] if token_index + 1 < len(tokens) else None
        if _is_sahen_noun(token) and following and following.lemma == "する":
            if is_eligible(token, single_kana_whitelist):
                span = LearningSpan(
                    surface=text[token.start:following.end],
                    lemma=f"{token.lemma}する",
                    reading=f"{token.reading}{following.reading}",
                    lemma_reading=f"{token.lemma_reading}{following.lemma_reading}",
                    normalized=f"{token.normalized}する",
                    pos=following.pos,
                    start=token.start,
                    end=following.end,
                )
                if not _overlaps_claimed_span(span.start, span.end, claimed_offsets):
                    spans.append(span)
            token_index += 2
            continue

        # Sudachi sometimes leaves a kana scrap (と + んと). Only a tappable
        # token is a scrap, and only a cached miss is repaired. A filler that
        # still has no headword is dropped; every other miss stays tappable.
        if _is_kana_scrap(token, single_kana_whitelist):
            repaired = _join_bad_kana_split(
                text, tokens, token_index, spans, claimed_offsets, single_kana_whitelist
            )
            if repaired is not None:
                span, next_index, absorbed = repaired
                if absorbed is not None:
                    spans = [
                        existing
                        for existing in spans
                        if (existing.start, existing.end) != absorbed
                    ]
                spans.append(span)
                claimed_offsets.append((span.start, span.end))
                token_index = next_index
                continue
            if _is_filler(token):
                token_index += 1
                continue

        if is_eligible(token, single_kana_whitelist) and not _overlaps_claimed_span(
            token.start, token.end, claimed_offsets
        ):
            spans.append(
                LearningSpan(
                    surface=token.surface,
                    lemma=token.lemma,
                    reading=token.reading,
                    lemma_reading=token.lemma_reading,
                    normalized=token.normalized,
                    pos=token.pos,
                    start=token.start,
                    end=token.end,
                )
            )
        token_index += 1

    return tuple(sorted(spans, key=lambda span: span.start))


def _select_phrase_spans(
    text: str, phrase_entries: Mapping[str, Mapping[str, object]],
    boundaries: set[int],
) -> tuple[LearningSpan, ...]:
    candidates: list[tuple[str, int, int, Mapping[str, object]]] = []
    for phrase_key, entry in phrase_entries.items():
        search_from = 0
        while (start := text.find(phrase_key, search_from)) >= 0:
            end = start + len(phrase_key)
            # A substring such as って in 救って is not an independent phrase.
            if start in boundaries and end in boundaries:
                candidates.append((phrase_key, start, end, entry))
            search_from = end

    claimed_offsets: list[tuple[int, int]] = []
    spans: list[LearningSpan] = []
    for phrase_key, start, end, entry in sorted(
        candidates, key=lambda candidate: (-len(candidate[0]), candidate[1])
    ):
        if _overlaps_claimed_span(start, end, claimed_offsets):
            continue
        surface = text[start:end]
        lemma = str(entry.get("lemma", surface))
        reading = str(entry.get("reading", surface))
        spans.append(
            LearningSpan(
                surface=surface,
                lemma=lemma,
                reading=reading,
                lemma_reading=str(entry.get("lemma_reading", reading)),
                normalized=lemma,
                pos=tuple(entry.get("pos", ("句",))),
                start=start,
                end=end,
                phrase_key=phrase_key,
            )
        )
        claimed_offsets.append((start, end))
    return tuple(spans)


def _select_dai_ordinal_spans(
    text: str,
    tokens: tuple[JapaneseToken, ...],
    claimed_offsets: list[tuple[int, int]],
) -> tuple[LearningSpan, ...]:
    spans: list[LearningSpan] = []
    token_index = 0
    while token_index + 2 < len(tokens):
        prefix = tokens[token_index]
        numeral = tokens[token_index + 1]
        counter = tokens[token_index + 2]
        if (
            prefix.surface == "第"
            and prefix.end == numeral.start
            and numeral.end == counter.start
            and len(numeral.pos) > 1
            and numeral.pos[1] == "数詞"
            and counter.surface in DAI_COUNTERS
            and not _overlaps_claimed_span(prefix.start, counter.end, claimed_offsets)
        ):
            surface = text[prefix.start:counter.end]
            reading = DAI_ORDINAL_READINGS.get(surface)
            if reading is None:
                token_index += 1
                continue
            spans.append(
                LearningSpan(
                    surface=surface,
                    lemma=surface,
                    reading=reading,
                    lemma_reading=reading,
                    normalized=surface,
                    pos=("名詞", "普通名詞", "一般"),
                    start=prefix.start,
                    end=counter.end,
                )
            )
            token_index += 3
            continue
        token_index += 1
    return tuple(spans)


def _select_compound_spans(
    text: str,
    tokens: tuple[JapaneseToken, ...],
    claimed_offsets: list[tuple[int, int]],
    compound_entries: Mapping[str, Mapping[str, object]],
) -> tuple[LearningSpan, ...]:
    spans: list[LearningSpan] = []
    token_index = 0
    while token_index < len(tokens):
        max_size = min(COMPOUND_MAX_TOKENS, len(tokens) - token_index)
        matched_size = 0
        matched_span: LearningSpan | None = None
        for size in range(max_size, COMPOUND_MIN_TOKENS - 1, -1):
            window = tokens[token_index:token_index + size]
            if not all(
                left.end == right.start for left, right in zip(window, window[1:])
            ):
                continue
            start = window[0].start
            end = window[-1].end
            surface = text[start:end]
            entry = compound_entries.get(surface)
            if entry is None or not should_keep_compound(surface):
                continue
            if _overlaps_claimed_span(start, end, claimed_offsets):
                continue
            reading = str(entry.get("reading", surface))
            matched_span = LearningSpan(
                surface=surface,
                lemma=str(entry.get("lemma", surface)),
                reading=reading,
                lemma_reading=str(entry.get("lemma_reading", reading)),
                normalized=str(entry.get("lemma", surface)),
                pos=window[-1].pos,
                start=start,
                end=end,
            )
            matched_size = size
            break
        if matched_span is None:
            token_index += 1
            continue
        spans.append(matched_span)
        token_index += matched_size
    return tuple(spans)


def _join_bad_kana_split(
    text: str,
    tokens: tuple[JapaneseToken, ...],
    index: int,
    spans: list[LearningSpan],
    claimed_offsets: list[tuple[int, int]],
    whitelist: frozenset[str],
) -> tuple[LearningSpan, int, tuple[int, int] | None] | None:
    """Join a kana scrap with a particle or another scrap when that string is a headword.

    Try token+next, then previous+token, then all three. Forward wins so that
    どっ+か becomes どっか before も+どっ is taken as the verb 戻る.
    A window that takes in an auxiliary or a suffix is grammar, not a split word.
    """
    token = tokens[index]
    previous = tokens[index - 1] if index > 0 else None
    following = tokens[index + 1] if index + 1 < len(tokens) else None
    windows: list[tuple[JapaneseToken, ...]] = []
    if following is not None and token.end == following.start:
        windows.append((token, following))
    if previous is not None and previous.end == token.start:
        windows.append((previous, token))
    if (
        previous is not None
        and following is not None
        and previous.end == token.start
        and token.end == following.start
    ):
        windows.append((previous, token, following))

    for window in windows:
        if not _window_can_join(window, token, whitelist):
            continue
        start = window[0].start
        end = window[-1].end
        if is_daijirin_headword(text[start:end]) is not True:
            continue
        absorbed = (window[0].start, window[0].end) if window[0] is not token else None
        if _join_is_blocked(start, end, spans, claimed_offsets, absorbed):
            continue
        next_index = index + len(window) - (1 if window[0] is not token else 0)
        return _span_for_window(text, window), next_index, absorbed
    return None


def _window_can_join(
    window: tuple[JapaneseToken, ...],
    anchor: JapaneseToken,
    whitelist: frozenset[str],
) -> bool:
    if any(_has_blocked_join_pos(token) or _leaves_kana_split(token.surface) for token in window):
        return False
    return all(token is anchor or _is_join_neighbor(token, whitelist) for token in window)


def _span_for_window(text: str, window: tuple[JapaneseToken, ...]) -> LearningSpan:
    start = window[0].start
    end = window[-1].end
    reading = "".join(token.reading for token in window)
    return LearningSpan(
        surface=text[start:end],
        lemma="".join(token.lemma for token in window),
        reading=reading,
        lemma_reading="".join(token.lemma_reading or token.reading for token in window),
        normalized="".join(token.normalized for token in window),
        pos=_joined_pos(window, text[start:end]),
        start=start,
        end=end,
    )


def _joined_pos(window: tuple[JapaneseToken, ...], surface: str) -> tuple[str, ...]:
    """とんと and ぱっと are adverbs even when the scrap itself is tagged 感動詞."""
    if surface.endswith("と"):
        return _JOINED_TO_ADVERB_POS
    return _content_pos(window)


def _content_pos(window: tuple[JapaneseToken, ...]) -> tuple[str, ...]:
    """Sudachi has no POS for the repaired word, so keep the first content token's."""
    for token in window:
        if token.pos and token.pos[0] not in EXCLUDED_MAJOR_POS:
            return token.pos
    return window[-1].pos


def _join_is_blocked(
    start: int,
    end: int,
    spans: list[LearningSpan],
    claimed_offsets: list[tuple[int, int]],
    absorbed: tuple[int, int] | None,
) -> bool:
    if _overlaps_claimed_span(start, end, claimed_offsets):
        return True
    return any(
        start < span.end and span.start < end and (span.start, span.end) != absorbed
        for span in spans
    )


def _is_sahen_noun(token: JapaneseToken) -> bool:
    return token.pos[:3] == ("名詞", "普通名詞", "サ変可能")


def _overlaps_claimed_span(
    start: int, end: int, claimed_offsets: list[tuple[int, int]]
) -> bool:
    return any(start < claimed_end and claimed_start < end for claimed_start, claimed_end in claimed_offsets)
