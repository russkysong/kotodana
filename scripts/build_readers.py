from __future__ import annotations

import html
import json
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString

from book_layer import join_noted_runs, phrase_entries_for, split_noted_runs
from glossary_models import GlossaryEntry, LearningSpan
from vocal_sounds import is_vocal_sound
from counter_readings import apply_counter_readings
from kana_neighbor import neighbor_match, promoted_spans
from reading_overrides import (
    SOURCE_RUBY_CLOSE,
    SOURCE_RUBY_OPEN,
    SOURCE_RUBY_SEPARATOR,
    apply_reading_overrides,
    apply_source_readings,
    split_source_ruby,
)
from glossary_store import GlossaryStore, known_word_key, normalized_word
from japanese_analyzer import (
    JAPANESE_PATTERN,
    KANJI_PATTERN,
    SudachiAnalyzer,
    is_eligible,
    select_learning_spans,
    katakana_to_hiragana,
)
from character_names import (
    character_name_spans,
    default_character_names,
)


# Work id of a chapter built on its own; a "reader" group in character_names.json supplies its names.
DEFAULT_WORK_ID = "reader"
FILTERED_FRAGMENT_EXAMPLE_LIMIT = 20
NOVEL_BODY_TEXT_SELECTOR = ".p-novel__body .p-novel__text"
EASY_JLPT_LEVELS = frozenset({"N5", "N4"})
OBVIOUS_LEMMAS = frozenset({
    "ある",
    "有る",
    "在る",
    "そう",
    "よう",
    "あの",
    "あれ",
    "ああ",
    "いつ",
    "いや",
    "これ", "それ", "あれ", "どれ", "ここ", "そこ", "あそこ", "どこ",
    "この", "その", "どの", "こう", "どう", "こんな", "そんな", "あんな", "どんな",
    "わたし", "わたくし", "あたし", "ぼく", "おれ", "おまえ", "あなた", "あんた",
    "あたくし", "わし", "わたしたち", "おれたち", "ぼくら", "だれ",
    "はい", "いいえ", "うん", "ううん", "ええ", "ええと", "えっと", "あのう",
    "ああ", "おお", "あら", "おや", "ほら", "ねえ", "ねー", "はあ", "はぁ",
    "うぅ", "あー", "あっ", "うっ", "えっ", "おっ", "ふっ", "ふう", "ふぅ",
    "です", "ます", "だ", "じゃ", "じゃあ", "けど", "けれど", "けれども",
    "でも", "だから", "そして", "それで", "それでは", "では", "それじゃ",
    "って", "という", "ている", "てる", "である", "んです", "のです",
    "ありがとう", "ありがとうございます", "こんにちは", "こんばんは", "おはよう",
    "さようなら", "さよなら", "ごめん", "ごめんなさい", "すみません",
    "こと", "もの", "ため", "ところ", "とこ", "わけ", "はず", "まま",
    "する", "なる", "いる", "くる", "いく", "みる", "できる", "ない", "いい",
    "なに", "なん", "なぜ",
    # Kana homophones with no single gloss. Kanji spellings stay marked.
    "つく", "つける", "かん", "つる", "しょう",
})
FILLER_SMALL_KANA = str.maketrans("ぁぃぅぇぉ", "あいうえお")


@dataclass(frozen=True)
class Paragraph:
    paragraph_id: str | None
    inner_html: str
    text: str


@dataclass(frozen=True)
class Chapter:
    title: str
    source_url: str
    paragraphs: tuple[Paragraph, ...]


