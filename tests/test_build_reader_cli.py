import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


class BuildReaderCliTests(unittest.TestCase):
    def test_sample_chapter_builds_with_example_template(self):
        from build_reader import build_reader

        with tempfile.TemporaryDirectory() as tmp:
            out = build_reader(
                ROOT / "examples" / "sample-chapter.html",
                Path(tmp) / "sample-reader.html",
                ROOT / "examples" / "reader-template.html",
            )
            page = out.read_text(encoding="utf-8")
        self.assertIn("<title>第一話　雨の日の駅 · 学習リーダー</title>", page)
        self.assertIn('href="https://example.com/my-story/1/"', page)
        self.assertIn('<p id="L1">', page)
        self.assertIn('class="study-word"', page)
        self.assertIn("<rt>あめ</rt>", page)
        self.assertNotIn('class="toc-link"', page)
        self.assertNotIn("library-reader.html", page)


if __name__ == "__main__":
    unittest.main()
