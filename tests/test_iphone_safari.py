import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = [
    path
    for path in [*sorted((ROOT / "examples").glob("*template.html")), *sorted((ROOT / "site").glob("*.html"))]
    if "const playClip" in path.read_text(encoding="utf-8")
]


class IphoneSafariTests(unittest.TestCase):
    def test_pages_are_found(self):
        self.assertGreater(len(PAGES), 2)

    def test_missing_speech_event_target_cannot_stop_the_page_script(self):
        for path in PAGES:
            with self.subTest(page=path.name):
                self.assertNotIn("speechSynthesis.addEventListener", path.read_text(encoding="utf-8"))

    def test_clips_are_fetched_whole_and_share_one_player(self):
        for path in PAGES:
            with self.subTest(page=path.name):
                html = path.read_text(encoding="utf-8")
                self.assertIn("await fetch(`${TTS_STATIC_AUDIO}${block.id}.m4a`)", html)
                self.assertIn("const audio = ttsPlayer || new Audio();", html)
                self.assertNotIn("requestAnimationFrame(tick)", html)

    def test_words_are_not_layers_and_the_card_opens_without_a_full_layout(self):
        for path in PAGES:
            with self.subTest(page=path.name):
                html = path.read_text(encoding="utf-8")
                self.assertIn(".novel :is(.study-word, .reference-word, .character-name, ruby) { position: static; }", html)
                self.assertIn(".glossary-card[hidden] { display: block; visibility: hidden; }", html)

    def test_player_icons_are_drawn_not_emoji(self):
        for path in PAGES:
            with self.subTest(page=path.name):
                html = path.read_text(encoding="utf-8")
                self.assertNotIn("⏸", html)
                self.assertIn("#tts-play.is-playing::before", html)


if __name__ == "__main__":
    unittest.main()