@dataclass
class CoverageReport:
    status_occurrences: Counter[str] = field(default_factory=Counter)
    status_identities: dict[str, set[str]] = field(
        default_factory=lambda: {
            "verified": set(),
            "auto": set(),
            "lookup": set(),
            "jlpt": set(),
        }
    )
    chapter_occurrences: dict[str, Counter[str]] = field(default_factory=dict)
    chapter_identities: dict[str, dict[str, set[str]]] = field(default_factory=dict)
    unresolved: dict[str, dict] = field(default_factory=dict)
    proper_name_occurrences: int = 0
    proper_name_identities: set[str] = field(default_factory=set)
    oov_occurrences: int = 0
    oov_identities: set[str] = field(default_factory=set)
    filtered_fragment_occurrences: int = 0
    filtered_fragment_counts: Counter[str] = field(default_factory=Counter)
    filtered_fragment_details: dict[str, tuple[str, str]] = field(default_factory=dict)

    def add(
        self,
        entry: GlossaryEntry,
        chapter_key: str,
        span: LearningSpan | None = None,
    ) -> None:
        identity = known_word_key(entry.lemma, entry.reading)
        self.status_occurrences[entry.status] += 1
        self.status_identities[entry.status].add(identity)

        chapter_counts = self.chapter_occurrences.setdefault(chapter_key, Counter())
        chapter_counts[entry.status] += 1
        chapter_sets = self.chapter_identities.setdefault(
            chapter_key,
            {"verified": set(), "auto": set(), "lookup": set(), "jlpt": set()},
        )
        chapter_sets[entry.status].add(identity)

        if entry.status != "lookup":
            return

        is_proper_name = span is not None and "固有名詞" in span.pos
        if is_proper_name:
            self.proper_name_occurrences += 1
            self.proper_name_identities.add(identity)
        else:
            self.oov_occurrences += 1
            self.oov_identities.add(identity)

        unresolved = self.unresolved.setdefault(
            identity,
            {
                "identity": identity,
                "lemma": entry.lemma,
                "reading": entry.reading,
                "status": "lookup",
                "occurrences": 0,
                "chapters": Counter(),
                "proper_name": is_proper_name,
                "oov": not is_proper_name,
            },
        )
        unresolved["occurrences"] += 1
        unresolved["chapters"][chapter_key] += 1

    def add_filtered_fragments(
        self,
        text: str,
        analyzer: SudachiAnalyzer,
        selected_spans: tuple[LearningSpan, ...],
    ) -> None:
        claimed_offsets = [(span.start, span.end) for span in selected_spans]
        for token in analyzer.tokenize(text):
            if any(
                token.start < claimed_end and claimed_start < token.end
                for claimed_start, claimed_end in claimed_offsets
            ):
                continue
            if (
                not JAPANESE_PATTERN.search(token.surface)
                or is_eligible(token, frozenset())
            ):
                continue
            identity = known_word_key(
                token.lemma,
                token.lemma_reading or token.reading,
            )
            self.filtered_fragment_occurrences += 1
            self.filtered_fragment_counts[identity] += 1
            self.filtered_fragment_details.setdefault(
                identity,
                (token.surface, token.lemma),
            )

    def to_dict(self) -> dict:
        eligible_identities = set().union(*self.status_identities.values())
        eligible_occurrences = sum(self.status_occurrences.values())
        korean_meaning_occurrences = (
            self.status_occurrences["verified"]
            + self.status_occurrences["auto"]
            + self.status_occurrences["jlpt"]
        )
        chapters = {}
        for chapter_key, counts in self.chapter_occurrences.items():
            identity_sets = self.chapter_identities[chapter_key]
            chapters[chapter_key] = {
                "eligible_occurrences": sum(counts.values()),
                "eligible_identities": len(set().union(*identity_sets.values())),
                "verified_occurrences": counts["verified"],
                "verified_identities": len(identity_sets["verified"]),
                "auto_occurrences": counts["auto"],
                "auto_identities": len(identity_sets["auto"]),
                "jlpt_occurrences": counts["jlpt"],
                "jlpt_identities": len(identity_sets["jlpt"]),
                "lookup_occurrences": counts["lookup"],
                "lookup_identities": len(identity_sets["lookup"]),
            }

        unresolved = []
        for item in self.unresolved.values():
            unresolved.append({
                **{key: value for key, value in item.items() if key != "chapters"},
                "chapters": dict(sorted(item["chapters"].items())),
            })
        unresolved.sort(
            key=lambda item: (-item["occurrences"], item["identity"])
        )

        filtered_examples = []
        for identity, occurrences in self.filtered_fragment_counts.most_common(
            FILTERED_FRAGMENT_EXAMPLE_LIMIT
        ):
            surface, lemma = self.filtered_fragment_details[identity]
            filtered_examples.append({
                "identity": identity,
                "surface": surface,
                "lemma": lemma,
                "occurrences": occurrences,
            })

        return {
            "eligible_occurrences": eligible_occurrences,
            "eligible_identities": len(eligible_identities),
            "verified_occurrences": self.status_occurrences["verified"],
            "verified_identities": len(self.status_identities["verified"]),
            "auto_occurrences": self.status_occurrences["auto"],
            "auto_identities": len(self.status_identities["auto"]),
            "jlpt_occurrences": self.status_occurrences["jlpt"],
            "jlpt_identities": len(self.status_identities["jlpt"]),
            "lookup_occurrences": self.status_occurrences["lookup"],
            "lookup_identities": len(self.status_identities["lookup"]),
            "korean_meaning_occurrences": korean_meaning_occurrences,
            "korean_coverage_percentage": round(
                100 * korean_meaning_occurrences / eligible_occurrences,
                2,
            ) if eligible_occurrences else 0.0,
            "proper_name_occurrences": self.proper_name_occurrences,
            "proper_name_identities": len(self.proper_name_identities),
            "oov_occurrences": self.oov_occurrences,
            "oov_identities": len(self.oov_identities),
            "filtered_fragment_occurrences": self.filtered_fragment_occurrences,
            "filtered_fragment_identities": len(self.filtered_fragment_counts),
            "filtered_fragment_examples": filtered_examples,
            "chapters": dict(sorted(chapters.items())),
            "unresolved": unresolved,
        }


