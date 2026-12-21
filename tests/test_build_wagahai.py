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


class WagahaiSplitTests(unittest.TestCase):
    def test_aozora_html_splits_into_eleven_chapters(self):
        from build_wagahai import CHAPTER_TITLES, SOURCE_HTML, split_aozora_chapters

        if not (ROOT / SOURCE_HTML).is_file():
            self.skipTest("Aozora source aozora/" + (ROOT / SOURCE_HTML).name + " is not in this checkout (aozora/ is gitignored)")
        source = (ROOT / SOURCE_HTML).read_text(encoding="utf-8")
        chapters = split_aozora_chapters(source)
        self.assertEqual([chapter["title"] for chapter in chapters], list(CHAPTER_TITLES))
        self.assertEqual(chapters[0]["id"], "01")
        self.assertEqual(chapters[0]["output_file"], "wagahai-01-reader.html")
        self.assertEqual(chapters[10]["id"], "11")
        first = chapters[0]["paragraphs"][0]["sentences"]
        self.assertEqual(plain(first[0]), "吾輩は猫である。")
        self.assertEqual(plain(first[1]), "名前はまだ無い。")
        self.assertFalse(any("<rb>" in sentence for paragraph in chapters[0]["paragraphs"] for sentence in paragraph["sentences"]))
        self.assertFalse(any('class="gaiji"' in sentence for paragraph in chapters[0]["paragraphs"] for sentence in paragraph["sentences"]))
        self.assertFalse(any("底本" in sentence for paragraph in chapters[10]["paragraphs"] for sentence in paragraph["sentences"]))
        self.assertFalse(any("［＃" in sentence for paragraph in chapters[0]["paragraphs"] for sentence in paragraph["sentences"]))
        self.assertTrue(
            any(sentence.startswith("「") for paragraph in chapters[0]["paragraphs"] for sentence in paragraph["sentences"])
        )

    def test_sentences_stay_inside_quotes_and_split_after_periods(self):
        from build_wagahai import split_sentences, visible_length, MAX_SENTENCE_CHARS

        quoted = split_sentences("前の文である。「今日は晴れだ。」と主人は云った。あとが続く。")
        self.assertEqual(quoted[0], "前の文である。")
        self.assertEqual(quoted[1], "「今日は晴れだ。」と主人は云った。")
        self.assertEqual(quoted[2], "あとが続く。")
        long = "あいう、" * 120 + "。"
        parts = split_sentences(long)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(visible_length(part) <= MAX_SENTENCE_CHARS + 10 for part in parts))

    def test_library_and_chapter_use_aozora_branding(self):
        from build_readers import CoverageReport, load_glossary_store, load_old_spellings
        from build_wagahai import SOURCE_URL, render_chapter, split_aozora_chapters, write_library
        from character_names import character_name_notes, default_character_names
        from japanese_analyzer import SudachiAnalyzer

        if not (ROOT / "aozora" / "789_14547.html").is_file():
            self.skipTest("Aozora source aozora/" + (ROOT / "aozora" / "789_14547.html").name + " is not in this checkout (aozora/ is gitignored)")
        source = (ROOT / "aozora" / "789_14547.html").read_text(encoding="utf-8")
        chapter = split_aozora_chapters(source)[0]
        chapter["paragraphs"] = chapter["paragraphs"][:2]
        store = load_glossary_store(ROOT, "wagahai")
        store.name_notes = character_name_notes("wagahai")
        store.curated_names = True
        store.old_spellings = load_old_spellings("wagahai")
        html = render_chapter(
            ROOT,
            chapter,
            SudachiAnalyzer(),
            store,
            CoverageReport(),
            default_character_names("wagahai"),
            {"output_file": "wagahai-02-reader.html", "title": "二"},
        )
        self.assertIn("<title>吾輩は猫である　一 · 学習リーダー</title>", html)
        self.assertIn("<strong>吾輩は猫である</strong>", html)
        self.assertIn("<span>夏目漱石</span>", html)
        self.assertIn("青空文庫", html)
        self.assertIn(SOURCE_URL, html)
        self.assertIn("const STORAGE_KEY = 'wagahai-forgetful-words-v1'", html)
        self.assertIn("const TTS_RATE_KEY = 'wagahai-tts-rate-v1'", html)
        self.assertIn("const TTS_SINGLE_SPEAKER = true;", html)
        self.assertIn("const TTS_ENABLED = true;", html)
        self.assertIn('class="novel wagahai"', html)
        self.assertIn("writing-mode: vertical-rl", html)
        self.assertIn('class="tts-sentence"', html)
        soup = BeautifulSoup(html, "html.parser")
        sentences = [plain(str(node)) for node in soup.select(".tts-sentence")]
        self.assertEqual(sentences[0], "吾輩は猫である。")
        self.assertEqual(sentences[1], "名前はまだ無い。")
        self.assertGreater(len(soup.select("#novel-body > p")[0].select(".tts-sentence")), 1)
        self.assertIn('href="wagahai-reader.html"', html)
        self.assertIn('data-next-href="wagahai-02-reader.html"', html)
        self.assertIn('data-next-label="二"', html)
        self.assertIn('id="tts-play"', html)
        self.assertIn('data-word="吾輩"', html)
        self.assertIn('data-category="name"', html)
        self.assertIn("이 소설의 화자인 이름 없는 고양이", html)
        self.assertIn('data-pos="등장인물"', html)
        self.assertIn("吾輩は猫である", BeautifulSoup(html, "html.parser").select_one("#novel-body").get_text())
        self.assertNotIn("<rb>", html)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            (tmp_root / "output").mkdir()
            library = write_library(tmp_root, [chapter]).read_text(encoding="utf-8")
        self.assertIn("<title>吾輩は猫である</title>", library)
        self.assertIn("夏目漱石", library)
        self.assertIn('href="wagahai-01-reader.html"', library)
        self.assertIn('href="works.html"', library)
        self.assertIn('id="library-backdrop"', library)
        self.assertIn("color-mix(in srgb, var(--rail) 72%, transparent)", library)
        self.assertIn("--header-offset: 4.15rem", library)


if __name__ == "__main__":
    unittest.main()
