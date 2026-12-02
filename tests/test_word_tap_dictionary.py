"""Guards the core feature: tapping or clicking a word opens the dictionary card.

The iPhone bug this protects against: when a hover handler fades in furigana
during a touch, iOS Safari treats the first tap as a "hover" and never fires
the click, so the card does not open. Hover reveals must stay mouse-only.

Checks run on the tracked example template (always), the local page template,
and every built reader page in output/ (when present), so a stale build or a
template edit that drops the fix fails the suite.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = [ROOT / "examples" / "reader-template.html", ROOT / "library-prologue-reader.html"]


def handler_body(html: str, target: str, event: str) -> str:
    """Return the source of `<target>.addEventListener('<event>', ...)`."""
    match = re.search(
        re.escape(target) + r"\.addEventListener\('" + re.escape(event) + r"', \(event\) => \{(.*?)\n\s*\}\);",
        html,
        flags=re.DOTALL,
    )
    if not match:
        raise AssertionError(f"{target} has no '{event}' handler")
    return match.group(1)


def built_reader_pages() -> list[Path]:
    """Reader pages in output/ (local builds) and site/ (the public Kotodana site)."""
    pages = []
    for directory in (ROOT / "output", ROOT / "site"):
        if directory.is_dir():
            pages += [
                path for path in sorted(directory.glob("*.html"))
                if 'id="glossary-card"' in path.read_text(encoding="utf-8")
            ]
    return pages


class WordTapDictionaryContract:
    """Mixin: assertions every reader page must satisfy."""

    def assert_tap_opens_dictionary(self, html: str, name: str) -> None:
        with self.subTest(page=name, check="card markup"):
            self.assertIn('id="glossary-card"', html)
            self.assertIn("#glossary-card", html)

        with self.subTest(page=name, check="tap/click opens the card"):
            click = handler_body(html, "readingArea", "click")
            self.assertIn("studyWordFrom(event.target)", click)
            self.assertIn("openGlossary(word)", click)

        for event in ("pointerover", "pointerout"):
            with self.subTest(page=name, check=f"{event} is mouse-only (iOS first-tap fix)"):
                body = handler_body(html, "readingArea", event)
                guard = "if (event.pointerType !== 'mouse') return;"
                self.assertIn(guard, body)
                self.assertLess(body.index(guard), body.index("studyWordFrom"))

        with self.subTest(page=name, check="openGlossary shows the card"):
            match = re.search(r"const openGlossary = \(word\) => \{(.*?)\n      \};", html, re.DOTALL)
            self.assertIsNotNone(match)
            self.assertIn("glossary.hidden = false;", match.group(1))

        with self.subTest(page=name, check="tap-away closes the card without starting read-aloud"):
            self.assertIn("if (!glossary.hidden && !glossary.contains(event.target)", html)
            if "getElementById('novel-body').addEventListener('click'" in html:
                tts = handler_body(html, "document.getElementById('novel-body')", "click")
                self.assertIn("if (!glossary.hidden) return;", tts)

        with self.subTest(page=name, check="furigana does not stick after a touch"):
            self.assertIn("(lastPointerType !== 'mouse' || !word.matches(':hover'))", html)

        if 'class="toc-link"' in html:
            with self.subTest(page=name, check="目次 opens the library drawer instead of reloading"):
                self.assertIn("const tocLink = document.querySelector('.toc-link');", html)

        with self.subTest(page=name, check="phone layout shows the card as a bottom sheet"):
            self.assertIn("/* mobile-v2 */", html)
            self.assertRegex(html, r"\.glossary-card \{\n\s*inset: auto \.75rem")


class TemplateWordTapTests(WordTapDictionaryContract, unittest.TestCase):
    def test_templates_open_dictionary_on_tap(self):
        found = [path for path in TEMPLATES if path.is_file()]
        self.assertTrue(found, "no reader template found")
        for path in found:
            self.assert_tap_opens_dictionary(path.read_text(encoding="utf-8"), path.name)


class BuiltPagesWordTapTests(WordTapDictionaryContract, unittest.TestCase):
    def test_every_built_reader_page_opens_dictionary_on_tap(self):
        pages = built_reader_pages()
        if not pages:
            self.skipTest("no built reader pages in output/")
        failures = []
        for path in pages:
            try:
                self.assert_tap_opens_dictionary(path.read_text(encoding="utf-8"), path.name)
            except AssertionError as error:
                failures.append(f"{path.name}: {str(error).splitlines()[0]}")
        self.assertFalse(failures, f"{len(failures)} built pages broken, e.g. {failures[:5]}")


if __name__ == "__main__":
    unittest.main()
