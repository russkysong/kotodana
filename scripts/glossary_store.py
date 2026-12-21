from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import replace
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from glossary_models import GlossaryEntry, LearningSpan


RECORDS_KEY = "entries"
SURFACE_OVERRIDES_KEY = "surface_overrides"
PHRASE_ENTRIES_KEY = "phrase_entries"
ENDING_ENTRIES_KEY = "ending_entries"
COMPOUND_ALLOWLIST_NAME = "jmdict_compound_allowlist.json"
JLPT_LAYER_NAME = "jlpt_ko.json"
CONTEXT_LAYER_NAME = "glossary_context_ko.json"
WORLDVIEW_LAYER_NAME = "glossary_worldview_ko.json"
OPEN_LAYER_NAME = "glossary_open_ko.json"
OCCURRENCE_OVERRIDES_KEY = "occurrence_overrides"
EXISTENCE_AUTO_LEMMA = "在る"
EXISTENCE_KANA_LEMMAS = frozenset({"ある", "有る"})
POS_KO = {
    "動詞": "동사",
    "形容詞": "형용사",
    "形状詞": "형용동사",
    "名詞": "명사",
    "副詞": "부사",
    "連体詞": "관형사",
    "接続詞": "접속사",
    "感動詞": "감탄사",
    "代名詞": "대명사",
    "接頭辞": "접두사",
    "接尾辞": "접미사",
    "助詞": "조사",
    "助動詞": "조동사",
    "補助記号": "기호",
    "記号": "기호",
}


KATAKANA_LETTER = re.compile(r"[\u30a1-\u30fa]")
HIRAGANA_ONLY = re.compile(r"[\u3041-\u309f]+")
# Sudachi's normalized forms for function words; nobody spells these in kanji.
KANJI_FOR_GRAMMAR = {"為る", "居る", "有る", "成る", "出来る"}
VOWEL_ROWS = {
    "a": "あかさたなはまやらわがざだばぱぁゃゎ",
    "i": "いきしちにひみりぎじぢびぴぃ",
    "u": "うくすつぬふむゆるぐずづぶぷぅゅ",
    "e": "えけせてねへめれげぜでべぺぇ",
    "o": "おこそとのほもよろをごぞどぼぽぉょ",
}
LONG_VOWEL_SPELLINGS = {"a": "あ", "i": "い", "u": "う", "e": "いえ", "o": "うお"}


def is_katakana_spelling(span: LearningSpan) -> bool:
    """A word that starts in katakana and has no kanji: either a loanword or a native word spelled for effect."""
    from japanese_analyzer import KANJI_PATTERN
    surface = normalized_word(span.surface)
    return (
        bool(surface)
        and bool(KATAKANA_LETTER.match(surface))
        and not KANJI_PATTERN.search(surface)
        and "固有名詞" not in span.pos
    )


def long_vowel_readings(kana: str) -> list[str]:
    """Hiragana spellings of a katakana word: キンチョー → きんちょう, きんちょお."""
    from japanese_analyzer import katakana_to_hiragana
    readings = [""]
    for char in katakana_to_hiragana(kana):
        if char != "ー":
            readings = [reading + char for reading in readings]
            continue
        vowel = next((name for name, row in VOWEL_ROWS.items() if readings[0][-1:] in row), "")
        spellings = LONG_VOWEL_SPELLINGS.get(vowel, "ー")
        readings = [reading + spelling for reading in readings for spelling in spellings][:8]
    return readings


def pos_label_ko(pos_ko: str) -> str:
    """Korean label for every part; leftovers such as 接頭辞 come from older layers."""
    return " ".join(POS_KO.get(part, part) for part in pos_ko.split())


def normalized_word(value: str) -> str:
    return unicodedata.normalize("NFKC", value).strip()


def known_word_key(lemma: str, canonical_reading: str) -> str:
    """Return the persistent identity for a lemma and its dictionary reading."""
    return f"{normalized_word(lemma)}\u241f{normalized_word(canonical_reading)}"


