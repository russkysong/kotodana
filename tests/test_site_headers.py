"""The security header must allow what the published pages load themselves."""
import re
import unittest
from pathlib import Path

SITE = Path(__file__).resolve().parents[1] / "site"


def policy() -> dict[str, list[str]]:
    line = re.search(r"^\s*Content-Security-Policy:\s*(.+)$", (SITE / "_headers").read_text(encoding="utf-8"), re.M)
    return {name: sources for name, *sources in (part.split() for part in line.group(1).split(";") if part.strip())}


class SiteHeaderTests(unittest.TestCase):
    def test_book_pages_may_frame_their_chapters(self):
        framing = [page.name for page in SITE.glob("*-reader.html") if "<iframe" in page.read_text(encoding="utf-8")]
        self.assertTrue(framing, "no book page has a chapter frame")
        self.assertIn("'self'", policy()["frame-src"])
        self.assertIn("'self'", policy()["frame-ancestors"])

    def test_read_aloud_may_play_its_clips(self):
        voiced = [
            page for page in SITE.glob("*-reader.html")
            if re.search(r"const TTS_STATIC_AUDIO = '", page.read_text(encoding="utf-8"))
        ]
        self.assertTrue(voiced, "no page has recorded read-aloud")
        # data: is the silent clip that unlocks audio in Safari; blob: is each recorded sentence.
        self.assertLessEqual({"data:", "blob:"}, set(policy()["media-src"]))


if __name__ == "__main__":
    unittest.main()
