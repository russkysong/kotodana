"""Literal Korean readings of kanji words (한자음) shown in the word card."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from hanja_ko import hanja_reading  # noqa: E402


class HanjaReadingTests(unittest.TestCase):
    def test_compounds(self):
        cases = {"土産": "토산", "昨今": "작금", "今月": "금월", "先生": "선생", "歴史": "역사"}
        for word, korean in cases.items():
            self.assertEqual(hanja_reading(word), korean, word)

    def test_initial_sound_law(self):
        for word, korean in {"来月": "내월", "理由": "이유", "女子": "여자", "労働": "노동", "楽園": "낙원"}.items():
            self.assertEqual(hanja_reading(word), korean, word)

    def test_japanese_forms_use_korean_standard_readings(self):
        for word, korean in {"円": "원", "欠席": "결석", "芸術": "예술", "読書": "독서", "金": "금", "行": "행"}.items():
            self.assertEqual(hanja_reading(word), korean, word)

    def test_sound_rules_inside_words(self):
        self.assertEqual(hanja_reading("比率"), "비율")
        self.assertEqual(hanja_reading("確率"), "확률")
        self.assertEqual(hanja_reading("不足"), "부족")
        self.assertEqual(hanja_reading("不安"), "불안")

    def test_kana_splits_runs_and_kana_only_is_empty(self):
        self.assertEqual(hanja_reading("床の間"), "상 · 간")
        self.assertEqual(hanja_reading("打つ"), "타")
        self.assertEqual(hanja_reading("人々"), "인인")
        self.assertEqual(hanja_reading("そっち"), "")


if __name__ == "__main__":
    unittest.main()
