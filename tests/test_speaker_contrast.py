"""Speaker names in the game readers stay readable on their cards (>= 4.5:1)."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

try:
    from reader_work import (  # noqa: E402
        GAME1_CARD_BG,
        DARK_CARD_BG,
        MIN_SPEAKER_CONTRAST,
        contrast_ratio,
        readable_speaker_color,
    )
except ImportError:  # the game builders are local-only (gitignored)
    raise unittest.SkipTest("local game builders (scripts/reader_work.py) not present")

SPEAKER_VAR = re.compile(r"--(game1|game2|game3|game4)-[A-Za-z0-9_-]+: (#[0-9a-fA-F]{3,6});")


class ReadableSpeakerColorTests(unittest.TestCase):
    def test_dark_red_on_dark_card_stays_red_and_becomes_readable(self):
        lifted = readable_speaker_color("#800000", DARK_CARD_BG)
        self.assertGreaterEqual(contrast_ratio(lifted, DARK_CARD_BG), MIN_SPEAKER_CONTRAST)
        red, green, blue = (int(lifted[i:i + 2], 16) for i in (1, 3, 5))
        self.assertGreater(red, green + 100)
        self.assertGreater(red, blue + 100)

    def test_passing_colours_are_unchanged(self):
        self.assertEqual(readable_speaker_color("#9898ef", DARK_CARD_BG), "#9898ef")
        self.assertEqual(readable_speaker_color("#800000", GAME1_CARD_BG), "#800000")

    def test_light_card_darkens_instead(self):
        lifted = readable_speaker_color("#ffff00", GAME1_CARD_BG)
        self.assertGreaterEqual(contrast_ratio(lifted, GAME1_CARD_BG), MIN_SPEAKER_CONTRAST)

    def test_non_hex_values_pass_through(self):
        self.assertEqual(readable_speaker_color("var(--accent)", DARK_CARD_BG), "var(--accent)")


class BuiltPagesSpeakerContrastTests(unittest.TestCase):
    def test_every_built_game_page_has_readable_speaker_colours(self):
        output = ROOT / "output"
        pages = sorted(
            [*output.glob("game1-sc*.html"), *output.glob("game2-sce*.html"),
             *output.glob("game3-sce*.html"), *output.glob("game4-act*.html")]
        ) if output.is_dir() else []
        if not pages:
            self.skipTest("no built game pages in output/")
        failures = []
        for path in pages:
            for game, colour in SPEAKER_VAR.findall(path.read_text(encoding="utf-8")):
                background = GAME1_CARD_BG if game == "game1" else DARK_CARD_BG
                if contrast_ratio(colour, background) < MIN_SPEAKER_CONTRAST:
                    failures.append(f"{path.name}: {colour}")
        self.assertFalse(failures, f"{len(failures)} low-contrast speaker colours, e.g. {failures[:5]}")


if __name__ == "__main__":
    unittest.main()
