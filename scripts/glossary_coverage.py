"""Measure the glossary on the built book pages, book by book.

For each book: how many tappable words show a Korean meaning, which words
still have none, and which meanings need a second look because they read
like a dictionary entry instead of a word.

    python scripts/glossary_coverage.py            # site/, writes output/book-coverage.json
    python scripts/glossary_coverage.py --pages output
    python scripts/glossary_coverage.py --check    # fail below the coverage bar
    python scripts/glossary_coverage.py --compare FOLDER   # every card that differs from another build
    python scripts/glossary_coverage.py --accept   # the reviewed books' cards were read: record them
"""
from __future__ import annotations

import argparse
import difflib
import html
import json
import re
from collections import Counter
from pathlib import Path

from publish_site import PUBLIC_WORKS

# Every book must show a Korean meaning for at least this share of its tappable words.
MIN_COVERAGE = 95.0
# Books whose every meaning was read against the text: nothing unresolved, nothing flagged.
REVIEWED_WORKS = ("rashomon", "yabunonaka", "rondonto", "botchan", "inei-raisan", "cha-no-hon", "kokoro", "wagahai")
# Every card of the reviewed books as it was last read. A shared meaning corrected for
# one book can take over a different word in another without any count moving.
CARDS_PATH = Path(__file__).with_name("reviewed_cards.json")

STATUSES = ("verified", "jlpt", "auto", "lookup")
WORD_OPEN = re.compile(r'<span class="study-word"([^>]*)>')
MARK = re.compile(
    r'<span class="tts-sentence" id="(L\d+)">|<h[1-6][ >]|<span class="(?:study-word|reference-word[^"]*)"([^>]*)>'
)
ATTRIBUTE = re.compile(r"""([\w:-]+)=(?:"([^"]*)"|'([^']*)')""")
# The author and source line above the title is not the book's text.
BYLINE = re.compile(r'<p class="eyebrow">.*?</p>', re.S)
TAPPABLE = re.compile(r'<span class="(?:study-word|reference-word[^"]*)"[^>]*>.*?</span>', re.S)
FURIGANA = re.compile(r"<r[tp]>.*?</r[tp]>", re.S)
TAG = re.compile(r"<[^>]+>")
KANJI_RUN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff々]+")
JAPANESE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
LATIN_NAME = re.compile(r"[A-Z][a-z]{3,} [a-z]{3,}")
PARENTHESES = re.compile(r"[(（\[【《〔][^)）\]】》〕]*[)）\]】》〕]")
SENSE_BREAK = re.compile(r"\s*[·/;,]\s*")
# "…하는 것", "…을 세는 말": an explanation of the word, not a word for it.
EXPLAINS = re.compile(
    r"(는|은|ㄴ|한|인|된|던|의|를|을) "
    r"(것|일|말|모습|모양|사람|곳|상태|소리|단위|하나|총칭|일종|별칭|도구|무기|표기|준말|높임말)(이다|을 말한다)?$"
)
# Machine-translated dictionary text; the hand-made layers put usage notes in brackets on purpose.
OPEN_SOURCES = frozenset({"ja-wiktionary", "jmdict"})


def meaning_flags(meanings: list[str], source: str = "") -> set[str]:
    """Why a meaning needs a second look; empty when it reads like a plain gloss."""
    flags: set[str] = set()
    for meaning in meanings:
        if JAPANESE.search(meaning):
            flags.add("japanese")
        if "→" in meaning or "참조" in meaning:
            flags.add("cross-reference")
        if LATIN_NAME.search(meaning):
            flags.add("definition")
        # (맥) 얇은 피부: the bracket is a transliterated reading of some other headword.
        if source in OPEN_SOURCES and meaning.lstrip().startswith(("(", "（", "【", "《")):
            flags.add("definition")
        for piece in SENSE_BREAK.split(PARENTHESES.sub("", meaning).strip()):
            words = piece.split()
            if len(words) >= 5 or (len(words) >= 3 and EXPLAINS.search(piece)):
                flags.add("definition")
    return flags


def reading_region(page: str) -> str:
    start = page.find('id="reading-area"')
    if start < 0:
        raise ValueError("missing reading-area")
    start = page.index(">", start) + 1  # the tag's own attributes name the next chapter (二): not story text
    return page[start:page.find("</article>", start)]


