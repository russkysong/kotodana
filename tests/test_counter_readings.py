import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from counter_readings import apply_counter_readings  # noqa: E402
from glossary_models import LearningSpan  # noqa: E402


def read(*words, text=None):
    """Readings after the rule for (surface, analyzer reading) pairs that stand next to each other."""
    spans, position = [], 0
    text = text or "".join(surface for surface, _ in words)
    for surface, reading in words:
        start = text.index(surface, position)
        position = start + len(surface)
        spans.append(LearningSpan(surface, surface, reading, ("名詞",), start, position, lemma_reading=reading))
    return [span.reading for span in apply_counter_readings(text, spans)]


@pytest.mark.parametrize("words, expected", [
    ([("四", "よん"), ("本", "ぽん")], ["よん", "ほん"]),
    ([("二", "に"), ("本", "ぽん")], ["に", "ほん"]),
    ([("三", "さん"), ("本", "ぽん")], ["さん", "ぼん"]),
    ([("五六十", "ごろくじゅう"), ("本", "ほん")], ["ごろくじっ", "ぽん"]),
    ([("一", "いち"), ("分", "ふん")], ["いっ", "ぷん"]),
    ([("一", "ひと"), ("分", "ふん")], ["いっ", "ぷん"]),
    ([("三十", "さんじゅう"), ("分", "ふん")], ["さんじっ", "ぷん"]),
    ([("五", "ご"), ("分", "ふん")], ["ご", "ふん"]),
    ([("三四", "さんし"), ("分", "ふん")], ["さんし", "ぷん"]),
    ([("二", "に"), ("返", "ぺん")], ["に", "へん"]),
    ([("三", "さん"), ("遍", "ぺん")], ["さん", "べん"]),
    ([("何百", "なんびゃく"), ("遍", "ぺん")], ["なんびゃっ", "ぺん"]),
    ([("何", "なん"), ("疋", "ひき")], ["なん", "びき"]),
    ([("一", "いち"), ("尺", "しゃく")], ["いっ", "しゃく"]),
    ([("八", "はち"), ("寸", "すん")], ["はっ", "すん"]),
    ([("六", "ろく"), ("寸", "すん")], ["ろく", "すん"]),
    ([("六", "ろく"), ("個", "こ")], ["ろっ", "こ"]),
    ([("二十", "にじゅう"), ("世紀", "せいき")], ["にじっ", "せいき"]),
    ([("三", "さん"), ("階", "かい")], ["さん", "がい"]),
    ([("三", "さん"), ("歩", "ほ")], ["さん", "ぽ"]),
    ([("三", "みっ"), ("羽", "わ")], ["さん", "ば"]),
])
def test_sound_changes_between_number_and_counter(words, expected):
    assert read(*words) == expected


@pytest.mark.parametrize("words, expected", [
    ([("四", "よん"), ("時", "じ")], ["よ", "じ"]),
    ([("四", "よん"), ("人", "にん")], ["よ", "にん"]),
    ([("十四", "じゅうよん"), ("円", "えん")], ["じゅうよ", "えん"]),
    ([("九", "きゅう"), ("月", "がつ")], ["く", "がつ"]),
    ([("七", "なな"), ("月", "がつ")], ["しち", "がつ"]),
    ([("九", "きゅう"), ("時半", "じはん")], ["く", "じはん"]),
    ([("四", "よん"), ("枚", "まい")], ["よん", "まい"]),
    ([("九", "きゅう"), ("年", "ねん")], ["きゅう", "ねん"]),
])
def test_four_seven_and_nine_follow_the_counter(words, expected):
    assert read(*words) == expected


@pytest.mark.parametrize("words, expected", [
    ([("十", "じゅう"), ("四", "よん"), ("五", "ご")], ["じゅう", "し", "ご"]),
    ([("十", "じゅう"), ("七", "なな"), ("八", "はち")], ["じゅう", "しち", "はち"]),
    ([("十", "じゅう"), ("六", "ろく"), ("七", "なな"), ("世紀", "せいき")], ["じゅう", "ろく", "しち", "せいき"]),
    ([("三四十", "さんよんじゅう"), ("枚", "まい")], ["さんしじゅう", "まい"]),
    ([("四五百", "よんごひゃく"), ("円", "えん")], ["しごひゃく", "えん"]),
    ([("三百", "さんひゃく")], ["さんびゃく"]),
    ([("六百", "ろくひゃく"), ("円", "えん")], ["ろっぴゃく", "えん"]),
    ([("八百八十八", "はちひゃくはちじゅうはち"), ("株", "かぶ")], ["はっぴゃくはちじゅうはっ", "かぶ"]),
])
def test_number_is_read_as_one_number(words, expected):
    assert read(*words) == expected


@pytest.mark.parametrize("words, text, expected", [
    ([("両", "りょう"), ("三", "みっ"), ("日", "か")], None, ["りょう", "さん", "にち"]),
    ([("三", "みっ"), ("日", "か")], None, ["みっ", "か"]),
    ([("四", "よん"), ("五", "いつ"), ("日", "か")], "四、五日", ["し", "ご", "にち"]),
    ([("四五", "しご"), ("日", "か")], None, ["しご", "にち"]),
    ([("十", "とう"), ("日", "か")], None, ["とお", "か"]),
])
def test_days(words, text, expected):
    assert read(*words, text=text) == expected


@pytest.mark.parametrize("words", [
    [("第一", "だいいち"), ("室", "しつ")],
    [("一", "いち"), ("分", "ぶ")],
    [("二", "に"), ("分", "ぶん")],
    [("一", "ひと"), ("足", "あし")],
    [("本", "ほん"), ("分", "ぶん")],
])
def test_other_words_are_left_alone(words):
    assert read(*words) == [reading for _, reading in words]


def test_words_that_do_not_touch_are_left_alone():
    assert read(("一", "いち"), ("本", "ほん"), text="一の本") == ["いち", "ほん"]


def test_the_card_still_finds_its_meaning():
    spans = [
        LearningSpan("四", "四", "よん", ("名詞",), 0, 1, lemma_reading="よん"),
        LearningSpan("本", "本", "ぽん", ("接尾辞",), 1, 2, lemma_reading="ぽん"),
    ]
    assert [span.lemma_reading for span in apply_counter_readings("四本", spans)] == ["よん", "ぽん"]