def novel_body_paragraph_elements(soup: BeautifulSoup):
    return [
        paragraph
        for body in soup.select(NOVEL_BODY_TEXT_SELECTOR)
        for paragraph in body.find_all("p", recursive=False)
    ]


def extract_chapter(path: Path) -> Chapter:
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    title = soup.select_one(".p-novel__title")
    canonical = soup.select_one('meta[property="og:url"]')
    source_paragraphs = novel_body_paragraph_elements(soup)
    if title is None or canonical is None or not source_paragraphs:
        raise ValueError(f"Could not find novel title, source URL, or body in {path}")

    paragraphs = tuple(
        Paragraph(
            paragraph_id=paragraph.get("id"),
            inner_html=paragraph.decode_contents(),
            text=paragraph.get_text(),
        )
        for paragraph in source_paragraphs
    )
    return Chapter(
        title=title.get_text(strip=True),
        source_url=canonical["content"],
        paragraphs=paragraphs,
    )


def literal_hanja_reading(word: str) -> str:
    """Korean reading of the word's kanji (土産 → 토산), or "" without the table."""
    try:
        from hanja_ko import hanja_reading
        return hanja_reading(word)
    except (ImportError, FileNotFoundError):
        return ""


def study_word_html(
    span: LearningSpan, entry: GlossaryEntry, category: str = "study", old_note: str = "",
) -> str:
    attributes = {
        "class": "study-word" if category == "study" else (
            "reference-word character-name" if category == "name" else "reference-word"
        ),
        "data-category": category,
        "tabindex": "0",
        "data-word": span.surface,
        "data-lemma": entry.lemma,
        "data-key": known_word_key(entry.lemma, entry.reading),
        "data-reading": span.reading,
        "data-pos": entry.pos_ko,
        "data-status": entry.status,
        "data-source": entry.source,
        "data-source-id": entry.source_id or "",
        "data-meanings-ko": json.dumps(
            entry.meanings_ko,
            ensure_ascii=False,
            separators=(",", ":"),
        ),
    }
    if entry.jlpt_level:
        attributes["data-jlpt"] = entry.jlpt_level
    if hanja := literal_hanja_reading(entry.lemma):
        attributes["data-hanja-ko"] = hanja
    if old_note:
        attributes["data-old-ko"] = old_note
    if entry.kana_spelling_of:
        attributes["data-kana-for"] = entry.kana_spelling_of
    serialized = " ".join(
        f'{name}="{html.escape(value, quote=True)}"'
        for name, value in attributes.items()
    )
    escaped_surface = html.escape(span.surface)
    if KANJI_PATTERN.search(span.surface):
        content = (
            f"<ruby>{escaped_surface}<rt>{html.escape(span.reading)}</rt></ruby>"
        )
    else:
        content = escaped_surface
    return f"<span {serialized}>{content}</span>"


