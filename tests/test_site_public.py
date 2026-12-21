"""The public Kotodana site: public-domain books only, and no read-aloud.

Voice stays on the offline (local) copy. The online site gets voice only if a
voice good enough to ship exists; the browser's built-in voice is not.
"""
import unittest
from pathlib import Path

SITE = Path(__file__).resolve().parents[1] / "site"
PRIVATE_MARKERS = ("library-reader", "works.html")


def site_pages() -> list[Path]:
    return sorted(SITE.glob("*.html")) if SITE.is_dir() else []


class PublicSiteTests(unittest.TestCase):
    def setUp(self):
        if not site_pages():
            self.skipTest("no site/ pages")

    def test_read_aloud_only_from_recorded_clips(self):
        # Voice online = clips recorded ahead of time with VOICEVOX, never the
        # browser's built-in voice or an engine on the visitor's computer.
        import json
        import re
        for path in site_pages():
            html = path.read_text(encoding="utf-8")
            with self.subTest(page=path.name):
                if "const TTS_ENABLED = true;" not in html:
                    self.assertNotIn('id="tts-play"', html)
                    self.assertNotIn('class="settings-row tts-settings"', html)
                    continue
                match = re.search(r"const TTS_STATIC_AUDIO = '([^']+)';", html)
                self.assertIsNotNone(match, "voice is on but no recorded clips are set")
                manifest_path = SITE / match.group(1) / "manifest.json"
                if not manifest_path.is_file():
                    self.skipTest(f"recorded clips {match.group(1)} are not in this checkout (site/audio/ is gitignored)")
                manifest = json.loads(manifest_path.read_text())
                for sentence_id in re.findall(r'class="tts-sentence" id="(L\d+)"', html):
                    self.assertIn(sentence_id, manifest)

    def test_no_private_works(self):
        for path in site_pages():
            html = path.read_text(encoding="utf-8")
            with self.subTest(page=path.name):
                self.assertEqual([m for m in PRIVATE_MARKERS if m in html], [])

    def test_shelf_links_resolve(self):
        import re
        for path in site_pages():
            html = path.read_text(encoding="utf-8")
            for href in re.findall(r'(?:href|src)="([^"#:]+\.(?:html|txt|svg))"', html):
                with self.subTest(page=path.name, href=href):
                    self.assertTrue((SITE / href.lstrip("/")).is_file())

    def test_no_word_notebook_online(self):
        # The word notebook stays on the offline copy; online it is hidden.
        for path in site_pages():
            html = path.read_text(encoding="utf-8")
            if 'id="open-notebook"' in html:
                with self.subTest(page=path.name):
                    self.assertIn("#open-notebook, #save-word, #mark-known { display: none !important; }", html)

    def test_no_internal_labels_online(self):
        for path in site_pages():
            html = path.read_text(encoding="utf-8")
            with self.subTest(page=path.name):
                self.assertNotIn("学習リーダー</title>", html)
                if 'id="glossary-source"' in html:
                    self.assertIn("#glossary-source { display: none !important; }", html)

    def test_menus_are_english(self):
        # English menus; Korean only for meanings, Japanese only for the book.
        import re
        hangul = re.compile(r"[\uac00-\ud7a3]")
        for path in site_pages():
            html = path.read_text(encoding="utf-8")
            chrome = re.sub(r'<article id="reading-area".*?</article>', "", html, flags=re.S)
            chrome = re.sub(r"<script>.*?</script>", "", chrome, flags=re.S)
            # The word notebook is hidden online, so its Korean labels do not show.
            chrome = re.sub(r'<dialog id="notebook".*?</dialog>', "", chrome, flags=re.S)
            chrome = re.sub(r'<div class="glossary-actions">.*?</div>', "", chrome, flags=re.S)
            labels = re.findall(r">([^<>]+)<", chrome) + re.findall(r'aria-label="([^"]+)"', chrome)
            with self.subTest(page=path.name):
                self.assertEqual([s for s in labels if hangul.search(s)], [])

    def test_404_page_exists(self):
        # Without it, Pages serves the shelf for unknown paths with status 200.
        self.assertTrue((SITE / "404.html").is_file())


if __name__ == "__main__":
    unittest.main()


ROOT = SITE.parent
# Spelled in parts so this file passes its own check.
GAME_NAMES = ("re" + "zero", "リゼ" + "ロ")


class PublicKitTests(unittest.TestCase):
    def test_kit_files_do_not_name_the_game(self):
        paths = [
            ROOT / "README.md",
            ROOT / "scripts" / "glossary_verified_ko.json",
            *sorted((ROOT / "scripts").glob("*.py")),
            *sorted((ROOT / "examples").glob("*.html")),
            *sorted((ROOT / "tests").glob("*.py")),
            *site_pages(),
        ]
        for path in paths:
            text = path.read_text(encoding="utf-8").lower()
            for name in GAME_NAMES:
                with self.subTest(file=str(path.relative_to(ROOT)), name=name):
                    self.assertNotIn(name, text)
