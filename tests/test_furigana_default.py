"""Furigana starts on the hardest words only (tough); lower levels and off are opt-in."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "examples" / "reader-template.html"
SITE = ROOT / "site"


class FuriganaDefaultTests(unittest.TestCase):
    def assert_defaults_to_tough(self, html: str, name: str):
        self.assertIn("const FURIGANA_LEVELS = ['off', 'tough', 'medium', 'okay'];", html, name)
        self.assertIn("let furiganaLevel = 'tough';", html, name)
        self.assertIn("localStorage.getItem(FURIGANA_KEY) || 'tough'", html, name)
        self.assertIn("FURIGANA_LEVELS.includes(level) ? level : 'tough'", html, name)
        self.assertIn('data-furigana="off"', html, name)
        self.assertNotIn("study-furigana-level-v1", html, name)
        # No rule may force readings visible for the off level.
        self.assertNotIn('data-furigana="off"]', html, name)
        # Words still start hidden and reveal on hover or tap.
        self.assertIn(".study-word rt {", html, name)
        self.assertIn(".study-word.is-reading-visible rt", html, name)

    def test_template_defaults_to_tough(self):
        self.assert_defaults_to_tough(TEMPLATE.read_text(encoding="utf-8"), TEMPLATE.name)

    def test_published_pages_default_to_tough(self):
        pages = [
            page for page in sorted(SITE.glob("*-reader.html"))
            if "study-furigana-level-v2" in page.read_text(encoding="utf-8")
        ]
        self.assertTrue(pages, "no published reader page carries the furigana setting")
        for page in pages:
            with self.subTest(page=page.name):
                self.assert_defaults_to_tough(page.read_text(encoding="utf-8"), page.name)


if __name__ == "__main__":
    unittest.main()
