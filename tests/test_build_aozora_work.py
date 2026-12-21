import sys
import unittest
from pathlib import Path

from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def plain(markup: str) -> str:
    soup = BeautifulSoup(markup, "html.parser")
    for node in soup.find_all(["rt", "rp"]):
        node.decompose()
    return soup.get_text()


def headings(chapter) -> list[str]:
    return [
        plain(str(paragraph["heading"]))
        for paragraph in chapter["paragraphs"]
        if isinstance(paragraph, dict) and "heading" in paragraph
    ]


def split(work_id: str):
    from build_aozora_work import get_work, split_aozora_chapters

    work = get_work(work_id)
    if not (ROOT / work.source_html).is_file():
        raise unittest.SkipTest(f"Aozora source {work.source_html} is not in this checkout (aozora/ is gitignored)")
    source = (ROOT / work.source_html).read_text(encoding="shift_jis")
    return work, split_aozora_chapters(work, source)


class YabunonakaSplitTests(unittest.TestCase):
    def test_one_page_with_seven_internal_headings(self):
        work, chapters = split("yabunonaka")
        self.assertEqual(len(chapters), 1)
        chapter = chapters[0]
        self.assertEqual(chapter["id"], "01")
        self.assertEqual(chapter["title"], "藪の中")
        self.assertEqual(chapter["output_file"], "yabunonaka-01-reader.html")
        found = headings(chapter)
        self.assertEqual(len(found), 7)
        self.assertEqual(found[0], "検非違使に問われたる木樵りの物語")
        self.assertEqual(found[-1], "巫女の口を借りたる死霊の物語")
        self.assertEqual(found, list(work.internal_headings))
        first = chapter["paragraphs"][1]["sentences"]
        self.assertTrue(plain(first[0]).startswith("さようでございます"))


class RondontoSplitTests(unittest.TestCase):
    def test_one_page_without_internal_headings(self):
        work, chapters = split("rondonto")
        self.assertEqual(len(chapters), 1)
        chapter = chapters[0]
        self.assertEqual(chapter["id"], "01")
        self.assertEqual(chapter["title"], "倫敦塔")
        self.assertEqual(chapter["output_file"], "rondonto-01-reader.html")
        self.assertEqual(headings(chapter), [])
        sentences = [s for p in chapter["paragraphs"] for s in p["sentences"]]
        self.assertEqual(plain(sentences[0]), "二年の留学中ただ一度倫敦塔を見物した事がある。")
        self.assertFalse(any("底本" in s for s in sentences))


class IneiRaisanSplitTests(unittest.TestCase):
    def test_one_page_keeps_circle_section_breaks(self):
        work, chapters = split("inei-raisan")
        self.assertEqual(len(chapters), 1)
        chapter = chapters[0]
        self.assertEqual(chapter["id"], "01")
        self.assertEqual(chapter["title"], "陰翳礼讃")
        self.assertEqual(chapter["output_file"], "inei-raisan-01-reader.html")
        self.assertEqual(headings(chapter), [])
        breaks = [
            p for p in chapter["paragraphs"]
            if plain(" ".join(p.get("sentences", []))) == "○"
        ]
        self.assertEqual(len(breaks), 16)
        sentences = [s for p in chapter["paragraphs"] for s in p["sentences"]]
        self.assertEqual(plain(sentences[0]), "○")
        self.assertTrue(plain(sentences[1]).startswith("今日、普請道楽の人が"))
        self.assertFalse(any("底本" in s for s in sentences))


class ChaNoHonSplitTests(unittest.TestCase):
    def test_eight_pages_chapters_then_notes(self):
        work, chapters = split("cha-no-hon")
        self.assertEqual(len(chapters), 8)
        titles = [chapter["title"] for chapter in chapters]
        self.assertEqual(titles, list(work.chapter_titles))
        self.assertEqual(titles[0], "第一章　人情の碗")
        self.assertEqual(titles[-1], "注")
        self.assertNotIn("目次", titles)
        self.assertEqual(chapters[0]["output_file"], "cha-no-hon-01-reader.html")
        self.assertEqual(chapters[-1]["output_file"], "cha-no-hon-08-reader.html")
        for chapter in chapters:
            self.assertEqual(headings(chapter), [])
            self.assertTrue(chapter["paragraphs"])


class BotchanSplitTests(unittest.TestCase):
    def test_eleven_pages_one_per_chapter(self):
        work, chapters = split("botchan")
        self.assertEqual(len(chapters), 11)
        titles = [chapter["title"] for chapter in chapters]
        self.assertEqual(titles, list(work.chapter_titles))
        self.assertEqual(titles[0], "一")
        self.assertEqual(titles[-1], "十一")
        self.assertEqual(chapters[0]["output_file"], "botchan-01-reader.html")
        self.assertEqual(chapters[-1]["output_file"], "botchan-11-reader.html")
        first = chapters[0]["paragraphs"][0]["sentences"]
        self.assertTrue(plain(first[0]).startswith("親譲りの無鉄砲で"))


class KokoroSplitTests(unittest.TestCase):
    def test_three_parts_become_ten_even_pages(self):
        work, chapters = split("kokoro")
        self.assertEqual(len(chapters), 10)
        titles = [chapter["title"] for chapter in chapters]
        self.assertEqual(titles[0], "上 一〜十二")
        self.assertEqual(titles[-1], "下 四十六〜五十六")
        self.assertEqual(
            titles,
            [
                "上 一〜十二", "上 十三〜二十四", "上 二十五〜三十六",
                "中 一〜九", "中 十〜十八",
                "下 一〜十二", "下 十三〜二十三", "下 二十四〜三十四",
                "下 三十五〜四十五", "下 四十六〜五十六",
            ],
        )
        self.assertEqual(chapters[0]["output_file"], "kokoro-01-reader.html")
        self.assertEqual(chapters[-1]["output_file"], "kokoro-10-reader.html")
        for chapter in chapters:
            found = headings(chapter)
            self.assertLessEqual(len(found), 12)
            self.assertTrue(found)
        self.assertEqual(headings(chapters[0])[0], "一")
        self.assertEqual(headings(chapters[0])[-1], "十二")
        self.assertEqual(headings(chapters[-1])[0], "四十六")
        self.assertEqual(headings(chapters[-1])[-1], "五十六")
        total_sections = sum(len(headings(chapter)) for chapter in chapters)
        self.assertEqual(total_sections, 110)


if __name__ == "__main__":
    unittest.main()
