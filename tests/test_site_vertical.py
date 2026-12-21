"""Every book reads vertically, right to left, from one shared layout."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
TEMPLATES = (ROOT / "examples" / "book-reader-template.html", ROOT / "examples" / "reader-template.html")
sys.path.insert(0, str(ROOT / "scripts"))

NOVEL_RULE = re.compile(r"(?<![\w.#-])\.novel\s*\{([^}]*)\}")
ARTICLE = re.compile(r'<article id="reading-area" class="([^"]*)"')
STYLE = re.compile(r"<style>(.*?)</style>", re.S)


def novel_rule(html: str) -> str:
    """The declarations of the first plain `.novel { … }` rule."""
    match = NOVEL_RULE.search(html)
    return match.group(1) if match else ""


def chapter_pages() -> list[Path]:
    from glossary_coverage import book_pages

    return [page for pages in book_pages(SITE).values() for page in pages]


class VerticalLayoutTests(unittest.TestCase):
    def test_templates_lay_the_text_out_vertically(self):
        for template in TEMPLATES:
            with self.subTest(template=template.name):
                rule = novel_rule(template.read_text(encoding="utf-8"))
                self.assertIn("writing-mode: vertical-rl;", rule)
                self.assertIn("overflow-x: auto;", rule)
                self.assertIn("overflow-y: hidden;", rule)

    def test_every_public_book_has_chapter_pages(self):
        from glossary_coverage import book_pages
        from publish_site import PUBLIC_WORKS

        if not SITE.is_dir():
            self.skipTest("no site/ pages")
        pages = book_pages(SITE)
        for work in PUBLIC_WORKS:
            with self.subTest(work=work):
                self.assertTrue(pages[work], "no chapter pages")

    def test_every_chapter_page_is_vertical(self):
        pages = chapter_pages()
        if not pages:
            self.skipTest("no site/ pages")
        styles = set()
        for path in pages:
            html = path.read_text(encoding="utf-8")
            with self.subTest(page=path.name):
                article = ARTICLE.search(html)
                self.assertIsNotNone(article)
                self.assertIn("novel", article.group(1).split())
                self.assertIn("writing-mode: vertical-rl;", novel_rule(html))
                # Nothing on the page turns the story text sideways again; only the
                # chapter links inside it are set horizontally.
                style = "\n".join(STYLE.findall(html))
                horizontal = re.findall(r"([^{}]+)\{[^}]*writing-mode:\s*horizontal-tb", style)
                self.assertEqual([selector.strip() for selector in horizontal], [".novel .chapter-nav"])
                self.assertIn('<span class="tts-sentence" id="L1">', html)
                self.assertIn('<span class="study-word"', html)
            styles.add(STYLE.search(html).group(1))
        # One layout for every book: a page whose main stylesheet differs has drifted from the template.
        self.assertEqual(len(styles), 1)


if __name__ == "__main__":
    unittest.main()