def old_spelling_note(surface: str, old_spellings: dict) -> str:
    """Korean note for an old spelling (這入っ, 容子 …), or ""."""
    if note := old_spellings.get("exact", {}).get(surface):
        return note
    return next(
        (note for prefix, note in old_spellings.get("prefix", {}).items() if surface.startswith(prefix)),
        "",
    )


BOOK_GLOSS_SOURCE = "book-review"


def load_book_glosses(work_id: str) -> dict:
    """Meanings and readings checked against one book's own sentences."""
    path = Path(__file__).with_name("book_glosses_ko.json")
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get(work_id, {})


def book_gloss(
    book_glosses: dict, chapter_key: str, paragraph_id: str, surface: str, lemma: str = "",
) -> dict | None:
    """The note for this word in this sentence, else for the word, the phrase or any form of it in the book."""
    in_sentence = book_glosses.get("sentences", {}).get(f"{chapter_key}:{paragraph_id}", {})
    return (
        in_sentence.get(surface)
        or book_glosses.get("words", {}).get(surface)
        or book_glosses.get("phrases", {}).get(surface)
        or book_glosses.get("lemmas", {}).get(lemma)
    )


def load_old_spellings(work_id: str) -> dict:
    """The notes every book shares, plus the ones written for this book."""
    path = Path(__file__).with_name("old_spellings_ko.json")
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    shared, own = payload.get("shared", {}), payload.get(work_id, {})
    return {
        "exact": {**shared.get("exact", {}), **own.get("exact", {})},
        "prefix": {**shared.get("prefix", {}), **own.get("prefix", {})},
        "keep_level": [*shared.get("keep_level", ()), *own.get("keep_level", ())],
    }


def is_obvious_study_entry(span: LearningSpan, entry: GlossaryEntry) -> bool:
    # Kanji remain available for the reader's explicit "already know" action.
    if KANJI_PATTERN.search(span.surface):
        return False
    if entry.jlpt_level in EASY_JLPT_LEVELS:
        return True
    lemmas = {
        katakana_to_hiragana(normalized_word(span.surface)).translate(FILLER_SMALL_KANA),
        katakana_to_hiragana(normalized_word(span.lemma)).translate(FILLER_SMALL_KANA),
        katakana_to_hiragana(normalized_word(entry.lemma)).translate(FILLER_SMALL_KANA),
    }
    return bool(lemmas & OBVIOUS_LEMMAS)


def printed_reading(
    text: str, span: LearningSpan, tokens: tuple, source_readings: list[tuple[int, int, str]],
) -> str:
    """The span's reading with the furigana the author printed on any part of it put in."""
    inside = [source for source in source_readings if span.start <= source[0] and source[1] <= span.end]
    printed = apply_source_readings(text, [span], tokens, inside)
    whole = len(printed) == 1 and (printed[0].start, printed[0].end) == (span.start, span.end)
    return printed[0].reading if whole else span.reading


def left_over_spans(
    before: list[LearningSpan], after: list[LearningSpan], text: str, cut,
) -> list[LearningSpan]:
    """The kanji of a word that printed furigana cut short, read on their own.

    大分骨 comes out of the analyzer as 大 + 分骨; the book marks 大分《だいぶ》, which leaves 骨.
    """
    found: list[LearningSpan] = []
    for span in before:
        position = span.start
        covered = [(other.start, other.end) for other in after if other.start < span.end and span.start < other.end]
        for start, end in (*covered, (span.end, span.end)):
            piece = text[position:start]
            if KANJI_PATTERN.search(piece):
                found.extend(
                    replace(part, start=part.start + position, end=part.end + position) for part in cut(piece)
                )
            position = max(position, end)
    return found


