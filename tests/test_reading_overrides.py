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


def test_rule_skips_names():
    rules = ({"match": "表", "reading": "おもて"},)
    tokens = (token("表", "ひょう", 0),)
    result = apply_reading_overrides("表", [], tokens, protected=[(0, 1)], rules=rules)
    assert result == []


def test_split_source_ruby():
    marked = f"見馴れぬ{SOURCE_RUBY_OPEN}人体{SOURCE_RUBY_SEPARATOR}にんてい{SOURCE_RUBY_CLOSE}である"
    assert split_source_ruby(marked) == ("見馴れぬ人体である", [(4, 6, "にんてい")])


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
