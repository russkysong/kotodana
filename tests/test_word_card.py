"""The word card answers "what does it mean" first, then notes, then the small facts."""
import re
import sys
import unittest
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
TEMPLATES = (ROOT / "examples" / "book-reader-template.html", ROOT / "examples" / "reader-template.html")
sys.path.insert(0, str(ROOT / "scripts"))

CARD_ORDER = [
    "glossary-word", "glossary-reading", "glossary-meaning", "glossary-old", "glossary-kana-note",
    "glossary-pos", "glossary-lemma", "glossary-status", "glossary-source", "glossary-credit",
]


CARD = re.compile(r'<aside id="glossary-card".*?</aside>', re.S)


def card_of(html: str):
    """Only the card is parsed: whole chapter pages are large."""
    match = CARD.search(html)
    return BeautifulSoup(match.group(0), "html.parser").select_one("#glossary-card") if match else None


def card_pages() -> list[Path]:
    from glossary_coverage import book_pages

    return [*TEMPLATES, *(page for pages in book_pages(SITE).values() for page in pages)]


class WordCardTests(unittest.TestCase):
    def test_meaning_comes_first_then_notes_then_facts(self):
        for path in card_pages():
            with self.subTest(page=path.name):
                card = card_of(path.read_text(encoding="utf-8"))
                self.assertIsNotNone(card)
                ids = [node["id"] for node in card.select("[id]")]
                self.assertEqual([name for name in ids if name in CARD_ORDER], CARD_ORDER)
                self.assertLess(ids.index("glossary-credit"), ids.index("dictionary-link"))
                self.assertEqual(
                    [node["id"] for node in card.select(".glossary-facts [id]")], CARD_ORDER[5:]
                )
                self.assertEqual(card.select_one("#glossary-meaning").name, "ol")

    def test_notes_are_hidden_until_a_word_has_one(self):
        for path in card_pages():
            with self.subTest(page=path.name):
                html = path.read_text(encoding="utf-8")
                card = card_of(html)
                for note in ("glossary-old", "glossary-kana-note"):
                    node = card.select_one(f"#{note}")
                    self.assertIn("glossary-note", node.get("class", []))
                    self.assertTrue(node.has_attr("hidden"))
                self.assertIn("#glossary-card [hidden] { display: none; }", html)
                self.assertIn("oldNote.textContent = word.dataset.oldKo || '';", html)
                self.assertIn("oldNote.hidden = !word.dataset.oldKo;", html)
                self.assertIn("kanaNote.hidden = !word.dataset.kanaFor;", html)
                self.assertIn("${word.dataset.kanaFor}", html)


if __name__ == "__main__":
    unittest.main()
