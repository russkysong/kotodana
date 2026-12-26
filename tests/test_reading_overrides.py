import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from glossary_models import JapaneseToken, LearningSpan  # noqa: E402
from reading_overrides import (  # noqa: E402
    SOURCE_RUBY_CLOSE,
    SOURCE_RUBY_OPEN,
    SOURCE_RUBY_SEPARATOR,
    apply_reading_overrides,
    apply_source_readings,
    split_source_ruby,
)


def token(surface, reading, start, pos=("名詞",)):
    return JapaneseToken(surface, surface, surface, reading, pos, start, start + len(surface), reading)


def span(surface, reading, start, lemma=None, pos=("名詞",)):
    return LearningSpan(surface, lemma or surface, reading, pos, start, start + len(surface),
                        lemma_reading=reading)


def test_rule_needs_context():
    rules = ({"match": "表", "reading": "おもて", "after": ["へ"]},)
    text = "表へ出た"
    tokens = (token("表", "ひょう", 0), token("へ", "へ", 1, ("助詞",)), token("出", "で", 2))
    result = apply_reading_overrides(text, [span("表", "ひょう", 0)], tokens, rules=rules)
    assert [(s.surface, s.reading, s.lemma_reading) for s in result] == [("表", "おもて", "おもて")]
    other = "表を見る"
    tokens = (token("表", "ひょう", 0), token("を", "を", 1, ("助詞",)), token("見る", "みる", 2))
    assert apply_reading_overrides(other, [span("表", "ひょう", 0)], tokens, rules=rules)[0].reading == "ひょう"


def test_rule_only_on_word_boundaries():
    rules = ({"match": "表", "reading": "おもて"},)
    text = "表情"
    tokens = (token("表情", "ひょうじょう", 0),)
    result = apply_reading_overrides(text, [span("表情", "ひょうじょう", 0)], tokens, rules=rules)
    assert result[0].reading == "ひょうじょう"


def test_rule_merges_words_into_one():
    rules = ({"match": "未だ", "reading": "いまだ", "lemma": "未だ", "pos": ["副詞"]},)
    text = "未だに"
    tokens = (token("未", "ひつじ", 0), token("だ", "だ", 1, ("助動詞",)), token("に", "に", 2))
    result = apply_reading_overrides(text, [span("未", "ひつじ", 0)], tokens, rules=rules)
    assert [(s.surface, s.lemma, s.reading, s.pos) for s in result] == [("未だ", "未だ", "いまだ", ("副詞",))]


def test_whole_word_rule_leaves_a_longer_word_alone():
    rules = ({"match": "人", "reading": "じん", "before": ["西洋"], "whole_word": True},)
    tokens = (token("西洋", "せいよう", 0), token("人", "にん", 2))
    joined = apply_reading_overrides("西洋人", [span("西洋人", "せいようじん", 0)], tokens, rules=rules)
    assert [(s.surface, s.reading) for s in joined] == [("西洋人", "せいようじん")]
    apart = apply_reading_overrides(
        "西洋人", [span("西洋", "せいよう", 0), span("人", "にん", 2)], tokens, rules=rules)
    assert [(s.surface, s.reading) for s in apart] == [("西洋", "せいよう"), ("人", "じん")]


def test_rule_skips_names():
    rules = ({"match": "表", "reading": "おもて"},)
    tokens = (token("表", "ひょう", 0),)
    result = apply_reading_overrides("表", [], tokens, protected=[(0, 1)], rules=rules)
    assert result == []


def test_split_source_ruby():
    marked = f"見馴れぬ{SOURCE_RUBY_OPEN}人体{SOURCE_RUBY_SEPARATOR}にんてい{SOURCE_RUBY_CLOSE}である"
    assert split_source_ruby(marked) == ("見馴れぬ人体である", [(4, 6, "にんてい")])


def test_repeat_mark_in_source_ruby_is_written_out():
    from reading_overrides import expand_repeat_marks

    assert expand_repeat_marks("さむ／″＼") == "さむざむ"
    assert expand_repeat_marks("いろ／＼") == "いろいろ"
    assert expand_repeat_marks("ひとびと") == "ひとびと"


def test_source_ruby_replaces_reading():
    text = "人体である"
    tokens = (token("人体", "じんたい", 0),)
    result = apply_source_readings(text, [span("人体", "じんたい", 0)], tokens, [(0, 2, "にんてい")])
    assert result[0].reading == "にんてい"


def test_partial_source_ruby_keeps_okurigana():
    text = "未だに"
    tokens = (token("未だ", "いまだ", 0),)
    result = apply_source_readings(text, [span("未だ", "ひつじだ", 0)], tokens, [(0, 1, "いま")])
    assert (result[0].surface, result[0].reading) == ("未だ", "いまだ")


def test_partial_source_ruby_that_agrees_keeps_the_word():
    text = "抛り出した"
    word = span("抛り出し", "ほうりだし", 0)
    tokens = (token("抛り出し", "ほうりだし", 0),)
    assert apply_source_readings(text, [word], tokens, [(0, 1, "ほう")]) == [word]


def test_source_ruby_wider_than_word_becomes_one_word():
    text = "候間"
    tokens = (token("候", "こう", 0), token("間", "あいだ", 1))
    result = apply_source_readings(
        text, [span("候", "こう", 0), span("間", "あいだ", 1)], tokens, [(0, 2, "そろあいだ")]
    )
    assert [(s.surface, s.reading) for s in result] == [("候間", "そろあいだ")]


