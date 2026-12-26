"""The public Kotodana site: public-domain books only, and no read-aloud.

Voice stays on the offline (local) copy. The online site gets voice only if a
voice good enough to ship exists; the browser's built-in voice is not.
"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SITE = Path(__file__).resolve().parents[1] / "site"
ROOT = SITE.parent
sys.path.insert(0, str(ROOT / "scripts"))

from publish_site import PRIVATE_LINKS, PRIVATE_NAMES_PATH, private_markers, publish, publish_page  # noqa: E402

# A public clone has no list of private names, so only the links are checked there.
PRIVATE_MARKERS = private_markers() if PRIVATE_NAMES_PATH.is_file() else PRIVATE_LINKS


def site_pages() -> list[Path]:
    return sorted(SITE.glob("*.html")) if SITE.is_dir() else []


class PrivateNamesTests(unittest.TestCase):
    def test_a_listed_name_stops_the_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            names = Path(tmp) / "names.txt"
            names.write_text("秘密の本\n\n", encoding="utf-8")
            markers = private_markers(names)
            self.assertEqual(markers, (*PRIVATE_LINKS, "秘密の本"))
            page = Path(tmp) / "a-reader.html"
            page.write_text("<html><head><title>a</title></head><body>秘密の本</body></html>", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "秘密の本"):
                publish_page(page, Path(tmp) / "site", markers)

    def test_no_list_stops_publishing_before_pages_are_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = root / "site" / "wagahai-reader.html"
            old.parent.mkdir()
            old.write_text("old", encoding="utf-8")
            with mock.patch("publish_site.private_markers", side_effect=lambda: private_markers(root / "none.txt")):
                with self.assertRaises(FileNotFoundError):
                    publish(root, root / "site")
            self.assertTrue(old.is_file())

    def test_a_book_that_is_not_built_stops_publishing_before_pages_are_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "site").mkdir()
            (root / "output").mkdir()
            published = [root / "site" / f"{work}-reader.html" for work in ("first", "second")]
            for page in published:
                page.write_text("published", encoding="utf-8")
            (root / "output" / "first-reader.html").write_text(
                "<html><head><title>a</title></head><body></body></html>", encoding="utf-8")
            with mock.patch("publish_site.PUBLIC_WORKS", ("first", "second")), \
                    mock.patch("publish_site.private_markers", return_value=PRIVATE_LINKS):
                with self.assertRaisesRegex(FileNotFoundError, "second-reader.html"):
                    publish(root, root / "site")
            self.assertEqual([page.read_text(encoding="utf-8") for page in published], ["published"] * 2)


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