def attribute_values(attributes: str) -> dict[str, str]:
    return {name: html.unescape(double or single) for name, double, single in ATTRIBUTE.findall(attributes)}


def study_words(page: str) -> list[dict[str, str]]:
    return [attribute_values(attributes) for attributes in WORD_OPEN.findall(reading_region(page))]


def cardless_words(page: str) -> list[str]:
    """Kanji a reader cannot tap: no card, so no meaning and usually no furigana either."""
    region = TAPPABLE.sub("\x00", BYLINE.sub("", reading_region(page)))
    return KANJI_RUN.findall(TAG.sub("", FURIGANA.sub("", region)))


# What a reader sees on a card: the word, its furigana, its dictionary form, its meanings.
Card = tuple[str, str, str, tuple[str, ...]]


def page_cards(page: str) -> list[tuple[str, Card]]:
    """Every tappable word and name in reading order, with its sentence id ("" in a heading)."""
    sentence = ""
    cards: list[tuple[str, Card]] = []
    for match in MARK.finditer(reading_region(page)):
        if match.group(1):
            sentence = match.group(1)
        elif match.group(2) is None:
            sentence = ""
        else:
            word = attribute_values(match.group(2))
            meanings = tuple(json.loads(word.get("data-meanings-ko") or "[]"))
            cards.append((sentence, (word["data-word"], word.get("data-reading", ""), word.get("data-lemma", ""), meanings)))
    return cards


def book_cards(pages: list[Path]) -> Counter[Card]:
    return Counter(card for path in pages for _, card in page_cards(path.read_text(encoding="utf-8")))


def load_accepted(path: Path = CARDS_PATH) -> dict[str, Counter[Card]]:
    if not path.is_file():
        return {}
    return {
        work: Counter({(word, reading, lemma, tuple(meanings)): count for word, reading, lemma, meanings, count in rows})
        for work, rows in json.loads(path.read_text(encoding="utf-8")).items()
    }


def write_accepted(books: dict[str, Counter[Card]], path: Path = CARDS_PATH) -> None:
    # One card per line, so a diff of this file is the list of cards that changed.
    blocks = []
    for work, cards in sorted(books.items()):
        rows = ",\n".join(
            "  " + json.dumps([*card[:3], list(card[3]), cards[card]], ensure_ascii=False) for card in sorted(cards)
        )
        blocks.append(f' {json.dumps(work)}: [\n{rows}\n ]')
    path.write_text("{\n" + ",\n".join(blocks) + "\n}\n", encoding="utf-8")


def _shown(card: Card, count: int) -> dict:
    return {"reading": card[1], "lemma": card[2], "meanings_ko": list(card[3]), "occurrences": count}


def card_changes(accepted: Counter[Card], current: Counter[Card]) -> list[dict]:
    """Words whose card is not the one that was read, with what it showed and shows now."""
    changes: dict[str, dict] = {}
    for side, cards in (("was", accepted - current), ("now", current - accepted)):
        for card, count in sorted(cards.items()):
            changes.setdefault(card[0], {"word": card[0], "was": [], "now": []})[side].append(_shown(card, count))
    return [changes[word] for word in sorted(changes)]


def _by_sentence(page: str) -> dict[str, list[Card]]:
    sentences: dict[str, list[Card]] = {}
    for sentence, card in page_cards(page):
        sentences.setdefault(sentence, []).append(card)
    return sentences


