"""Where one book cuts its words differently from the shared glossary.

book_glosses_ko.json holds, per book: "words" and "sentences" (a note on a word),
"lemmas" (a note on every form of a word) and "phrases" (text this book reads as one word).
A fix such as 十五六 or かく stays in the book it was read in, so it cannot take over
二十五六 or 汗をかいて in another book.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace

from glossary_models import JapaneseToken, LearningSpan

PHRASE_POS = ("句",)


def phrase_entries_for(store) -> Mapping[str, Mapping[str, object]]:
    """The shared phrases plus the ones this book joins on its own."""
    book = store.book_glosses.get("phrases")
    if not book:
        return store.phrase_entries
    cached = getattr(store, "_book_phrase_cache", None)
    if cached is None or cached[0] is not book:
        own = {
            surface: {
                "lemma": note["lemma"],
                "lemma_reading": note["reading"],
                "reading": note.get("surface_reading", note["reading"]),
                "pos": list(PHRASE_POS),
            }
            for surface, note in book.items()
        }
        cached = (book, {**store.phrase_entries, **own})
        store._book_phrase_cache = cached
    return cached[1]


def split_noted_runs(
    text: str,
    spans: list[LearningSpan],
    tokens: tuple[JapaneseToken, ...],
    notes: Mapping[str, Mapping[str, object]],
    cut: Callable[[str], tuple[LearningSpan, ...]],
    protected: list[tuple[int, int]] = (),
) -> list[LearningSpan]:
    """A "split" note re-cuts text the analyzer joined or cut in the wrong place.

    時風 → 時 + 風, またもと → また + もと. Each piece is read on its own with `cut`,
    so it finds its meaning like any other word.
    """
    starts = {token.start for token in tokens}
    ends = {token.end for token in tokens}
    result = list(spans)
    for surface, note in notes.items():
        pieces = note.get("split")
        if not pieces:
            continue
        if "".join(pieces) != surface:
            raise ValueError(f"split of {surface!r} must spell it out again: {pieces!r}")
        position = text.find(surface)
        while position >= 0:
            start, end = position, position + len(surface)
            position = text.find(surface, end)
            if start not in starts or end not in ends:
                continue
            if any(start < p_end and p_start < end for p_start, p_end in protected):
                continue
            overlapping = [span for span in result if span.start < end and start < span.end]
            if any(span.start < start or span.end > end for span in overlapping):
                continue
            result = [span for span in result if span not in overlapping]
            offset = start
            for piece in pieces:
                result.extend(replace(span, start=span.start + offset, end=span.end + offset) for span in cut(piece))
                offset += len(piece)
    return sorted(result, key=lambda span: span.start)


def join_noted_runs(
    text: str,
    spans: list[LearningSpan],
    tokens: tuple[JapaneseToken, ...],
    notes: Mapping[str, Mapping[str, object]],
    protected: list[tuple[int, int]] = (),
) -> list[LearningSpan]:
    """A sentence note on text that is not one word makes it one (はいれ over は + いれ).

    It joins whole tokens only and never cuts into a longer word; "split" does that.
    """
    starts = {token.start: index for index, token in enumerate(tokens)}
    ends = {token.end: index for index, token in enumerate(tokens)}
    result = list(spans)
    for surface, note in notes.items():
        if "meanings_ko" not in note:
            continue
        position = text.find(surface)
        while position >= 0:
            start, end = position, position + len(surface)
            position = text.find(surface, end)
            if start not in starts or end not in ends:
                continue
            if any(start < p_end and p_start < end for p_start, p_end in protected):
                continue
            overlapping = [span for span in result if span.start < end and start < span.end]
            if any(span.start < start or span.end > end for span in overlapping):
                continue
            if len(overlapping) == 1 and (overlapping[0].start, overlapping[0].end) == (start, end):
                continue
            lemma, lemma_reading = str(note["lemma"]), str(note["reading"])
            reading = lemma_reading if lemma == surface else "".join(
                token.reading for token in tokens[starts[start]:ends[end] + 1]
            )
            result = [span for span in result if span not in overlapping]
            result.append(LearningSpan(
                surface=surface, lemma=lemma, reading=reading, pos=PHRASE_POS, start=start, end=end,
                phrase_key=surface, lemma_reading=lemma_reading, normalized=lemma,
            ))
    return sorted(result, key=lambda span: span.start)
