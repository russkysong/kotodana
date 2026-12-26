"""The read-aloud says the furigana on the page. No voice engine is needed here."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from make_static_audio import sentence_parts, sentences  # noqa: E402
from spoken_text import misread_words, spoken_text  # noqa: E402


def engine(answers):
    return lambda text: answers[text]


def test_only_the_misread_word_is_respelled():
    parts = [("この", None), ("小供", "こども"), ("と", None), ("寝", "ね"), ("る", None)]
    voice = engine({"この小供と寝る": "コノショオキョオトネル", "このこどもと寝る": "コノコドモトネル"})
    assert spoken_text(parts, voice) == ("このこどもと寝る", [])


def test_a_sentence_read_as_printed_keeps_its_text():
    parts = [("学校", "がっこう"), ("へ行く", None)]
    assert spoken_text(parts, engine({"学校へ行く": "ガッコオエイク"})) == ("学校へ行く", [])


def test_katakana_is_tried_when_hiragana_is_misread():
    parts = [("母", "はは"), ("は", None)]
    voice = engine({"母は": "ボワ", "ははは": "ワハワ", "ハハは": "ハハワ"})
    assert spoken_text(parts, voice) == ("ハハは", [])


def test_the_next_word_is_respelled_too_when_that_is_what_it_takes():
    parts = [("五六", "ごろく"), ("歳", "さい")]
    voice = engine({
        "五六歳": "ゴジュウロクサイ", "ごろく歳": "ゴロクトシ", "ゴロク歳": "ゴロクトシ", "ごろくさい": "ゴロクサイ",
    })
    assert spoken_text(parts, voice) == ("ごろくさい", [])


def test_a_word_no_spelling_fixes_is_reported_and_left_alone():
    parts = [("子", "こ")]
    assert spoken_text(parts, lambda text: "シ") == ("子", [0])


def test_a_reading_that_does_not_fit_the_word_is_not_used():
    parts = [("馳け出し", "かけだす"), ("た", None)]
    assert spoken_text(parts, lambda text: "ハセケダシタ") == ("馳け出した", [0])


@pytest.mark.parametrize("reading, voice", [
    ("せんせい", "センセエ"), ("おうさま", "オオサマ"), ("つづく", "ツズク"),
    ("じっぷん", "ジュップン"), ("あるいは", "アルイワ"), ("ゔぁいおりん", "バイオリン"), ("らーめん", "ラアメン"),
])
def test_two_spellings_of_one_sound_agree(reading, voice):
    assert misread_words([("語", reading)], voice) == []


def test_a_symbol_read_out_is_not_blamed_on_the_next_word():
    parts = [("○○", None), ("子", "こ")]
    voice = engine({"○○子": "マルレエシ", "○○こ": "マルコ"})
    assert spoken_text(parts, voice) == ("○○こ", [])


def test_the_pieces_of_a_sentence_join_to_its_text(tmp_path):
    page = tmp_path / "x-01-reader.html"
    page.write_text(
        '<div id="novel-body"><span class="tts-sentence" id="L1">この<span class="study-word" '
        'data-reading="こども"><ruby>小供<rt>こども</rt></ruby></span>と。</span></div>', encoding="utf-8")
    assert sentence_parts(page) == {"L1": [("この", None), ("小供", "こども"), ("と。", None)]}
    assert sentences(page) == [("L1", "この小供と。")]