def annotate_text(
    text: str,
    analyzer: SudachiAnalyzer,
    store: GlossaryStore,
    coverage: CoverageReport,
    chapter_key: str,
    names: dict[str, str] | None = None,
    paragraph_id: str = "",
    keep_source_ruby: bool = False,
) -> str:
    names = default_character_names(DEFAULT_WORK_ID) if names is None else names
    source_readings: list[tuple[int, int, str]] = []
    if keep_source_ruby:
        text, source_readings = split_source_ruby(text)
    pieces: list[str] = []
    cursor = 0
    tokens = analyzer.tokenize(text)
    boundaries = {0, len(text)}
    for token in tokens:
        boundaries.add(token.start)
        boundaries.add(token.end)
    name_hits = character_name_spans(text, names, boundaries)
    selected_spans = select_learning_spans(
        text, analyzer, phrase_entries_for(store), compound_entries=store.compound_entries,
    )
    # Prefer the complete story term (a kingdom's full name) over a shorter name within it.
    name_hits = [
        hit for hit in name_hits
        if not any(
            span.start <= hit[0] and span.end >= hit[1]
            and span.end - span.start > hit[1] - hit[0]
            and store.resolve(span).source == "worldview"
            for span in selected_spans
        )
    ]
    claimed = [(start, end) for start, end, _, _ in name_hits]
    spans = [
        span
        for span in selected_spans
        if not any(
            span.start < claimed_end and claimed_start < span.end
            for claimed_start, claimed_end in claimed
        )
    ]
    spans.extend(promoted_spans(text, tokens, [(span.start, span.end) for span in spans]))
    sentence_notes = store.book_glosses.get("sentences", {}).get(f"{chapter_key}:{paragraph_id}", {})

    def cut(piece: str) -> tuple[LearningSpan, ...]:
        return select_learning_spans(
            piece, analyzer, phrase_entries_for(store), compound_entries=store.compound_entries,
        )

    for notes in (store.book_glosses.get("words", {}), sentence_notes):
        if any("split" in note for note in notes.values()):
            spans = split_noted_runs(text, spans, tokens, notes, cut, claimed)
    joined: list[tuple[int, int]] = []
    if sentence_notes:
        before = {(span.start, span.end) for span in spans}
        spans = join_noted_runs(text, spans, tokens, sentence_notes, claimed)
        joined = [(span.start, span.end) for span in spans if (span.start, span.end) not in before]
    spans = apply_reading_overrides(text, spans, tokens, [*claimed, *joined])
    spans = apply_counter_readings(text, spans)
    if source_readings:
        whole = spans
        spans = apply_source_readings(text, whole, tokens, source_readings, claimed)
        spans = sorted((*spans, *left_over_spans(whole, spans, text, cut)), key=lambda span: span.start)
    name_placeholders = tuple(
        LearningSpan(
            surface=surface,
            lemma=surface,
            reading=reading,
            pos=("名詞", "固有名詞", "人名"),
            start=start,
            end=end,
        )
        for start, end, surface, reading in name_hits
    )
    name_hits = [
        (span.start, span.end, span.surface, printed_reading(text, span, tokens, source_readings))
        for span in name_placeholders
    ]
    coverage.add_filtered_fragments(text, analyzer, (*spans, *name_placeholders))
    events: list[tuple[int, str, object]] = []
    for start, end, surface, reading in name_hits:
        events.append((start, "name", (end, surface, reading)))
    for span in spans:
        events.append((span.start, "word", span))
    events.sort(key=lambda item: item[0])
    for start, kind, payload in events:
        pieces.append(html.escape(text[cursor:start]))
        if kind == "name":
            end, surface, reading = payload
            # (Korean note, kind) for works whose name list carries them; else a bare name.
            note_ko, kind = store.name_notes.get(surface, ("", "고유명사"))
            pieces.append(study_word_html(
                LearningSpan(surface, surface, reading, ("名詞", "固有名詞"), start, end),
                GlossaryEntry(
                    surface, reading, kind, (note_ko,) if note_ko else (),
                    "verified" if note_ko else "lookup", "character-name", None,
                ),
                "name",
            ))
            cursor = end
            continue
        span = payload
        if "※" in span.surface and not book_gloss(
            store.book_glosses, chapter_key, paragraph_id, span.surface, span.lemma,
        ):
            # ※ stands for a kanji Aozora shows as an image: keep the book's
            # reading, but there is no word to look up, so it is not tappable
            # unless a book note names the word (※具 = 表具).
            pieces.append(
                f"<ruby>{html.escape(span.surface)}<rt>{html.escape(span.reading)}</rt></ruby>"
                if span.reading and span.reading != span.surface else html.escape(span.surface)
            )
            cursor = span.end
            continue
        entry = store.resolve(span)
        forced_category = None
        match = neighbor_match(text, span, tokens)
        # 余/よ is already an automatic entry, and that entry mixes “other” with “I”.
        # Open-dictionary glosses still lose to a neighbor rule: おく stays
        # "해 두다" only after て/で, instead of a blanket dictionary sense.
        if match and (
            entry.status == "lookup"
            or entry.source in {"ja-wiktionary", "jmdict"}
            or (entry.status == "auto" and span.surface == "余")
        ):
            entry = match.entry
            forced_category = match.category
            if match.reading is not None:
                span = replace(span, reading=match.reading, lemma_reading=match.reading)
        note = book_gloss(store.book_glosses, chapter_key, paragraph_id, span.surface, span.lemma)
        if note and "split" not in note:
            if note.get("plain"):
                pieces.append(html.escape(span.surface))
                cursor = span.end
                continue
            entry = GlossaryEntry(
                note["lemma"], note["reading"], note["pos_ko"], tuple(note["meanings_ko"]),
                "verified", BOOK_GLOSS_SOURCE, chapter_key,
            )
            forced_category = "study"
            # A note on the word as written (間 = けん) names its reading; one on an inflected form needs surface_reading.
            surface_reading = note.get("surface_reading") or (note["reading"] if note["lemma"] == span.surface else "")
            if surface_reading:
                span = replace(span, reading=surface_reading, lemma_reading=entry.reading)
                # The furigana the author printed (宅《うち》) stays, even when the note names the usual reading.
                span = replace(span, reading=printed_reading(text, span, tokens, source_readings))
        if is_obvious_study_entry(span, entry) or is_vocal_sound(
            span.surface, span.pos[0] if span.pos else "", text[span.end:span.end + 1]
        ):
            pieces.append(html.escape(span.surface))
            cursor = span.end
            continue
        category = forced_category or (
            "worldview" if entry.source == "worldview" else (
                "name" if "固有名詞" in span.pos and entry.status == "lookup" else "study"
            )
        )
        # Works with a hand-checked name list: the analyzer's other "proper nouns"
        # (大分 だいぶ, 或人, 平生 …) are mostly misreads, so they stay plain text.
        if category == "name" and store.curated_names and not old_spelling_note(span.surface, store.old_spellings):
            pieces.append(html.escape(span.surface))
            cursor = span.end
            continue
        old_note = old_spelling_note(span.surface, store.old_spellings)
        if old_note and category == "name":
            category = "study"  # 存候, 致候 …: letter style, not names.
        if old_note and not span.surface.startswith(tuple(store.old_spellings.get("keep_level", ()))):
            # 容子 is not an N3 word just because 様子 is: the old spelling is the hard part.
            entry = replace(entry, jlpt_level=None)
        pieces.append(study_word_html(span, entry, category, old_note))
        if category == "study":
            coverage.add(entry, chapter_key, span)
        cursor = span.end
    pieces.append(html.escape(text[cursor:]))
    return "".join(pieces)