def _span_identities(span: LearningSpan, canonical_reading: str) -> list[str]:
    identities = [known_word_key(span.lemma, canonical_reading)]
    normalized = normalized_word(span.normalized or "")
    lemma = normalized_word(span.lemma)
    if normalized and normalized != lemma:
        alt = known_word_key(normalized, canonical_reading)
        if alt not in identities:
            identities.append(alt)
    if lemma in EXISTENCE_KANA_LEMMAS or normalized in EXISTENCE_KANA_LEMMAS:
        alt = known_word_key(EXISTENCE_AUTO_LEMMA, canonical_reading)
        if alt not in identities:
            identities.append(alt)
    if span.pos and span.pos[0] == "動詞" and lemma.endswith("する") and canonical_reading.endswith("する"):
        for form in (lemma, normalized):
            if form.endswith("する"):
                identities.append(known_word_key(form[:-2], canonical_reading[:-2]))
    return identities


def occurrence_key(
    chapter_key: str,
    paragraph_id: str,
    surface: str,
    lemma: str,
    index: int,
) -> str:
    """Return the persistent identity for one learning span inside a paragraph."""
    return "\u241f".join((chapter_key, paragraph_id, surface, lemma, str(index)))


class GlossaryStore:
    # Per-work extras a work's builder may set (build_wagahai does):
    # name_notes: surface → (Korean note, kind) for the name list,
    # curated_names: drop the analyzer's own proper-noun guesses,
    # old_spellings: {"exact": {...}, "prefix": {...}} Korean notes.
    # book_glosses: {"words", "sentences", "lemmas", "phrases"} checked against that book's text.
    name_notes: dict[str, tuple[str, str]] = {}
    curated_names: bool = False
    old_spellings: dict = {}
    book_glosses: dict = {}

    def __init__(
        self,
        verified: Mapping[str, Any],
        automatic: Mapping[str, Any],
        compound_entries: Mapping[str, Mapping[str, Any]] | None = None,
        jlpt: Mapping[str, Any] | None = None,
        context: Mapping[str, Any] | None = None,
        worldview: Mapping[str, Any] | None = None,
        open_layer: Mapping[str, Any] | None = None,
    ):
        self._verified_by_key, self._verified_by_surface, verified_phrases = (
            _load_verified(verified)
        )
        worldview_entries, worldview_surfaces, worldview_phrases = _load_verified(
            worldview or {}
        )
        self._verified_by_key = {**worldview_entries, **self._verified_by_key}
        # 君 as くん, 本 as a counter, 等 as ら: an ending shares its dictionary form with
        # a full word (きみ, 책, 등급), so it is found by what is written and how it is read.
        self._endings = _load_records(verified.get(ENDING_ENTRIES_KEY, {}), expected_status="verified")
        self._verified_by_surface = {
            **worldview_surfaces,
            **self._verified_by_surface,
        }
        self._automatic_by_key = _load_records(automatic, expected_status="auto")
        # Kana spellings are aliases only when the dictionary has one identity
        # for that reading. Homophones must not silently borrow another sense.
        all_records = {**self._automatic_by_key, **self._verified_by_key}
        jlpt_entries, jlpt_phrases = _load_jlpt(jlpt or {})
        self._jlpt_by_key = jlpt_entries
        all_records.update(jlpt_entries)
        grouped_readings: dict[str, dict[str, GlossaryEntry]] = {}
        for entry in all_records.values():
            if entry.source == "worldview":
                continue
            grouped_readings.setdefault(entry.reading, {})[entry.lemma] = entry
        self._unique_readings = {
            reading: next(iter(entries.values()))
            for reading, entries in grouped_readings.items() if len(entries) == 1
        }
        from japanese_analyzer import KANJI_PATTERN
        kanji_readings = {
            reading: [entry for lemma, entry in entries.items() if KANJI_PATTERN.search(lemma)]
            for reading, entries in grouped_readings.items()
        }
        self._kanji_by_reading = {
            reading: entries[0] for reading, entries in kanji_readings.items() if len(entries) == 1
        }
        self._jlpt_by_unique_lemma = _unique_lemma_index(jlpt_entries)
        context_entries, context_overrides = _load_context(context or {})
        self._context_by_key = context_entries
        self._context_by_occurrence = context_overrides
        self._context_by_unique_lemma = _unique_lemma_index(context_entries)
        self._open_by_key = _load_records(open_layer or {}, expected_status="auto")
        self.phrase_entries = {**jlpt_phrases, **worldview_phrases, **verified_phrases}
        self.compound_entries = {
            str(surface): dict(record)
            for surface, record in (compound_entries or {}).items()
        }

    @classmethod
    def from_files(cls, verified_path: Path, automatic_path: Path, work_id: str | None = None) -> GlossaryStore:
        compound_path = verified_path.with_name(COMPOUND_ALLOWLIST_NAME)
        compound_entries = (
            json.loads(compound_path.read_text(encoding="utf-8"))
            if compound_path.exists()
            else {}
        )
        if not isinstance(compound_entries, Mapping):
            raise ValueError("compound allowlist must be an object")
        jlpt_path = verified_path.with_name(JLPT_LAYER_NAME)
        jlpt_payload: Mapping[str, Any] = {}
        if jlpt_path.exists():
            loaded = json.loads(jlpt_path.read_text(encoding="utf-8"))
            if not isinstance(loaded, Mapping):
                raise ValueError("jlpt glossary data must be an object")
            jlpt_payload = loaded
        context_path = verified_path.with_name(CONTEXT_LAYER_NAME)
        context_payload: Mapping[str, Any] = {}
        if context_path.exists():
            loaded_context = json.loads(context_path.read_text(encoding="utf-8"))
            if not isinstance(loaded_context, Mapping):
                raise ValueError("context glossary data must be an object")
            context_payload = loaded_context
        worldview_path = verified_path.with_name(WORLDVIEW_LAYER_NAME)
        worldview_payload: Mapping[str, Any] = {}
        if worldview_path.exists():
            loaded_worldview = json.loads(worldview_path.read_text(encoding="utf-8"))
            if not isinstance(loaded_worldview, Mapping):
                raise ValueError("worldview glossary data must be an object")
            worldview_payload = loaded_worldview
            if work_id:
                worldview_payload = {
                    section: {
                        key: record for key, record in loaded_worldview.get(section, {}).items()
                        if work_id in record.get("works", [work_id])
                    }
                    for section in (RECORDS_KEY, SURFACE_OVERRIDES_KEY, PHRASE_ENTRIES_KEY)
                }
        return cls(
            json.loads(verified_path.read_text(encoding="utf-8")),
            json.loads(automatic_path.read_text(encoding="utf-8")) if automatic_path.exists() else {},
            compound_entries,
            jlpt_payload,
            context_payload,
            worldview_payload,
            _open_entries(verified_path),
        )

    def resolve(
        self, span: LearningSpan, occurrence_key: str | None = None
    ) -> GlossaryEntry:
        entry = self._resolve(span, occurrence_key)
        if not is_katakana_spelling(span):
            return entry
        from japanese_analyzer import KANJI_PATTERN
        if KANJI_PATTERN.search(entry.lemma) or HIRAGANA_ONLY.fullmatch(entry.lemma):
            return replace(entry, kana_spelling_of=entry.lemma)
        normalized = normalized_word(span.normalized or "")
        if entry.status != "lookup":
            if KANJI_PATTERN.search(normalized) and normalized not in KANJI_FOR_GRAMMAR:
                return replace(entry, kana_spelling_of=normalized)
            return entry
        lemma = normalized_word(span.lemma)
        suru = bool(span.pos) and span.pos[0] == "動詞" and lemma.endswith("する")
        stem = lemma[:-2] if suru else lemma
        expected_pos = "명사" if suru else POS_KO.get(span.pos[0], "") if span.pos else ""
        for reading in long_vowel_readings(stem):
            found = self._kanji_by_reading.get(reading)
            if found and expected_pos and expected_pos in found.pos_ko:
                return replace(found, kana_spelling_of=found.lemma)
        return entry

    def _potential_base(self, span: LearningSpan, canonical_reading: str) -> GlossaryEntry | None:
        if not span.pos or span.pos[0] != "動詞":
            return None
        for lemma, reading in _potential_bases(normalized_word(span.lemma), canonical_reading):
            identity = known_word_key(lemma, reading)
            for layer in (self._verified_by_key, self._jlpt_by_key, self._automatic_by_key, self._open_by_key):
                if entry := layer.get(identity):
                    return entry
        return None

    def _resolve(
        self, span: LearningSpan, occurrence_key: str | None = None
    ) -> GlossaryEntry:
        if entry := self._verified_by_surface.get(span.surface):
            return entry
        if span.pos[:1] == ("接尾辞",) and (
            entry := self._endings.get(known_word_key(span.surface, span.reading))
        ):
            return entry

        canonical_reading = span.lemma_reading or span.reading
        identities = _span_identities(span, canonical_reading)
        for identity in identities:
            if entry := self._verified_by_key.get(identity):
                return entry
        if occurrence_key and (
            entry := self._context_by_occurrence.get(occurrence_key)
        ):
            return entry
        for identity in identities:
            if entry := self._context_by_key.get(identity):
                return entry
        if entry := self._context_by_unique_lemma.get(normalized_word(span.lemma)):
            return entry
        for identity in identities:
            if entry := self._jlpt_by_key.get(identity):
                return entry
        if entry := self._jlpt_by_unique_lemma.get(normalized_word(span.lemma)):
            return entry
        for identity in identities:
            if entry := self._automatic_by_key.get(identity):
                return entry

        from japanese_analyzer import KANJI_PATTERN, katakana_to_hiragana
        if not KANJI_PATTERN.search(span.lemma) and "固有名詞" not in span.pos:
            kana = katakana_to_hiragana(normalized_word(span.lemma))
            if kana == canonical_reading and (entry := self._unique_readings.get(kana)):
                expected_pos = POS_KO.get(span.pos[0], "") if span.pos else ""
                if expected_pos and expected_pos in entry.pos_ko:
                    return entry
        for identity in identities:
            if entry := self._open_by_key.get(identity):
                return entry

        if base := self._potential_base(span, canonical_reading):
            return base

        pos = span.pos[0] if span.pos else ""
        return GlossaryEntry(
            lemma=span.lemma,
            reading=canonical_reading,
            pos_ko=POS_KO.get(pos, pos),
            meanings_ko=(),
            status="lookup",
            source="dictionary-lookup",
            source_id=None,
        )