def test_shipped_rule_reads_what_as_nani_before_particles():
    from reading_overrides import load_rules

    def reading(text, *rest):
        tokens = (token("何", "なん", 0), *rest)
        return apply_reading_overrides(text, [span("何", "なん", 0)], tokens, rules=load_rules())[0].reading

    assert reading("何か叫んだ", token("か", "か", 1, ("助詞",)), token("叫ん", "さけん", 2)) == "なに"
    assert reading("何も望み", token("も", "も", 1, ("助詞",)), token("望み", "のぞみ", 2)) == "なに"
    assert reading("何と云う", token("と", "と", 1, ("助詞",)), token("云う", "いう", 2)) == "なん"
    # 一歳何が月: an old spelling of 何か月, read なんがつ.
    assert reading("何が月で", token("が", "が", 1, ("助詞",)), token("月", "つき", 2)) == "なん"


def test_shipped_rule_leaves_layers_after_a_number_alone():
    from reading_overrides import load_rules

    # 重に is an old spelling of 主に, but 二重に and 十重二十重に count layers.
    alone = (token("重", "じゅう", 0), token("に", "に", 1, ("助詞",)), token("学生", "がくせい", 2))
    assert [s.reading for s in apply_reading_overrides("重に学生", [span("重", "じゅう", 0)], alone, rules=load_rules())] == ["おもに"]
    layered = (token("二", "に", 0), token("重", "じゅう", 1), token("に", "に", 2, ("助詞",)), token("する", "する", 3, ("動詞",)))
    result = apply_reading_overrides("二重にする", [span("重", "じゅう", 1)], layered, rules=load_rules())
    assert [(s.surface, s.reading) for s in result] == [("重", "じゅう")]


def test_source_ruby_shorter_than_the_words_reading_is_shown_and_the_word_keeps_its_identity():
    # 昔《むか》し: the furigana is むか, the word is still むかし. Likewise 五分《ぶ》 and 蝙蝠傘《こうもり》.
    result = apply_source_readings("昔し", [span("昔", "むかし", 0)], (token("昔", "むかし", 0), token("し", "し", 1)), [(0, 1, "むか")])
    assert (result[0].surface, result[0].reading, result[0].lemma_reading) == ("昔", "むか", "むかし")
    result = apply_source_readings("五分の隙", [span("分", "ぶん", 1)], (token("五", "ご", 0), token("分", "ぶん", 1)), [(1, 2, "ぶ")])
    assert (result[0].surface, result[0].reading, result[0].lemma_reading) == ("分", "ぶ", "ぶん")


def test_source_ruby_inside_a_longer_word_keeps_the_word():
    # 飛び上《あが》る: the first half used to lose its card.
    word = span("飛び上る", "とびのぼる", 0)
    result = apply_source_readings("飛び上る", [word], (token("飛び上る", "とびのぼる", 0),), [(2, 3, "あが")])
    assert [(s.surface, s.reading, s.lemma_reading) for s in result] == [("飛び上る", "とびあがる", "とびあがる")]
    agrees = span("泣き崩れ", "なきくずれ", 0, lemma="泣き崩れる")
    assert apply_source_readings("泣き崩れて", [agrees], (token("泣き崩れ", "なきくずれ", 0),), [(2, 3, "くず")]) == [agrees]


def test_source_ruby_inside_an_inflected_word_also_corrects_its_dictionary_form():
    word = LearningSpan("飛び上っ", "飛び上る", "とびのぼっ", ("動詞",), 0, 4, lemma_reading="とびのぼる")
    result = apply_source_readings("飛び上った", [word], (token("飛び上っ", "とびのぼっ", 0),), [(2, 3, "あが")])
    assert (result[0].reading, result[0].lemma_reading) == ("とびあがっ", "とびあがる")


def test_phrase_across_the_books_furigana_stays_one_word():
    # 掻き交《ま》ぜ, 束《つか》の間: the phrase used to fall apart at the marked kanji.
    phrase = LearningSpan("束の間", "束の間", "たばのま", ("句",), 0, 3, phrase_key="束の間", lemma_reading="つかのま")
    tokens = (token("束", "たば", 0), token("の", "の", 1, ("助詞",)), token("間", "ま", 2))
    result = apply_source_readings("束の間を", [phrase], tokens, [(0, 1, "つか")])
    assert [(s.surface, s.reading, s.lemma_reading) for s in result] == [("束の間", "つかのま", "つかのま")]


def test_phrase_whose_reading_cannot_be_lined_up_is_still_kept():
    phrase = LearningSpan("今日中", "今日中", "きょうじゅう", ("句",), 0, 3, phrase_key="今日中", lemma_reading="きょうじゅう")
    tokens = (token("今日", "きょう", 0), token("中", "じゅう", 2))
    assert apply_source_readings("今日中に", [phrase], tokens, [(1, 2, "ひ")]) == [phrase]


def test_source_ruby_on_part_of_a_kanji_run_keeps_the_word_when_the_readings_agree():
    word = span("鎖帷子", "くさりかたびら", 0)
    assert apply_source_readings("鎖帷子を", [word], (token("鎖帷子", "くさりかたびら", 0),), [(1, 3, "かたびら")]) == [word]
    # They disagree and cannot be lined up: the marked kanji become their own word, as before.
    result = apply_source_readings("鎖帷子を", [word], (token("鎖帷子", "くさりかたびら", 0),), [(1, 3, "よろい")])
    assert [(s.surface, s.reading) for s in result] == [("帷子", "よろい")]


def test_source_ruby_that_agrees_is_found_even_when_the_reading_cuts_two_ways():
    word = LearningSpan("物の数", "物の数", "もののかず", ("句",), 0, 3, phrase_key="物の数", lemma_reading="もののかず")
    tokens = (token("物", "もの", 0), token("の", "の", 1, ("助詞",)), token("数", "かず", 2))
    assert apply_source_readings("物の数", [word], tokens, [(2, 3, "かず")]) == [word]