def annotate_fragment(
    fragment: str,
    analyzer: SudachiAnalyzer,
    store: GlossaryStore,
    coverage: CoverageReport,
    chapter_key: str,
    names: dict[str, str] | None = None,
    paragraph_id: str = "",
    keep_source_ruby: bool = False,
) -> str:
    """Annotate a fragment. With keep_source_ruby, the book's own ruby readings win."""
    soup = BeautifulSoup(fragment, "html.parser")
    reserved = ["study-word", "reference-word", "character-name", "speaker-name"]
    if keep_source_ruby:
        # Keep the book's ruby as markers inside the text so words are analyzed in context.
        for ruby in list(soup.find_all("ruby")):
            reading_element = ruby.find("rt")
            if reading_element is None or ruby.find_parent(class_=reserved) is not None:
                continue
            base = "".join(
                child.get_text() if hasattr(child, "get_text") else str(child)
                for child in ruby.children
                if getattr(child, "name", None) not in {"rt", "rp"}
            )
            ruby.replace_with(
                f"{SOURCE_RUBY_OPEN}{base}{SOURCE_RUBY_SEPARATOR}"
                f"{reading_element.get_text()}{SOURCE_RUBY_CLOSE}"
            )
        soup = BeautifulSoup(str(soup), "html.parser")
    for ruby in list(soup.find_all("ruby")):
        if ruby.find_parent(class_=reserved) is not None:
            continue
        reading_element = ruby.find("rt")
        if reading_element is None:
            continue
        surface = "".join(
            str(child)
            for child in ruby.children
            if getattr(child, "name", None) not in {"rt", "rp"}
        )
        replacement = BeautifulSoup(
            annotate_text(
                surface,
                analyzer,
                store,
                coverage,
                chapter_key,
                names,
                paragraph_id=paragraph_id,
            ),
            "html.parser",
        )
        ruby.replace_with(*list(replacement.contents))

    text_nodes = list(soup.find_all(string=True))
    for node in text_nodes:
        if not isinstance(node, NavigableString) or not str(node):
            continue
        if node.parent and node.parent.name in {"rt", "rp", "script", "style"}:
            continue
        if node.find_parent(class_=reserved) is not None:
            continue
        annotated = BeautifulSoup(
            annotate_text(
                str(node),
                analyzer,
                store,
                coverage,
                chapter_key,
                names,
                paragraph_id=paragraph_id,
                keep_source_ruby=keep_source_ruby,
            ),
            "html.parser",
        )
        node.replace_with(*list(annotated.contents))
    return soup.decode_contents()


