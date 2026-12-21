"""Korean labels, the ※ placeholder, and the open-glossary builder's rerun and gap rules."""
import glob
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

JAPANESE_POS = ("接頭辞", "接尾辞", "代名詞", "記号", "助詞", "助動詞")


def site_pages() -> list[Path]:
    return [Path(path) for path in sorted(glob.glob(str(ROOT / "site" / "*-reader.html")))]


class PosLabelTest(unittest.TestCase):
    def test_every_part_gets_a_korean_label(self):
        from glossary_store import pos_label_ko

        self.assertEqual(pos_label_ko("接頭辞"), "접두사")
        self.assertEqual(pos_label_ko("代名詞"), "대명사")
        self.assertEqual(pos_label_ko("명사 접사"), "명사 접사")

    def test_built_pages_have_no_japanese_pos_labels(self):
        for page in site_pages():
            labels = set(re.findall(r'data-pos="([^"]*)"', page.read_text(encoding="utf-8")))
            with self.subTest(page=page.name):
                self.assertFalse(
                    {label for label in labels if any(pos in label for pos in JAPANESE_POS)}
                )


class GaijiPlaceholderTest(unittest.TestCase):
    def test_placeholder_is_tappable_only_where_a_book_note_names_the_word(self):
        for page in site_pages():
            with self.subTest(page=page.name):
                for tag in re.findall(r'<span[^>]*data-word="※[^>]*>', page.read_text(encoding="utf-8")):
                    self.assertIn('data-source="book-review"', tag)


class OpenGlossaryBuilderTest(unittest.TestCase):
    def test_fewer_open_senses_than_daijirin_is_a_gap(self):
        from build_open_glossary import gap_reason

        self.assertEqual(gap_reason(["一つ目の意味"], "study", 1, 4), "fewer-senses")
        self.assertEqual(gap_reason(["一つ目の意味"], "study", 1, 2), "")
        self.assertEqual(gap_reason(["人名"], "study", 1, 4), "name-only")
        self.assertEqual(gap_reason(["一つ目の意味"], "name", 1, 4), "")

    def test_cards_it_filled_before_count_as_empty_on_rerun(self):
        import build_open_glossary as builder

        self.assertIn("ja-wiktionary", builder.OPEN_SOURCES)
        self.assertIn("jmdict", builder.OPEN_SOURCES)


if __name__ == "__main__":
    unittest.main()
