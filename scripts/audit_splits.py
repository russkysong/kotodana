"""List tappable words the Daijirin cache marks as not whole headwords.

Reads the built pages in output/ and scripts/daijirin_headwords.json.
Writes output/split-audit.tsv. The cache is yes/no only; this script never
asks Daijirin for definition text.

    python scripts/audit_splits.py
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from bs4 import BeautifulSoup, Tag


ROOT = Path(__file__).resolve().parents[1]
CACHE_PATH = Path(__file__).with_name("daijirin_headwords.json")
OUTPUT_PATH = ROOT / "output" / "split-audit.tsv"
READER_GLOB = "*-reader.html"

_HIRA = re.compile(r"^[\u3041-\u3096\u309d\u309e\u30fc]+$")
_KATA = re.compile(r"^[\u30a1-\u30fa\u30fc\u30fd\u30fe]+$")
_KANJI = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
_KIND_ORDER = ("short-kana", "katakana", "kanji", "conjugated", "other")


def split_kind(word: str, lemma: str) -> str:
    if _HIRA.fullmatch(word) and len(word) <= 3:
        return "short-kana"
    if _KATA.fullmatch(word):
        return "katakana"
    if lemma and lemma != word:
        return "conjugated"
    if _KANJI.search(word):
        return "kanji"
    return "other"


def plain_text(node: Tag) -> str:
    parts: list[str] = []
    for child in node.children:
        name = getattr(child, "name", None)
        if name in {"rt", "rp", "script", "style"}:
            continue
        if name is None:
            parts.append(str(child))
        else:
            parts.append(plain_text(child))
    return "".join(parts)


def sentence_of(span: Tag) -> str:
    node = span.find_parent(class_="tts-sentence")
    if node is None:
        node = span.find_parent(["p", "h1", "h2", "h3", "h4", "li"])
    if node is None:
        return ""
    return plain_text(node).strip()


def load_cache() -> dict[str, bool]:
    loaded = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    return {
        str(word): value
        for word, value in loaded.items()
        if isinstance(value, bool)
    }


def main() -> None:
    cache = load_cache()
    grouped: dict[str, dict[str, object]] = {}
    counts: Counter[str] = Counter()
    unchecked: Counter[str] = Counter()
    for path in sorted((ROOT / "output").glob(READER_GLOB)):
        soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
        for span in soup.select("span.study-word, span.reference-word"):
            word = span.get("data-word") or ""
            if not word:
                continue
            verdict = cache.get(word)
            if verdict is None:
                unchecked[word] += 1
                continue
            if verdict:
                continue
            counts[word] += 1
            if word in grouped:
                continue
            lemma = span.get("data-lemma") or word
            grouped[word] = {
                "kind": split_kind(word, lemma),
                "sentence": sentence_of(span),
                "file": path.name,
            }

    rows = sorted(
        grouped.items(),
        key=lambda item: (
            _KIND_ORDER.index(str(item[1]["kind"])) if str(item[1]["kind"]) in _KIND_ORDER else len(_KIND_ORDER),
            -counts[item[0]],
            item[0],
        ),
    )
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    lines = ["kind\tword\tcount\tsentence\tfile"]
    for word, info in rows:
        sentence = str(info["sentence"]).replace("\t", " ").replace("\n", " ")
        lines.append(f"{info['kind']}\t{word}\t{counts[word]}\t{sentence}\t{info['file']}")
    OUTPUT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    kind_counts: Counter[str] = Counter(str(info["kind"]) for info in grouped.values())
    print(f"wrote {OUTPUT_PATH.relative_to(ROOT)} ({len(rows)} words)")
    for kind in _KIND_ORDER:
        if kind_counts[kind]:
            print(f"{kind}\t{kind_counts[kind]}")
    if unchecked:
        print(f"unchecked\t{len(unchecked)}")


if __name__ == "__main__":
    main()