def load_glossary_store(root: Path, work_id: str = DEFAULT_WORK_ID) -> GlossaryStore:
    return GlossaryStore.from_files(
        root / "scripts" / "glossary_verified_ko.json",
        root / "scripts" / "glossary_auto_ko.json",
        work_id=work_id,
    )


def render_reader(
    template: str,
    chapter: Chapter,
    entry: dict,
    analyzer: SudachiAnalyzer,
    store: GlossaryStore,
    coverage: CoverageReport,
) -> str:
    rendered_paragraphs: list[str] = []
    afterword_started = False
    for paragraph in chapter.paragraphs:
        is_afterword = (paragraph.paragraph_id or "").startswith("La")
        if is_afterword and not afterword_started:
            rendered_paragraphs.append(
                '<h2 class="afterword-mark">作者より</h2>'
            )
            afterword_started = True
        paragraph_id = (
            f' id="{html.escape(paragraph.paragraph_id, quote=True)}"'
            if paragraph.paragraph_id
            else ""
        )
        blank = ' class="blank" aria-hidden="true"' if paragraph.text == "" else ""
        rendered_paragraphs.append(
            f"<p{paragraph_id}{blank}>"
            f"{annotate_fragment(
                paragraph.inner_html,
                analyzer,
                store,
                coverage,
                entry['chapter_key'],
                paragraph_id=paragraph.paragraph_id or '',
            )}"
            "</p>"
        )

    annotated_title = annotate_fragment(
        chapter.title,
        analyzer,
        store,
        coverage,
        entry["chapter_key"],
    )
    article = (
        '<article id="reading-area" class="novel" aria-labelledby="chapter-title">\n'
        f'  <p class="eyebrow">{html.escape(f"{entry['route_group']} · {entry['route_note']}")}</p>\n'
        f'  <h1 id="chapter-title">{annotated_title}</h1>\n'
        '  <div id="novel-body">\n'
        + "\n".join(rendered_paragraphs)
        + "\n  </div>\n</article>"
    )

    result, title_count = re.subn(
        r"<title>.*?</title>",
        f"<title>{html.escape(chapter.title)} · 学習リーダー</title>",
        template,
        count=1,
        flags=re.DOTALL,
    )
    result, source_count = re.subn(
        r'(<a class="source-link" href=")[^"]+',
        rf'\g<1>{entry["source_url"]}',
        result,
        count=1,
    )
    result, article_count = re.subn(
        r'<article id="reading-area".*?</article>',
        lambda _: article,
        result,
        count=1,
        flags=re.DOTALL,
    )
    if (title_count, source_count, article_count) != (1, 1, 1):
        raise ValueError("Reader template did not contain the expected title, source link, and article")
    return result
