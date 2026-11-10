from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

from glossary_store import CONTEXT_LAYER_NAME, known_word_key, occurrence_key


CONTEXT_SOURCE = "jlpt-context"
MAX_SAMPLES_PER_IDENTITY = 8
MANOSABA_SCENE_HTML = re.compile(r"-(adv|bad|trial)(\d{2})\.html$")
QUEUE_NAME = "jlpt-context-queue.json"
REVIEWS_NAME = "jlpt-context-reviews.json"
DEMONSTRATIVE_LEMMAS = {
    "これ",
    "それ",
    "あれ",
    "この",
    "その",
    "あの",
    "ここ",
    "そこ",
    "あそこ",
    "こう",
    "そう",
    "こんな",
    "そんな",
    "あんな",
}
SPECIALIZED_HINTS = (
    (("신호등", "초록색"), ("信号",)),
    (("창백", "얼굴"), ("顔色", "青ざ", "顔が青", "青くして", "青くなった")),
    (("과일",), ("果実", "青臭い", "未熟")),
    (("비가", "그치"), ("雨が上", "雨は上", "雨も上")),
    (("냄새", "소리"), ("匂", "音がす")),
    (("이 사람",), ("こいつ", "コイツ")),
    (("대로",), ("設定通り", "言った通り", "その通り")),
)


def is_subsequence(chosen: list[str], candidates: list[str]) -> bool:
    if not chosen:
        return False
    remaining = iter(candidates)
    for item in chosen:
        for candidate in remaining:
            if candidate == item:
                break
        else:
            return False
    return True