def _differing_runs(was: list[Card], now: list[Card]) -> list[tuple[list[Card], list[Card]]]:
    """Stretches of a sentence where the cards differ: first by whole card, then by the word alone."""
    runs = []
    for tag, old_start, old_end, new_start, new_end in difflib.SequenceMatcher(None, was, now, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        old_cards, new_cards = was[old_start:old_end], now[new_start:new_end]
        words = difflib.SequenceMatcher(None, [card[0] for card in old_cards], [card[0] for card in new_cards], autojunk=False)
        for _, a_start, a_end, b_start, b_end in words.get_opcodes():
            runs.append((old_cards[a_start:a_end], new_cards[b_start:b_end]))
    return runs


def compare_builds(before: Path, after: Path) -> dict:
    """Every place where two builds of the same books show a different card or cut the words differently."""
    books = {}
    for work, pages in book_pages(after).items():
        changed: dict[tuple[Card, Card], dict] = {}
        recut = []
        for path in pages:
            old_page = before / path.name
            if not old_page.is_file():
                raise ValueError(f"{old_page} is missing")
            old, new = _by_sentence(old_page.read_text(encoding="utf-8")), _by_sentence(path.read_text(encoding="utf-8"))
            for sentence in dict.fromkeys((*old, *new)):
                where = f"{path.name.removesuffix('-reader.html')}:{sentence or 'heading'}"
                was, now = old.get(sentence, []), new.get(sentence, [])
                for old_cards, new_cards in _differing_runs(was, now):
                    if [card[0] for card in old_cards] != [card[0] for card in new_cards]:
                        recut.append({
                            "where": where,
                            "was": [{"word": card[0], **_shown(card, 1)} for card in old_cards],
                            "now": [{"word": card[0], **_shown(card, 1)} for card in new_cards],
                        })
                        continue
                    for old_card, new_card in zip(old_cards, new_cards):
                        if old_card != new_card:
                            item = changed.setdefault((old_card, new_card), {
                                "word": new_card[0], "was": _shown(old_card, 0), "now": _shown(new_card, 0), "first": where,
                            })
                            item["was"]["occurrences"] += 1
                            item["now"]["occurrences"] += 1
        books[work] = {
            "changed": sorted(changed.values(), key=lambda item: (-item["now"]["occurrences"], item["word"])),
            "recut": recut,
        }
    return {"books": books}


def book_pages(folder: Path) -> dict[str, list[Path]]:
    return {work: sorted(folder.glob(f"{work}-[0-9][0-9]-reader.html")) for work in PUBLIC_WORKS}


def book_report(pages: list[Path], accepted: Counter[Card] | None = None) -> dict:
    occurrences: Counter[str] = Counter()
    identities: dict[str, set[str]] = {status: set() for status in STATUSES}
    unresolved: dict[str, dict] = {}
    flagged: dict[str, dict] = {}
    cardless: Counter[str] = Counter()
    for path in pages:
        page = path.read_text(encoding="utf-8")
        cardless.update(cardless_words(page))
        for word in study_words(page):
            status, key = word["data-status"], word["data-key"]
            meanings = json.loads(word.get("data-meanings-ko") or "[]")
            if (status == "lookup") != (not meanings):
                raise ValueError(f"{path.name}: {key} is {status} with meanings {meanings}")
            occurrences[status] += 1
            identities[status].add(key)
            if status == "lookup":
                item = unresolved.setdefault(key, {
                    "identity": key, "lemma": word["data-lemma"], "reading": key.split("\u241f", 1)[-1],
                    "status": "lookup", "occurrences": 0,
                })
                item["occurrences"] += 1
            elif flags := meaning_flags(meanings, word.get("data-source", "") if status == "auto" else ""):
                item = flagged.setdefault(key, {
                    "identity": key, "lemma": word["data-lemma"], "source": word.get("data-source", ""),
                    "meanings_ko": meanings, "flags": sorted(flags), "occurrences": 0,
                })
                item["occurrences"] += 1
    eligible = sum(occurrences.values())
    with_meaning = eligible - occurrences["lookup"]
    # A word with no card has no meaning either, so it counts against the book.
    every_word = eligible + sum(cardless.values())
    by_frequency = lambda item: (-item["occurrences"], item["identity"])  # noqa: E731
    report = {
        "pages": len(pages),
        "eligible_occurrences": eligible,
        "eligible_identities": len(set().union(*identities.values())),
        "korean_meaning_occurrences": with_meaning,
        "korean_coverage_percentage": round(100 * with_meaning / every_word, 2) if every_word else 0.0,
        "tappable_coverage_percentage": round(100 * with_meaning / eligible, 2) if eligible else 0.0,
        "cardless_occurrences": sum(cardless.values()),
        "cardless": [{"text": text, "occurrences": count} for text, count in cardless.most_common()],
        "flagged_occurrences": sum(item["occurrences"] for item in flagged.values()),
        "flagged_identities": len(flagged),
        "unresolved": sorted(unresolved.values(), key=by_frequency),
        "flagged": sorted(flagged.values(), key=by_frequency),
    }
    for status in STATUSES:
        report[f"{status}_occurrences"] = occurrences[status]
        report[f"{status}_identities"] = len(identities[status])
    if accepted is not None:
        report["card_changes"] = card_changes(accepted, book_cards(pages))
    return report


def coverage_report(folder: Path, accepted_path: Path = CARDS_PATH) -> dict:
    accepted = load_accepted(accepted_path)
    return {"books": {
        work: book_report(pages, accepted.get(work, Counter()) if work in REVIEWED_WORKS else None)
        for work, pages in book_pages(folder).items()
    }}


def failures(report: dict) -> list[str]:
    problems = []
    for work, book in report["books"].items():
        if book["korean_coverage_percentage"] < MIN_COVERAGE:
            problems.append(f"{work}: coverage {book['korean_coverage_percentage']}% is below {MIN_COVERAGE}%")
        if work in REVIEWED_WORKS and (book["unresolved"] or book["flagged"] or book.get("cardless")):
            problems.append(
                f"{work}: reviewed book has {len(book['unresolved'])} words without a meaning, "
                f"{len(book['flagged'])} meanings to look at and {book.get('cardless_occurrences', 0)} words with no card"
            )
        if work in REVIEWED_WORKS and (changes := book.get("card_changes")):
            words = "、".join(change["word"] for change in changes[:8])
            problems.append(
                f"{work}: {len(changes)} words show a card that is not on the accepted list ({words}"
                f"{' …' if len(changes) > 8 else ''}); read them, then run with --accept"
            )
    return problems


def _card_line(word: str, shown: dict) -> str:
    return f"{word}[{shown['reading']}] {' / '.join(shown['meanings_ko']) or '—'}"


def print_comparison(comparison: dict) -> None:
    for work, book in comparison["books"].items():
        places = sum(item["now"]["occurrences"] for item in book["changed"])
        print(f"{work}: {len(book['changed'])} cards changed in {places} places, {len(book['recut'])} places cut differently")
        for item in book["changed"]:
            print(
                f"  {_card_line(item['word'], item['was'])}  →  {_card_line(item['word'], item['now'])}"
                f"  ×{item['now']['occurrences']}  {item['first']}"
            )
        for item in book["recut"]:
            was = " + ".join(_card_line(card["word"], card) for card in item["was"]) or "(no card)"
            now = " + ".join(_card_line(card["word"], card) for card in item["now"]) or "(no card)"
            print(f"  {item['where']}: {was}  →  {now}")


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pages", type=Path, default=root / "site")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--compare", type=Path, metavar="FOLDER", help="pages of an earlier build")
    parser.add_argument("--accept", action="store_true", help="record the reviewed books' cards as read")
    arguments = parser.parse_args()
    if arguments.compare:
        comparison = compare_builds(arguments.compare, arguments.pages)
        (root / "output").mkdir(exist_ok=True)
        (root / "output" / "card-changes.json").write_text(
            json.dumps(comparison, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
        print_comparison(comparison)
        return
    if arguments.accept:
        pages = book_pages(arguments.pages)
        write_accepted({work: book_cards(pages[work]) for work in REVIEWED_WORKS})
    report = coverage_report(arguments.pages)
    output_path = root / "output" / "book-coverage.json"
    output_path.parent.mkdir(exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(
        f"{'book':12} {'pages':>5} {'words':>7} {'no card':>8} {'coverage':>9} {'cards only':>11} "
        f"{'no meaning':>11} {'to look at':>11}"
    )
    for work, book in report["books"].items():
        print(
            f"{work:12} {book['pages']:5} {book['eligible_occurrences']:7} {book['cardless_occurrences']:8} "
            f"{book['korean_coverage_percentage']:8.2f}% {book['tappable_coverage_percentage']:10.2f}% "
            f"{book['lookup_identities']:11} {book['flagged_identities']:11}"
        )
    problems = failures(report)
    for problem in problems:
        print(problem)
    if arguments.check and problems:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
