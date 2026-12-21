import tempfile
import unittest
from pathlib import Path
import sys

from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def plain(markup: str) -> str:
    soup = BeautifulSoup(markup, "html.parser")
    for node in soup.find_all(["rt", "rp"]):
        node.decompose()
    return soup.get_text()


class RashomonSplitTests(unittest.TestCase):
    def test_aozora_html_becomes_one_chapter(self):
        from build_aozora_work import get_work, split_aozora_chapters

        work = get_work("rashomon")
        if not (ROOT / work.source_html).is_file():
            self.skipTest("Aozora source aozora/" + (ROOT / work.source_html).name + " is not in this checkout (aozora/ is gitignored)")
        source = (ROOT / work.source_html).read_text(encoding="shift_jis")
        chapters = split_aozora_chapters(work, source)
        self.assertEqual(len(chapters), 1)
        chapter = chapters[0]
        self.assertEqual(chapter["id"], "01")
        self.assertEqual(chapter["title"], "羅生門")
        self.assertEqual(chapter["output_file"], "rashomon-01-reader.html")
        first = chapter["paragraphs"][0]["sentences"]
        self.assertEqual(plain(first[0]), "ある日の暮方の事である。")
        self.assertEqual(plain(first[1]), "一人の下人が、羅生門の下で雨やみを待っていた。")
        sentences = [s for p in chapter["paragraphs"] for s in p["sentences"]]
        self.assertFalse(any("<rb>" in s for s in sentences))
        self.assertFalse(any('class="gaiji"' in s for s in sentences))
        self.assertFalse(any("底本" in s for s in sentences))
        self.assertFalse(any("［＃" in s for s in sentences))
        self.assertEqual(plain(sentences[-2]), "下人の行方は、誰も知らない。")

    def test_library_and_page_use_aozora_branding_without_tts(self):
        from build_aozora_work import get_work, render_chapter, split_aozora_chapters, write_library
        from build_readers import CoverageReport, load_glossary_store
        from character_names import default_character_names
        from japanese_analyzer import SudachiAnalyzer

        work = get_work("rashomon")
        if not (ROOT / "aozora" / "127_15260.html").is_file():
            self.skipTest("Aozora source aozora/" + (ROOT / "aozora" / "127_15260.html").name + " is not in this checkout (aozora/ is gitignored)")
        source = (ROOT / "aozora" / "127_15260.html").read_text(encoding="shift_jis")
        chapter = split_aozora_chapters(work, source)[0]
        chapter["paragraphs"] = chapter["paragraphs"][:2]
        html = render_chapter(
            ROOT,
            work,
            chapter,
            SudachiAnalyzer(),
            load_glossary_store(ROOT, "rashomon"),
            CoverageReport(),
            default_character_names("rashomon"),
        )
        self.assertIn("<title>羅生門 · 学習リーダー</title>", html)
        self.assertIn("<strong>羅生門</strong>", html)
        self.assertIn("<span>芥川竜之介</span>", html)
        self.assertIn("青空文庫", html)
        self.assertIn(work.source_url, html)
        self.assertIn("const STORAGE_KEY = 'rashomon-forgetful-words-v1'", html)
        self.assertIn("const TTS_ENABLED = false;", html)
        self.assertNotIn('id="tts-play"', html)
        self.assertIn('class="novel rashomon"', html)
        self.assertIn('class="tts-sentence"', html)
        soup = BeautifulSoup(html, "html.parser")
        sentences = [plain(str(node)) for node in soup.select(".tts-sentence")]
        self.assertEqual(sentences[0], "ある日の暮方の事である。")
        self.assertEqual(sentences[1], "一人の下人が、羅生門の下で雨やみを待っていた。")
        self.assertIn('href="rashomon-reader.html"', html)
        self.assertNotIn("data-next-href", html)
        self.assertIn('data-word="下人"', html)
        self.assertNotIn("<rb>", html)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            (tmp_root / "output").mkdir()
            library = write_library(tmp_root, work, [chapter]).read_text(encoding="utf-8")
        self.assertIn("<title>羅生門</title>", library)
        self.assertIn("芥川竜之介", library)
        self.assertIn('href="rashomon-01-reader.html"', library)
        self.assertIn('href="works.html"', library)


if __name__ == "__main__":
    unittest.main()