POTENTIAL_TO_BASE = dict(zip("えけげせてねべめれ", "うくぐすつぬぶむる"))


def _potential_bases(lemma: str, reading: str) -> list[tuple[str, str]]:
    """殺せる → 殺す: a godan verb's potential form ends in e-row + る."""
    if not (lemma.endswith("る") and reading.endswith("る") and len(lemma) > 2):
        return []
    tail = lemma[-2]
    if tail not in POTENTIAL_TO_BASE or reading[-2] != tail:
        return []
    return [(lemma[:-2] + POTENTIAL_TO_BASE[tail], reading[:-2] + POTENTIAL_TO_BASE[tail])]


def _open_entries(verified_path: Path) -> Mapping[str, Any]:
    """Korean glosses translated from Japanese Wiktionary, with JMdict as backup."""
    path = verified_path.parents[1] / "data" / OPEN_LAYER_NAME
    if not path.is_file():
        return {}
    loaded = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, Mapping):
        raise ValueError("open glossary data must be an object")
    entries = loaded.get(RECORDS_KEY, {})
    if not isinstance(entries, Mapping):
        raise ValueError("open glossary entries must be an object")
    return entries


def _load_verified(
    payload: Mapping[str, Any],
) -> tuple[dict[str, GlossaryEntry], dict[str, GlossaryEntry], dict[str, dict[str, Any]]]:
    entries_payload = payload.get(RECORDS_KEY, payload)
    if not isinstance(entries_payload, Mapping):
        raise ValueError("verified glossary entries must be an object")
    surface_payload = payload.get(SURFACE_OVERRIDES_KEY, {})
    phrase_payload = payload.get(PHRASE_ENTRIES_KEY, {})
    if not isinstance(surface_payload, Mapping) or not isinstance(phrase_payload, Mapping):
        raise ValueError("verified glossary metadata must be objects")
    return (
        _load_records(entries_payload, expected_status="verified"),
        _load_records(surface_payload, expected_status="verified"),
        {str(surface): dict(record) for surface, record in phrase_payload.items()},
    )


