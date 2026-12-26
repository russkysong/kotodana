"""Word cards show short English word types; data-pos stays Korean for the glossary scripts."""
import html
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = (ROOT / "examples" / "book-reader-template.html", ROOT / "examples" / "reader-template.html")
# Shown as nothing: "other", bare affixes and auxiliaries have no agreed label.
BLANK = {"기타", "접사", "조동사", "助動詞", "記号", "補助記号", "세계관", "보조", "접속", "연체", "관용"}


def known_types(template: str) -> set[str]:
    table = re.search(r"const WORD_TYPES = \{(.*?)\n      \};", template, re.S).group(1)
    return {name for row in re.findall(r"\[(.*?)\]", table) for name in re.findall(r"'([^']+)'", row)[1:]}


class WordTypeTests(unittest.TestCase):
    def test_templates_share_one_table_and_keep_the_saved_value_korean(self):
        pages = [path.read_text(encoding="utf-8") for path in TEMPLATES]
        self.assertEqual(known_types(pages[0]), known_types(pages[1]))
        for page in pages:
            self.assertIn("pos: word.dataset.pos,", page)

    def test_every_type_in_the_built_pages_is_labelled_or_left_blank_on_purpose(self):
        pages = sorted((ROOT / "site").glob("*.html"))
        if not pages:
            self.skipTest("no built pages")
        known = known_types(TEMPLATES[0].read_text(encoding="utf-8"))
        unknown = set()
        for page in pages:
            for tag in set(re.findall(r'<[^>]*\bdata-pos="[^>]*>', page.read_text(encoding="utf-8"))):
                if 'data-category="name"' in tag:
                    continue
                value = html.unescape(re.search(r'data-pos="([^"]*)"', tag).group(1))
                unknown |= {part for part in re.split(r"[·,\s]+", value) if part} - known - BLANK
        self.assertEqual(unknown, set())


if __name__ == "__main__":
    unittest.main()
