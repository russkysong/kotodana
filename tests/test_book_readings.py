"""Words with several readings, checked in the published books where the sentence decides."""
import json
from functools import lru_cache
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

SITE = Path(__file__).resolve().parents[1] / "site"

# (page, sentence, word as written, its readings in order, a Korean meaning its card must show)
READINGS = [
    ("wagahai-04", "L355", "一日", ["いちにち"], "하루"),
    ("wagahai-06", "L128", "一日", ["いちにち"], "하루"),
    ("wagahai-07", "L381", "一日", ["いちにち"], "하루"),
    ("wagahai-08", "L239", "一日", ["いちにち"], "하루"),
    ("wagahai-01", "L235", "一日", ["ついたち"], "(그달의) 초하루"),
    ("kokoro-10", "L285", "止め", ["やめ"], "그만두다"),
    ("kokoro-10", "L284", "止め", ["やめ", "やめ"], "그만두다"),
    ("kokoro-09", "L292", "止め", ["やめ"] * 4, "그만두다"),
    ("inei-raisan-01", "L386", "止め", ["やめ"], "그만두다"),
    ("kokoro-02", "L349", "止める", ["とめる"], "말리다"),
    ("wagahai-04", "L50", "額", ["ひたい"], "이마"),
    ("wagahai-02", "L601", "三十分", ["さんじっぷん"], "30분"),
    ("wagahai-11", "L468", "本", ["ぼん"], "…개"),
    ("wagahai-06", "L25", "本", ["ほん", "ほん"], "…개"),
    ("wagahai-07", "L387", "人", ["じん", "じん"], "…인 (그 나라·분야 사람)"),
    ("kokoro-02", "L150", "人", ["ひと"], "사람"),
    ("wagahai-10", "L255", "中", ["じゅう"], "온 …"),
    ("wagahai-10", "L61", "中", ["なか"], "안"),
    ("wagahai-07", "L53", "風", ["ふう"], "모양"),
    ("wagahai-05", "L473", "風", ["かぜ"], "바람"),
    ("kokoro-10", "L401", "外", ["ほか", "ほか"], "그 외"),
    ("botchan-11", "L103", "今日", ["きょう"], "오늘"),
    ("cha-no-hon-03", "L147", "魚", ["うお", "うお"], "물고기"),
    ("wagahai-06", "L210", "入り", ["いり"], "(마음에) 들다"),
    ("wagahai-07", "L251", "気に入れ", ["きにいれ"], "마음에 들다"),
    ("kokoro-06", "L344", "入り", ["いり"], "(마음에) 들다"),
    ("wagahai-02", "L598", "宜しゅう", ["よろしゅう"], "좋다"),
    ("rashomon-01", "L49", "分", ["ぷん"], "분 (시간)"),
    ("rondonto-01", "L332", "一分", ["いちぶ"], "한 푼 (길이 단위, 약 3mm)"),
]


def _hiragana(text):
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in text)


@lru_cache(maxsize=None)
def page(name):
    path = SITE / f"{name}-reader.html"
    if not path.is_file():
        pytest.skip("no site/ pages")
    return BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")


@pytest.mark.parametrize("name, sentence, word, readings, meaning", READINGS)
def test_furigana_and_card_agree(name, sentence, word, readings, meaning):
    found = page(name).find(id=sentence).select(f'[data-word="{word}"]')
    assert [span["data-reading"] for span in found] == readings
    for span, reading in zip(found, readings):
        assert meaning in json.loads(span["data-meanings-ko"])
        # Kana already in the text (やめ over 止め) is not repeated in the furigana.
        shown = "".join(rt.get_text() for rt in span.select("rt"))
        assert shown and reading.startswith(shown)


def test_a_reading_ends_in_the_kana_the_word_ends_in():
    # 馳け出して once showed かけだす, the dictionary form, over 馳け出し.
    pages = sorted(SITE.glob("*-[0-9]*-reader.html"))
    if not pages:
        pytest.skip("no site/ pages")
    wrong = set()
    for path in pages:
        for word in BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser").select("[data-reading]"):
            surface, reading = _hiragana(word["data-word"]), _hiragana(word["data-reading"])
            if "ぁ" <= surface[-1] <= "ゖ" and reading and reading[-1] != surface[-1]:
                wrong.add((path.name, word["data-word"], word["data-reading"]))
    assert not wrong
