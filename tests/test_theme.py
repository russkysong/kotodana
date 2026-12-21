"""Daylight paper is the default look; dark is the reader's own choice in Settings."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
TEMPLATES = (ROOT / "examples" / "book-reader-template.html", ROOT / "examples" / "reader-template.html")
sys.path.insert(0, str(ROOT / "scripts"))

from game_library import THEME_SCRIPT, render_game_library  # noqa: E402

DAYLIGHT = {
    "paper": "#e9e4d8", "surface": "#f2eee5", "ink": "#26231f",
    "muted": "#6d675d", "line": "#d6cfc0", "accent": "#2f4f8f",
}
MIN_CONTRAST = 4.5
CARD_TINT = 0.09


def colours(html: str, selector: str) -> dict[str, str]:
    block = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", html).group(1)
    return dict(re.findall(r"--([a-z-]+): (#[0-9a-f]{3,6});", block))


def channels(colour: str) -> list[float]:
    return [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]


def mix(front: str, back: str, share: float) -> str:
    pairs = zip(channels(front), channels(back))
    return "#" + "".join(f"{round((f * share + b * (1 - share)) * 255):02x}" for f, b in pairs)


def contrast(first: str, second: str) -> float:
    def luminance(colour: str) -> float:
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels(colour)]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def library_page() -> str:
    return render_game_library(
        title="本", last_reader_key="book-last-reader-v1", loaded_part_id="01",
        parts=[{"id": "01", "label": "一", "output_file": "book-01-reader.html"}],
    )


def book_pages() -> list[Path]:
    return sorted(SITE.glob("*-reader.html")) if SITE.is_dir() else []


class ThemeTests(unittest.TestCase):
    def assert_light_unless_chosen(self, html: str):
        self.assertNotIn("prefers-color-scheme", html)
        self.assertIn(THEME_SCRIPT, html)
        self.assertLess(html.index(THEME_SCRIPT), html.index("<style>"), "the theme must be set before the page paints")
        light = re.search(r":root \{([^}]*)\}", html).group(1)
        self.assertIn("color-scheme: light;", light)
        self.assertIn(':root[data-theme="dark"] {', html)

    def test_only_a_saved_dark_choice_turns_the_page_dark(self):
        self.assertIn("localStorage.getItem('study-theme-v1') === 'dark' ? 'dark' : 'light'", THEME_SCRIPT)
        self.assertNotIn("matchMedia", THEME_SCRIPT)

    def test_templates_default_to_daylight_paper(self):
        for template in TEMPLATES:
            with self.subTest(template=template.name):
                html = template.read_text(encoding="utf-8")
                self.assert_light_unless_chosen(html)
                light = colours(html, ":root")
                self.assertEqual({name: light[name] for name in DAYLIGHT}, DAYLIGHT)

    def test_contents_page_follows_the_same_choice(self):
        html = library_page()
        self.assert_light_unless_chosen(html)
        light = colours(html, ":root")
        self.assertEqual(
            (light["rail"], light["rail-raised"], light["ink"], light["line"], light["bookmark"]),
            tuple(DAYLIGHT[name] for name in ("paper", "surface", "ink", "line", "accent")),
        )

    def test_settings_switch_saves_the_choice_the_page_reads_on_load(self):
        for template in TEMPLATES:
            with self.subTest(template=template.name):
                html = template.read_text(encoding="utf-8")
                panel = html[html.index('id="reader-settings-panel"'):html.index("<!-- /reader-toolbar -->")]
                self.assertEqual(re.findall(r'data-theme-choice="(\w+)"', panel), ["light", "dark"])
                self.assertIn("localStorage.setItem('study-theme-v1', button.dataset.themeChoice)", html)

    def test_every_published_book_page_has_the_theme(self):
        pages = book_pages()
        if not pages:
            self.skipTest("no site/ pages")
        for page in pages:
            with self.subTest(page=page.name):
                html = page.read_text(encoding="utf-8")
                self.assert_light_unless_chosen(html)
                if 'id="reader-settings-panel"' in html:
                    self.assertIn('<span class="settings-label">Theme</span>', html)
                    self.assertIn('data-theme-choice="light" aria-pressed="false">Light</button>', html)
                    self.assertIn('data-theme-choice="dark" aria-pressed="false">Dark</button>', html)

    def test_shelf_and_missing_page_share_the_paper(self):
        for name in ("index.html", "404.html"):
            path = SITE / name
            if not path.is_file():
                self.skipTest("no site/ pages")
            with self.subTest(page=name):
                shelf = colours(path.read_text(encoding="utf-8"), ":root")
                self.assertEqual([shelf[name] for name in ("paper", "ink", "accent")], [DAYLIGHT[name] for name in ("paper", "ink", "accent")])
                for text in ("ink", "muted", "accent"):
                    self.assertGreaterEqual(contrast(shelf[text], shelf["paper"]), MIN_CONTRAST, text)


class ThemeContrastTests(unittest.TestCase):
    def test_reader_text_is_readable_in_both_themes(self):
        html = TEMPLATES[0].read_text(encoding="utf-8")
        light = colours(html, ":root")
        for theme, tokens in (("light", light), ("dark", light | colours(html, ':root[data-theme="dark"]'))):
            note = mix(tokens["accent"], tokens["surface"], CARD_TINT)
            pairs = [
                ("ink", tokens["paper"]), ("ink", tokens["surface"]), ("ink", note),
                ("accent", tokens["paper"]), ("accent", tokens["surface"]),
                ("muted", tokens["surface"]), ("muted-on-paper", tokens["paper"]),
            ]
            for text, background in pairs:
                with self.subTest(theme=theme, text=text, background=background):
                    self.assertGreaterEqual(contrast(tokens[text], background), MIN_CONTRAST)

    def test_contents_text_is_readable_in_both_themes(self):
        html = library_page()
        light = colours(html, ":root")
        for theme, tokens in (("light", light), ("dark", light | colours(html, ':root[data-theme="dark"]'))):
            for text, background in (("ink", "rail"), ("ink", "rail-raised"), ("muted", "rail"), ("bookmark", "rail")):
                with self.subTest(theme=theme, text=text, background=background):
                    self.assertGreaterEqual(contrast(tokens[text], tokens[background]), MIN_CONTRAST)


if __name__ == "__main__":
    unittest.main()
