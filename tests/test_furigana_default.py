"""Furigana starts hidden and shows on hover or tap; showing it by level is opt-in."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "examples" / "reader-template.html"
SITE = ROOT / "site"


class FuriganaDefaultTests(unittest.TestCase):
    def assert_defaults_to_hidden(self, html: str, name: str):
        self.assertIn("const FURIGANA_LEVELS = ['off', 'tough', 'medium', 'okay', 'all'];", html, name)
        self.assertIn("let furiganaLevel = 'off';", html, name)
        self.assertIn("localStorage.getItem(FURIGANA_KEY) || 'off'", html, name)
        self.assertIn("FURIGANA_LEVELS.includes(level) ? level : 'off'", html, name)
        self.assertIn('data-furigana="off"', html, name)
        self.assertIn('html[data-furigana="all"]', html, name)
        self.assertNotIn("study-furigana-level-v1", html, name)
        self.assertNotIn("study-furigana-level-v2", html, name)
        # No rule may force readings visible for the off level.
        self.assertNotIn('data-furigana="off"]', html, name)
        # Words still start hidden and reveal on hover or tap.
        self.assertIn(".study-word rt {", html, name)
        self.assertIn(".study-word.is-reading-visible rt", html, name)

    def test_template_defaults_to_hidden(self):
        self.assert_defaults_to_hidden(TEMPLATE.read_text(encoding="utf-8"), TEMPLATE.name)

    def test_published_pages_default_to_hidden(self):
        pages = [
            page for page in sorted(SITE.glob("*-reader.html"))
            if "study-furigana-level-" in page.read_text(encoding="utf-8")
        ]
        self.assertTrue(pages, "no published reader page carries the furigana setting")
        for page in pages:
            with self.subTest(page=page.name):
                self.assert_defaults_to_hidden(page.read_text(encoding="utf-8"), page.name)


if __name__ == "__main__":
    unittest.main()