def _load_records(
    payload: Mapping[str, Any], expected_status: str
) -> dict[str, GlossaryEntry]:
    if not isinstance(payload, Mapping):
        raise ValueError("glossary records must be an object")
    records: dict[str, GlossaryEntry] = {}
    for identity, record in payload.items():
        entry = _entry_from_record(record)
        if entry.status != expected_status:
            raise ValueError(
                f"{expected_status} glossary layer cannot contain {entry.status} record: {identity}"
            )
        records[str(identity)] = entry
    return records


def _entry_from_record(record: Any) -> GlossaryEntry:
    if not isinstance(record, Mapping):
        raise ValueError("glossary record must be an object")
    meanings = record.get("meanings_ko", ())
    if isinstance(meanings, str) or not isinstance(meanings, (list, tuple)):
        raise ValueError("meanings_ko must be an array")
    source_id = record.get("source_id")
    if source_id in (None, ""):
        jmdict_seq = record.get("jmdict_seq")
        source_id = None if jmdict_seq in (None, "") else str(jmdict_seq)
    else:
        source_id = str(source_id)
    return GlossaryEntry(
        lemma=str(record["lemma"]),
        reading=str(record["reading"]),
        pos_ko=pos_label_ko(str(record.get("pos_ko", ""))),
        meanings_ko=tuple(str(meaning) for meaning in meanings),
        status=record["status"],
        source=str(record["source"]),
        source_id=source_id,
        jlpt_level=_optional_level(record.get("jlpt_level")),
    )