def build_queue(
    reader_html: Iterable[tuple[str, str]],
    jlpt_entries: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    items: dict[str, dict[str, Any]] = {}
    for chapter_key, html in reader_html:
        soup = BeautifulSoup(html, "html.parser")
        body = soup.select_one("#novel-body")
        if body is None:
            continue
        for paragraph in body.find_all("p", recursive=False):
            _collect_paragraph(items, chapter_key, paragraph, jlpt_entries)
    queue = []
    for item in items.values():
        item.pop("_seen_paragraphs", None)
        queue.append(item)
    queue.sort(key=lambda record: (-int(record["occurrence_count"]), str(record["identity"])))
    return queue


def apply_reviews(
    jlpt_payload: Mapping[str, Any],
    reviews: Iterable[Mapping[str, Any]],
) -> dict[str, dict[str, Any]]:
    jlpt_entries = jlpt_payload.get("entries", {})
    if not isinstance(jlpt_entries, Mapping):
        raise ValueError("jlpt entries must be an object")
    entries: dict[str, dict[str, Any]] = {}
    occurrence_overrides: dict[str, dict[str, Any]] = {}
    for review in reviews:
        identity = str(review["identity"])
        base = jlpt_entries.get(identity)
        if not isinstance(base, Mapping):
            raise ValueError(f"unknown JLPT identity: {identity}")
        candidates = [str(meaning) for meaning in base["meanings_ko"]]
        lemma_meanings = [str(meaning) for meaning in review["lemma_meanings"]]
        _require_subsequence(lemma_meanings, candidates, identity)
        if lemma_meanings != candidates:
            entries[identity] = _context_record(base, lemma_meanings)
        shown_lemma = lemma_meanings
        for override in review.get("overrides") or ():
            meanings = [str(meaning) for meaning in override["meanings_ko"]]
            _require_subsequence(meanings, candidates, identity)
            if meanings == shown_lemma:
                continue
            key = str(override["occurrence_key"])
            occurrence_overrides[key] = _context_record(base, meanings, source_id=key)
    return {"entries": entries, "occurrence_overrides": occurrence_overrides}


def review_queue_item(item: Mapping[str, Any]) -> dict[str, Any]:
    candidates = [str(meaning) for meaning in item["candidates"]]
    samples = list(item.get("samples") or ())
    kinds = [_sense_kind(candidate) for candidate in candidates]
    if candidates and all(kind == "meta" for kind in kinds):
        return {
            "identity": item["identity"],
            "lemma_meanings": candidates,
            "overrides": [],
        }
    lemma_meanings = [
        candidate
        for candidate, kind in zip(candidates, kinds)
        if kind == "general"
    ]
    if str(item.get("lemma") or "") in DEMONSTRATIVE_LEMMAS and lemma_meanings:
        lemma_meanings = lemma_meanings[:1]
    if not lemma_meanings:
        lemma_meanings = list(candidates)
    overrides: list[dict[str, Any]] = []
    for sample in samples:
        paragraph = str(sample.get("paragraph") or "")
        chosen = _sample_meanings(paragraph, candidates, kinds, lemma_meanings)
        if chosen == lemma_meanings:
            continue
        overrides.append(
            {
                "occurrence_key": str(sample["occurrence_key"]),
                "meanings_ko": chosen,
            }
        )
    return {
        "identity": item["identity"],
        "lemma_meanings": lemma_meanings,
        "overrides": overrides,
    }


def review_queue(queue: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [review_queue_item(item) for item in queue]


def reader_html_paths(root: Path) -> list[tuple[str, Path]]:
    paths: list[tuple[str, Path]] = [
        ("prologue", root / "rezero-prologue-reader.html"),
    ]
    manifest = json.loads((root / "scripts" / "reader_sources.json").read_text(encoding="utf-8"))
    for entry in manifest["readers"]:
        paths.append((str(entry["chapter_key"]), root / str(entry["output_file"])))
    for path in sorted(root.glob("manosaba-*.html")):
        if MANOSABA_SCENE_HTML.search(path.name):
            paths.append((path.stem, path))
    return [(chapter_key, path) for chapter_key, path in paths if path.is_file()]


def load_reader_html(root: Path) -> list[tuple[str, str]]:
    return [
        (chapter_key, path.read_text(encoding="utf-8"))
        for chapter_key, path in reader_html_paths(root)
    ]


def validate_context_payload(
    context_payload: Mapping[str, Any],
    jlpt_payload: Mapping[str, Any],
) -> None:
    jlpt_entries = jlpt_payload.get("entries", {})
    if not isinstance(jlpt_entries, Mapping):
        raise ValueError("jlpt entries must be an object")
    entries = context_payload.get("entries", {})
    overrides = context_payload.get("occurrence_overrides", {})
    if not isinstance(entries, Mapping) or not isinstance(overrides, Mapping):
        raise ValueError("context glossary metadata must be objects")
    for identity, record in entries.items():
        _validate_context_record(str(identity), record, jlpt_entries, keyed_by_identity=True)
    for key, record in overrides.items():
        if not isinstance(record, Mapping):
            raise ValueError("context record must be an object")
        identity = known_word_key(str(record["lemma"]), str(record["reading"]))
        _validate_context_record(str(key), record, jlpt_entries, keyed_by_identity=False)
        _require_subsequence(
            [str(meaning) for meaning in record["meanings_ko"]],
            [str(meaning) for meaning in jlpt_entries[identity]["meanings_ko"]],
            identity,
        )


def _validate_context_record(
    key: str,
    record: Any,
    jlpt_entries: Mapping[str, Any],
    *,
    keyed_by_identity: bool,
) -> None:
    if not isinstance(record, Mapping):
        raise ValueError("context record must be an object")
    if record.get("status") != "jlpt":
        raise ValueError(f"{key}: context status must stay jlpt")
    if record.get("source") != CONTEXT_SOURCE:
        raise ValueError(f"{key}: context source must be {CONTEXT_SOURCE}")
    identity = known_word_key(str(record["lemma"]), str(record["reading"]))
    if keyed_by_identity and str(key) != identity:
        raise ValueError(f"context key must equal canonical identity: {identity}")
    base = jlpt_entries.get(identity)
    if not isinstance(base, Mapping):
        raise ValueError(f"{key}: context identity missing from JLPT overlay")
    _require_subsequence(
        [str(meaning) for meaning in record["meanings_ko"]],
        [str(meaning) for meaning in base["meanings_ko"]],
        identity,
    )


def _collect_paragraph(
    items: dict[str, dict[str, Any]],
    chapter_key: str,
    paragraph: Any,
    jlpt_entries: Mapping[str, Any] | None = None,
) -> None:
    paragraph_id = str(paragraph.get("id") or "")
    clone = BeautifulSoup(str(paragraph), "html.parser")
    for annotation in clone.select("rt, rp"):
        annotation.decompose()
    paragraph_text = clone.get_text()
    counts: dict[tuple[str, str], int] = {}
    for word in paragraph.select(".study-word"):
        surface = str(word.get("data-word") or "")
        lemma = str(word.get("data-lemma") or "")
        pair = (surface, lemma)
        index = counts.get(pair, 0)
        counts[pair] = index + 1
        if word.get("data-status") != "jlpt":
            continue
        identity = str(word.get("data-key") or "")
        meanings = json.loads(word.get("data-meanings-ko") or "[]")
        if not isinstance(meanings, list):
            continue
        overlay = None
        if jlpt_entries and identity:
            record = jlpt_entries.get(identity)
            if isinstance(record, Mapping):
                overlay = [str(meaning) for meaning in record.get("meanings_ko") or []]
        candidates = overlay if overlay and len(overlay) >= 2 else [str(meaning) for meaning in meanings]
        if len(candidates) < 2:
            continue
        item = items.setdefault(
            identity,
            {
                "identity": identity,
                "lemma": lemma,
                "candidates": candidates,
                "jlpt_level": str(word.get("data-jlpt") or ""),
                "occurrence_count": 0,
                "samples": [],
                "_seen_paragraphs": set(),
            },
        )
        item["occurrence_count"] += 1
        seen = item["_seen_paragraphs"]
        if paragraph_text in seen or len(item["samples"]) >= MAX_SAMPLES_PER_IDENTITY:
            continue
        seen.add(paragraph_text)
        item["samples"].append(
            {
                "occurrence_key": occurrence_key(
                    chapter_key, paragraph_id, surface, lemma, index
                ),
                "paragraph": paragraph_text,
                "surface": surface,
            }
        )


def _context_record(
    base: Mapping[str, Any],
    meanings: list[str],
    source_id: str | None = None,
) -> dict[str, Any]:
    record = dict(base)
    record["meanings_ko"] = meanings
    record["status"] = "jlpt"
    record["source"] = CONTEXT_SOURCE
    if source_id is not None:
        record["source_id"] = source_id
    return record


def _sense_kind(text: str) -> str:
    if "나타냄" in text:
        return "meta"
    if "문어" in text:
        return "literary"
    if "겠니" in text or text == "않니":
        return "invitational"
    if text in {"~대로", "～대로"}:
        return "specialized"
    if text.startswith("~") or text.startswith("～") or "～" in text or "~로" in text:
        return "template"
    if text.startswith("(") or text.startswith("（"):
        return "specialized"
    return "general"


def _sample_needs_sense(paragraph: str, sense: str) -> bool:
    for needles, hints in SPECIALIZED_HINTS:
        if any(needle in sense for needle in needles):
            return any(hint in paragraph for hint in hints)
    return False


def _sample_meanings(
    paragraph: str,
    candidates: list[str],
    kinds: list[str],
    lemma_meanings: list[str],
) -> list[str]:
    for candidate, kind in zip(candidates, kinds):
        if candidate in lemma_meanings:
            continue
        if kind in {"specialized", "general"} and _sample_needs_sense(paragraph, candidate):
            return [candidate]
    return lemma_meanings


def _require_subsequence(chosen: list[str], candidates: list[str], identity: str) -> None:
    if not is_subsequence(chosen, candidates):
        raise ValueError(f"{identity}: meanings must be a non-empty subsequence of JLPT candidates")


def default_queue_path(root: Path) -> Path:
    return root / "scripts" / "translation-batches" / QUEUE_NAME


def default_reviews_path(root: Path) -> Path:
    return root / "scripts" / "translation-batches" / REVIEWS_NAME


def default_context_path(root: Path) -> Path:
    return root / "scripts" / CONTEXT_LAYER_NAME