def _load_jlpt(
    payload: Mapping[str, Any],
) -> tuple[dict[str, GlossaryEntry], dict[str, dict[str, Any]]]:
    entries_payload = payload.get(RECORDS_KEY, {})
    phrase_payload = payload.get(PHRASE_ENTRIES_KEY, {})
    if not isinstance(entries_payload, Mapping) or not isinstance(phrase_payload, Mapping):
        raise ValueError("jlpt glossary metadata must be objects")
    return (
        _load_records(entries_payload, expected_status="jlpt"),
        {str(surface): dict(record) for surface, record in phrase_payload.items()},
    )


def _load_context(
    payload: Mapping[str, Any],
) -> tuple[dict[str, GlossaryEntry], dict[str, GlossaryEntry]]:
    entries_payload = payload.get(RECORDS_KEY, {})
    overrides_payload = payload.get(OCCURRENCE_OVERRIDES_KEY, {})
    if not isinstance(entries_payload, Mapping) or not isinstance(
        overrides_payload, Mapping
    ):
        raise ValueError("context glossary metadata must be objects")
    return (
        _load_records(entries_payload, expected_status="jlpt"),
        _load_records(overrides_payload, expected_status="jlpt"),
    )


def _unique_lemma_index(
    records: Mapping[str, GlossaryEntry],
) -> dict[str, GlossaryEntry]:
    grouped: dict[str, list[GlossaryEntry]] = {}
    for entry in records.values():
        grouped.setdefault(normalized_word(entry.lemma), []).append(entry)
    return {
        lemma: entries[0]
        for lemma, entries in grouped.items()
        if len(entries) == 1
    }


def _optional_level(value: Any) -> str | None:
    if value in (None, ""):
        return None
    return str(value)
