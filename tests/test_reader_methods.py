"""Reader methods shared by every book: katakana-for-effect notes, potential verb forms,
cries left as plain text, old-spelling notes, and the per-book meanings layer."""
import functools
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
sys.path.insert(0, str(ROOT / "scripts"))


def record(lemma: str, reading: str, meanings: list[str], pos_ko: str = "명사") -> dict:
    return {
        "lemma": lemma, "reading": reading, "pos_ko": pos_ko, "meanings_ko": meanings,
        "status": "verified", "source": "manual", "source_id": None,
    }


def store(*records: dict):
    from glossary_store import GlossaryStore, known_word_key

    return GlossaryStore({"entries": {known_word_key(item["lemma"], item["reading"]): item for item in records}}, {})


def span(surface: str, lemma: str, reading: str, pos: tuple[str, ...] = ("名詞",), normalized: str = ""):
    from glossary_models import LearningSpan

    return LearningSpan(
        surface=surface, lemma=lemma, reading=reading, lemma_reading=reading,
        normalized=normalized, pos=pos, start=0, end=len(surface),
    )


@functools.cache
def analyzer():
    from japanese_analyzer import SudachiAnalyzer

    return SudachiAnalyzer()


def annotate(text: str, glossary, sentence_id: str = "L1") -> BeautifulSoup:
    from build_readers import CoverageReport, annotate_text

    markup = annotate_text(text, analyzer(), glossary, CoverageReport(), "book-01", names={}, paragraph_id=sentence_id)
    return BeautifulSoup(markup, "html.parser")


def tappable(soup: BeautifulSoup) -> list[str]:
    return [word["data-word"] for word in soup.select(".study-word")]


def plain_text(soup: BeautifulSoup) -> str:
    for node in soup.find_all(["rt", "rp"]):
        node.decompose()
    return soup.get_text()


class KatakanaNoteTests(unittest.TestCase):
    def test_native_word_in_katakana_names_its_usual_spelling(self):
        entry = store(record("飛蝗", "ばった", ["메뚜기"])).resolve(span("バッタ", "飛蝗", "ばった"))
        self.assertEqual(entry.meanings_ko, ("메뚜기",))
        self.assertEqual(entry.kana_spelling_of, "飛蝗")

    def test_hiragana_word_in_katakana_names_its_usual_spelling(self):
        entry = store(record("ふわふわ", "ふわふわ", ["폭신폭신"], "부사")).resolve(
            span("フワフワ", "ふわふわ", "ふわふわ", ("副詞",))
        )
        self.assertEqual(entry.kana_spelling_of, "ふわふわ")

    def test_loanword_gets_no_note(self):
        entry = store(record("コーヒー", "こーひー", ["커피"])).resolve(span("コーヒー", "コーヒー", "こーひー"))
        self.assertEqual(entry.meanings_ko, ("커피",))
        self.assertIsNone(entry.kana_spelling_of)

    def test_kanji_spelling_and_names_get_no_note(self):
        glossary = store(record("飛蝗", "ばった", ["메뚜기"]))
        self.assertIsNone(glossary.resolve(span("飛蝗", "飛蝗", "ばった")).kana_spelling_of)
        name = span("バッタ", "飛蝗", "ばった", ("名詞", "固有名詞"))
        self.assertIsNone(glossary.resolve(name).kana_spelling_of)

    def test_drawn_out_katakana_finds_the_word_by_its_reading(self):
        from glossary_store import long_vowel_readings

        self.assertIn("へんれい", long_vowel_readings("ヘンレー"))
        self.assertIn("きんちょう", long_vowel_readings("キンチョー"))
        entry = store(record("返礼", "へんれい", ["답례"])).resolve(span("ヘンレー", "ヘンレー", "へんれー"))
        self.assertEqual(entry.lemma, "返礼")
        self.assertEqual(entry.kana_spelling_of, "返礼")

    def test_function_words_are_not_given_a_kanji_spelling(self):
        entry = store(record("スル", "する", ["하다"], "동사")).resolve(
            span("スル", "スル", "する", ("動詞",), normalized="為る")
        )
        self.assertIsNone(entry.kana_spelling_of)

    def test_page_carries_the_note_for_the_card(self):
        soup = annotate("バッタを見た。", store(record("飛蝗", "ばった", ["메뚜기"])))
        word = soup.select_one('.study-word[data-word="バッタ"]')
        self.assertEqual(word["data-kana-for"], "飛蝗")
        self.assertFalse(soup.select('.study-word[data-word="見"][data-kana-for]'))


class PotentialFormTests(unittest.TestCase):
    def test_potential_form_falls_back_to_the_base_verb(self):
        glossary = store(record("殺す", "ころす", ["죽이다"], "동사"), record("読む", "よむ", ["읽다"], "동사"))
        for surface, reading, base in (("殺せる", "ころせる", "殺す"), ("読める", "よめる", "読む")):
            with self.subTest(surface=surface):
                entry = glossary.resolve(span(surface, surface, reading, ("動詞",)))
                self.assertEqual(entry.lemma, base)
                self.assertNotEqual(entry.status, "lookup")

    def test_the_verbs_own_entry_wins(self):
        glossary = store(record("読める", "よめる", ["읽을 수 있다"], "동사"), record("読む", "よむ", ["읽다"], "동사"))
        entry = glossary.resolve(span("読める", "読める", "よめる", ("動詞",)))
        self.assertEqual(entry.meanings_ko, ("읽을 수 있다",))

    def test_only_verbs_with_a_known_base_fall_back(self):
        glossary = store(record("殺す", "ころす", ["죽이다"], "동사"))
        self.assertEqual(glossary.resolve(span("殺せる", "殺せる", "ころせる", ("名詞",))).status, "lookup")
        self.assertEqual(glossary.resolve(span("食べる", "食べる", "たべる", ("動詞",))).status, "lookup")
        self.assertEqual(glossary.resolve(span("見る", "見る", "みる", ("動詞",))).status, "lookup")


class VocalSoundTests(unittest.TestCase):
    def test_cries_laughs_and_groans_are_sounds(self):
        from vocal_sounds import is_vocal_sound

        for surface in ("あははは", "ぎゃあああ", "ふふふ", "うわあ", "ほー", "クッ"):
            with self.subTest(surface=surface):
                self.assertTrue(is_vocal_sound(surface, "感動詞"))

    def test_words_that_only_look_like_sounds_are_kept(self):
        from vocal_sounds import is_vocal_sound

        self.assertFalse(is_vocal_sound("ハッ", "副詞", "と"))
        self.assertFalse(is_vocal_sound("グウ", "名詞", "の"))
        self.assertFalse(is_vocal_sound("ほお", "名詞"))
        self.assertFalse(is_vocal_sound("猫", "名詞"))

    def test_cries_stay_in_the_text_but_are_not_tappable(self):
        import build_readers

        glossary = store()
        for text, sound, kept in (
            ("うう、と彼は泣いた。", "うう", ["彼", "泣い"]),
            ("ふふふ、と笑った。", "ふふふ", ["笑っ"]),
            ("クッ、と笑った。", "クッ", ["笑っ"]),
        ):
            with self.subTest(text=text):
                soup = annotate(text, glossary)
                self.assertEqual(tappable(soup), kept)
                self.assertEqual(plain_text(soup), text)
                # Without the rule the analyzer offers the cry as a word to look up.
                with mock.patch.object(build_readers, "is_vocal_sound", return_value=False):
                    self.assertEqual(tappable(annotate(text, glossary)), [sound, *kept])

    def test_mimetic_adverb_is_still_a_word(self):
        self.assertEqual(tappable(annotate("ハッとした。", store())), ["ハッと"])


class KanjiGrammarTests(unittest.TestCase):
    """Endings and grammar written in kanji get a card; the same words in kana stay plain."""

    def test_counters_endings_and_old_kanji_grammar_are_tappable(self):
        for text, word, reading in (
            ("三人の男。", "人", "にん"),
            ("読み難き文。", "難き", "がたき"),
            ("行く可きである。", "可き", "べき"),
            ("山の如く動かない。", "如く", "ごとく"),
        ):
            with self.subTest(text=text):
                card = annotate(text, store()).select_one(f'.study-word[data-word="{word}"]')
                self.assertIsNotNone(card)
                self.assertEqual(card["data-reading"], reading)

    def test_the_same_grammar_in_kana_stays_plain(self):
        words = tappable(annotate("行くべきである。山のごとく動かない。", store()))
        self.assertNotIn("べき", words)
        self.assertNotIn("ごとく", words)

    def test_no_kanji_is_left_without_a_card(self):
        from glossary_coverage import cardless_words

        for text in ("三人の男。", "読み難き文。", "行く可きである。", "二三日の後、朝の下で。"):
            with self.subTest(text=text):
                markup = str(annotate(text, store()))
                self.assertEqual(cardless_words(f'<article id="reading-area">{markup}</article>'), [])


class EndingTests(unittest.TestCase):
    """君 as くん and 本 as a counter share a dictionary form with きみ and 책; the ending has its own meaning."""

    def glossary(self):
        from glossary_store import GlossaryStore, known_word_key

        return GlossaryStore({
            "entries": {
                known_word_key("君", "きみ"): record("君", "きみ", ["너"], "대명사"),
                known_word_key("本", "ほん"): record("本", "ほん", ["책"]),
            },
            "ending_entries": {
                known_word_key("君", "くん"): record("君", "くん", ["…군"], "접미사"),
                known_word_key("本", "ぽん"): record("本", "ぽん", ["…자루", "…개"], "접미사"),
            },
        }, {})

    def test_an_ending_is_found_by_how_it_is_written_and_read(self):
        soup = annotate("迷亭君は君に本を一本渡した。", self.glossary())
        shown = [
            (word["data-reading"], json.loads(word["data-meanings-ko"]))
            for word in soup.select(".study-word") if word["data-word"] in {"君", "本"}
        ]
        self.assertEqual(shown, [("くん", ["…군"]), ("きみ", ["너"]), ("ほん", ["책"]), ("ぽん", ["…자루", "…개"])])

    def test_an_ending_with_no_entry_falls_back_to_the_ordinary_layers(self):
        word = annotate("三人の男。", self.glossary()).select_one('.study-word[data-word="人"]')
        self.assertEqual(word["data-status"], "lookup")

    def test_shared_endings_are_short_korean_glosses_filed_under_what_is_written_and_read(self):
        from glossary_coverage import meaning_flags
        from glossary_store import known_word_key

        payload = json.loads((ROOT / "scripts" / "glossary_verified_ko.json").read_text(encoding="utf-8"))
        endings = payload["ending_entries"]
        self.assertGreater(len(endings), 100)
        for key, entry in endings.items():
            with self.subTest(key=key):
                self.assertEqual(key, known_word_key(entry["lemma"], entry["reading"]))
                self.assertEqual(entry["status"], "verified")
                self.assertTrue(entry["meanings_ko"])
                self.assertEqual(meaning_flags(entry["meanings_ko"], entry["source"]), set())


class OldSpellingTests(unittest.TestCase):
    def test_every_book_gets_the_shared_notes_plus_its_own(self):
        from build_readers import load_old_spellings, old_spelling_note
        from publish_site import PUBLIC_WORKS

        payload = json.loads((ROOT / "scripts" / "old_spellings_ko.json").read_text(encoding="utf-8"))
        shared = payload["shared"]["exact"]
        self.assertIn("容子", shared)
        self.assertIn("云", payload["shared"]["prefix"])
        for work in PUBLIC_WORKS:
            with self.subTest(work=work):
                notes = load_old_spellings(work)
                self.assertEqual(old_spelling_note("容子", notes), shared["容子"])
                self.assertEqual(old_spelling_note("云っ", notes), payload["shared"]["prefix"]["云"])
                self.assertEqual(old_spelling_note("今日", notes), "")
                for surface, note in payload.get(work, {}).get("exact", {}).items():
                    self.assertEqual(old_spelling_note(surface, notes), note)

    def test_every_published_book_shows_old_spelling_notes(self):
        from glossary_coverage import book_pages

        if not any(book_pages(SITE).values()):
            self.skipTest("no site/ pages")
        for work, pages in book_pages(SITE).items():
            with self.subTest(work=work):
                self.assertTrue(any("data-old-ko=" in page.read_text(encoding="utf-8") for page in pages))


def book_note(
    lemma: str, reading: str, meanings: list[str], surface_reading: str = "", pos_ko: str = "명사",
) -> dict:
    note = {"lemma": lemma, "reading": reading, "pos_ko": pos_ko, "meanings_ko": meanings}
    if surface_reading:
        note["surface_reading"] = surface_reading
    return note


class BookLayerTests(unittest.TestCase):
    def test_sentence_note_wins_over_the_books_word_note(self):
        from build_readers import book_gloss

        glosses = {
            "words": {"下": {"meanings_ko": ["아래"]}},
            "sentences": {"book-01:L2": {"下": {"meanings_ko": ["밑"]}}},
        }
        self.assertEqual(book_gloss(glosses, "book-01", "L2", "下")["meanings_ko"], ["밑"])
        self.assertEqual(book_gloss(glosses, "book-01", "L3", "下")["meanings_ko"], ["아래"])
        self.assertEqual(book_gloss(glosses, "book-02", "L2", "下")["meanings_ko"], ["아래"])
        self.assertIsNone(book_gloss(glosses, "book-01", "L2", "門"))
        self.assertIsNone(book_gloss({}, "book-01", "L2", "下"))

    def test_book_note_sets_meaning_and_furigana_over_every_other_layer(self):
        glossary = store(record("下", "もと", ["슬하"]), record("門", "もん", ["문"]))
        before = annotate("門の下で待つ。", glossary).select_one('.study-word[data-word="下"]')
        self.assertEqual(before["data-reading"], "もと")
        glossary.book_glosses = {"words": {"下": book_note("下", "した", ["아래", "밑"], "した")}}
        soup = annotate("門の下で待つ。", glossary)
        word = soup.select_one('.study-word[data-word="下"]')
        self.assertEqual(word["data-key"], "下␟した")
        self.assertEqual(word["data-reading"], "した")
        self.assertEqual(word.find("rt").get_text(), "した")
        self.assertEqual(json.loads(word["data-meanings-ko"]), ["아래", "밑"])
        self.assertEqual(word["data-status"], "verified")
        self.assertEqual(word["data-source"], "book-review")
        self.assertEqual(word["data-source-id"], "book-01")
        gate = soup.select_one('.study-word[data-word="門"]')
        self.assertEqual(json.loads(gate["data-meanings-ko"]), ["문"])

    def test_furigana_the_author_printed_stays_over_notes_and_name_readings(self):
        from build_readers import CoverageReport, annotate_fragment

        glossary = store()
        glossary.book_glosses = {"words": {"宅": book_note("宅", "たく", ["집"]), "一盃": book_note("一杯", "いっぱい", ["한 잔"], "いちはい")}}
        markup = annotate_fragment(
            "<ruby>宅<rt>うち</rt></ruby>の<ruby>乃木大将<rt>のぎだいしょう</rt></ruby>と<ruby>手摺<rt>てす</rt></ruby>れと<ruby>一盃<rt>いちぱい</rt></ruby>。",
            analyzer(), glossary, CoverageReport(), "book-01",
            names={"乃木大将": "のぎたいしょう"}, paragraph_id="L1", keep_source_ruby=True,
        )
        shown = {word["data-word"]: word["data-reading"] for word in BeautifulSoup(markup, "html.parser").select("[data-word]")}
        self.assertEqual(shown, {"宅": "うち", "乃木大将": "のぎだいしょう", "手摺": "てす", "一盃": "いちぱい"})

    def test_word_cut_short_by_printed_furigana_leaves_the_rest_tappable(self):
        # The analyzer reads 大 + 分骨; the book prints 大分《だいぶ》, which is not where its words end.
        from build_readers import CoverageReport, annotate_fragment

        glossary = store(record("大分", "だいぶ", ["꽤"], "부사"), record("骨", "ほね", ["뼈"]))
        markup = annotate_fragment(
            "<ruby>大分<rt>だいぶ</rt></ruby>骨が折れる。", analyzer(), glossary, CoverageReport(), "book-01",
            names={}, paragraph_id="L1", keep_source_ruby=True,
        )
        soup = BeautifulSoup(markup, "html.parser")
        self.assertEqual(tappable(soup)[:2], ["大分", "骨"])
        self.assertEqual(plain_text(soup), "大分骨が折れる。")

    def test_sentence_note_applies_to_that_sentence_only(self):
        glossary = store(record("下", "もと", ["슬하"]))
        glossary.book_glosses = {"sentences": {"book-01:L2": {"下": book_note("下", "した", ["아래"], "した")}}}
        here = annotate("門の下で待つ。", glossary, "L2").select_one('.study-word[data-word="下"]')
        elsewhere = annotate("門の下で待つ。", glossary, "L3").select_one('.study-word[data-word="下"]')
        self.assertEqual(here["data-reading"], "した")
        self.assertEqual(elsewhere["data-reading"], "もと")
        self.assertEqual(json.loads(elsewhere["data-meanings-ko"]), ["슬하"])

    def test_shared_reading_rule_does_not_cut_into_a_word_the_book_joined(self):
        # reading_overrides.json reads 表 as おもて before に, but 表向 is one word here.
        glossary = store(record("表", "おもて", ["겉"]))
        glossary.book_glosses = {"sentences": {"book-01:L1": {
            "表向": book_note("表向き", "おもてむき", ["정식으로"], "おもてむき"),
        }}}
        soup = annotate("表向に聞く。", glossary, "L1")
        self.assertEqual(tappable(soup)[0], "表向")

    def test_plain_note_leaves_the_word_untappable(self):
        glossary = store()
        self.assertIn("門", tappable(annotate("門の下で待つ。", glossary)))
        glossary.book_glosses = {"words": {"門": {"plain": True}}}
        soup = annotate("門の下で待つ。", glossary)
        self.assertNotIn("門", tappable(soup))
        self.assertEqual(plain_text(soup), "門の下で待つ。")

    def test_book_note_names_a_word_written_with_a_missing_kanji(self):
        from build_readers import CoverageReport, annotate_fragment

        def page(glossary):
            markup = annotate_fragment(
                "<ruby>※具<rt>ひょうぐ</rt></ruby>に置く。", analyzer(), glossary, CoverageReport(), "book-01",
                names={}, paragraph_id="L1", keep_source_ruby=True,
            )
            return BeautifulSoup(markup, "html.parser")

        glossary = store()
        self.assertNotIn("※具", tappable(page(glossary)))
        glossary.book_glosses = {"words": {"※具": book_note("表具", "ひょうぐ", ["표구"], "ひょうぐ")}}
        word = page(glossary).select_one('.study-word[data-word="※具"]')
        self.assertEqual(word["data-reading"], "ひょうぐ")
        self.assertEqual(json.loads(word["data-meanings-ko"]), ["표구"])
        self.assertEqual(word["data-source"], "book-review")

    def test_phrase_joins_words_in_this_book_only(self):
        # 十五六 as a shared phrase would also swallow the end of 二十五六 in another book.
        glossary = store()
        self.assertNotIn("十五六", tappable(annotate("十五六の女。", glossary)))
        glossary.book_glosses = {"phrases": {"十五六": book_note("十五六", "じゅうごろく", ["열대여섯"])}}
        word = annotate("十五六の女。", glossary).select_one('.study-word[data-word="十五六"]')
        self.assertEqual(word["data-reading"], "じゅうごろく")
        self.assertEqual(json.loads(word["data-meanings-ko"]), ["열대여섯"])
        self.assertEqual(word["data-source"], "book-review")
        self.assertNotIn("十五六", store().phrase_entries)
        self.assertNotIn("十五六", tappable(annotate("十五六の女。", store())))

    def test_lemma_note_covers_every_form_of_the_word(self):
        glossary = store(record("願う", "ねがう", ["바랐다"], "동사"))
        glossary.book_glosses = {"lemmas": {"願う": book_note("願う", "ねがう", ["바라다", "빌다"], pos_ko="동사")}}
        soup = annotate("願った。願えば、願わない。", glossary)
        forms = soup.select('.study-word[data-lemma="願う"]')
        self.assertEqual([form["data-word"] for form in forms], ["願っ", "願え", "願わ"])
        for form in forms:
            self.assertEqual(json.loads(form["data-meanings-ko"]), ["바라다", "빌다"])
            self.assertEqual(form["data-source"], "book-review")
        self.assertEqual([form["data-reading"] for form in forms], ["ねがっ", "ねがえ", "ねがわ"])

    def test_note_on_the_word_wins_over_the_note_on_its_lemma(self):
        from build_readers import book_gloss

        glosses = {
            "words": {"願え": {"meanings_ko": ["빌다"]}},
            "phrases": {"願わくは": {"meanings_ko": ["바라건대"]}},
            "lemmas": {"願う": {"meanings_ko": ["바라다"]}},
        }
        self.assertEqual(book_gloss(glosses, "book-01", "L1", "願え", "願う")["meanings_ko"], ["빌다"])
        self.assertEqual(book_gloss(glosses, "book-01", "L1", "願っ", "願う")["meanings_ko"], ["바라다"])
        self.assertEqual(book_gloss(glosses, "book-01", "L1", "願わくは", "願わくは")["meanings_ko"], ["바라건대"])

    def test_sentence_note_on_text_that_is_not_one_word_joins_it(self):
        glossary = store()
        apart = tappable(annotate("馬なぞには、はいれない所。", glossary, "L5"))
        self.assertNotIn("はいれ", apart)
        glossary.book_glosses = {"sentences": {"book-01:L5": {
            "はいれ": book_note("はいる", "はいる", ["들어가다"], pos_ko="동사"),
        }}}
        soup = annotate("馬なぞには、はいれない所。", glossary, "L5")
        word = soup.select_one('.study-word[data-word="はいれ"]')
        self.assertEqual(word["data-lemma"], "はいる")
        self.assertEqual(word["data-reading"], "はいれ")
        self.assertNotIn("いれ", tappable(soup))
        self.assertEqual(json.loads(word["data-meanings-ko"]), ["들어가다"])
        self.assertEqual(plain_text(soup), "馬なぞには、はいれない所。")
        # Another sentence keeps the analyzer's cut.
        self.assertEqual(tappable(annotate("馬なぞには、はいれない所。", glossary, "L6")), apart)

    def test_sentence_note_never_cuts_into_a_longer_word(self):
        glossary = store()
        glossary.book_glosses = {"sentences": {"book-01:L5": {"人": book_note("人", "ひと", ["사람"])}}}
        words = tappable(annotate("人間は人を見る。", glossary, "L5"))
        self.assertIn("人間", words)
        self.assertEqual(words.count("人"), 1)

    def test_split_note_cuts_a_wrongly_joined_word_and_each_piece_finds_its_meaning(self):
        glossary = store(record("時", "とき", ["때"]), record("風", "かぜ", ["바람"]))
        self.assertEqual(tappable(annotate("その時風の吹いた。", glossary, "L7")), ["時風", "吹い"])
        glossary.book_glosses = {"sentences": {"book-01:L7": {"時風": {"split": ["時", "風"]}}}}
        soup = annotate("その時風の吹いた。", glossary, "L7")
        self.assertEqual(tappable(soup), ["時", "風", "吹い"])
        self.assertEqual(json.loads(soup.select_one('.study-word[data-word="時"]')["data-meanings-ko"]), ["때"])
        self.assertEqual(soup.select_one('.study-word[data-word="風"]')["data-reading"], "かぜ")
        self.assertEqual(plain_text(soup), "その時風の吹いた。")
        self.assertEqual(tappable(annotate("その時風の吹いた。", glossary, "L8")), ["時風", "吹い"])

    def test_split_note_for_the_whole_book_and_a_note_on_one_piece(self):
        glossary = store(record("時", "とき", ["때"]), record("風", "かぜ", ["바람"]))
        glossary.book_glosses = {
            "words": {"時風": {"split": ["時", "風"]}},
            "sentences": {"book-01:L7": {"風": book_note("風", "ふう", ["모양", "식"])}},
        }
        here = annotate("その時風の吹いた。", glossary, "L7").select_one('.study-word[data-word="風"]')
        self.assertEqual((here["data-reading"], json.loads(here["data-meanings-ko"])), ("ふう", ["모양", "식"]))
        elsewhere = annotate("その時風の吹いた。", glossary, "L9")
        self.assertEqual(tappable(elsewhere), ["時", "風", "吹い"])
        self.assertEqual(elsewhere.select_one('.study-word[data-word="風"]')["data-reading"], "かぜ")

    def test_split_note_can_move_a_boundary_between_two_words(self):
        glossary = store()
        glossary.book_glosses = {"sentences": {"book-01:L7": {"根がた": {"split": ["根が", "た"]}}}}
        self.assertEqual(tappable(annotate("根がたへ行く。", store(), "L7"))[:2], ["根", "がた"])
        soup = annotate("根がたへ行く。", glossary, "L7")
        self.assertEqual(tappable(soup)[0], "根")
        self.assertNotIn("がた", tappable(soup))
        self.assertEqual(plain_text(soup), "根がたへ行く。")

    def test_split_must_spell_the_text_out_again(self):
        glossary = store()
        glossary.book_glosses = {"sentences": {"book-01:L7": {"時風": {"split": ["時", "雨"]}}}}
        with self.assertRaises(ValueError):
            annotate("その時風の吹いた。", glossary, "L7")

    def test_books_without_notes_build_unchanged(self):
        from build_readers import load_book_glosses

        self.assertEqual(load_book_glosses("no-such-book"), {})
        self.assertEqual(store().book_glosses, {})


class BookLayerDataTests(unittest.TestCase):
    """scripts/book_glosses_ko.json: well formed, and every note still lands on a word in the book."""

    @classmethod
    def setUpClass(cls):
        payload = json.loads((ROOT / "scripts" / "book_glosses_ko.json").read_text(encoding="utf-8"))
        cls.books = {work: notes for work, notes in payload.items() if not work.startswith("_")}

    def notes(self):
        for work, book in self.books.items():
            for section in ("words", "phrases"):
                for surface, note in book.get(section, {}).items():
                    yield work, "", surface, note
            for sentence, notes in book.get("sentences", {}).items():
                for surface, note in notes.items():
                    yield work, sentence, surface, note

    def test_only_public_books_and_known_sections(self):
        from publish_site import PUBLIC_WORKS

        for work, book in self.books.items():
            with self.subTest(work=work):
                self.assertIn(work, PUBLIC_WORKS)
                self.assertLessEqual(set(book), {"words", "sentences", "lemmas", "phrases"})
                for sentence in book.get("sentences", {}):
                    self.assertRegex(sentence, rf"^{re.escape(work)}-\d\d:L\d+$")

    def test_every_note_is_a_checked_korean_meaning_or_plain(self):
        from glossary_coverage import meaning_flags

        hiragana = re.compile(r"[ぁ-ゖー]+")
        for work, sentence, surface, note in self.notes():
            with self.subTest(work=work, sentence=sentence, surface=surface):
                if note.get("plain"):
                    self.assertEqual(note, {"plain": True})
                    continue
                if "split" in note:
                    self.assertEqual(set(note), {"split"})
                    self.assertGreater(len(note["split"]), 1)
                    self.assertEqual("".join(note["split"]), surface)
                    continue
                self.assertLessEqual(set(note), {"lemma", "reading", "pos_ko", "meanings_ko", "surface_reading"})
                self.assertTrue(note["lemma"] and note["pos_ko"] and note["meanings_ko"])
                self.assertRegex(note["reading"], hiragana)
                if "surface_reading" in note:
                    # Furigana can be katakana when the author printed it so (感傷《センチメント》).
                    self.assertRegex(note["surface_reading"], r"^[ぁ-ゖァ-ヺー・]+$")
                self.assertEqual(meaning_flags(note["meanings_ko"], "book-review"), set())

    def test_every_note_lands_on_a_word_in_the_published_book(self):
        from glossary_coverage import book_pages

        pages = book_pages(SITE)
        if not any(pages.values()):
            self.skipTest("no site/ pages")
        texts, words_by = {}, {}
        for work in self.books:
            for path in pages[work]:
                page = path.name.removesuffix("-reader.html")
                area = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser").select_one("#reading-area")
                for word in area.select(".study-word"):
                    # Headings sit outside any sentence, so only the book-wide note can reach them.
                    parent = word.find_parent(class_="tts-sentence")
                    found = (word, parent.get("id") if parent else None)
                    for scope in {f"{page}:{found[1]}", work}:
                        words_by.setdefault((scope, word["data-word"]), []).append(found)
                for sentence in area.select(".tts-sentence"):
                    texts[f"{page}:{sentence['id']}"] = plain_text(BeautifulSoup(str(sentence), "html.parser"))
                texts[work] = texts.get(work, "") + plain_text(area) + "\n"
        for work, sentence, surface, note in self.notes():
            with self.subTest(work=work, sentence=sentence, surface=surface):
                scope = sentence or work
                self.assertIn(scope, texts, "no such sentence")
                words = words_by.get((scope, surface), [])
                if note.get("plain") or "split" in note:
                    self.assertIn(surface, texts[scope])
                    self.assertFalse(words)
                    continue
                self.assertTrue(words, "note matches no word")
                shown = set()
                for word, parent in words:
                    if sentence or parent is None or parent not in self.sentences_with(work, surface):
                        self.assertEqual(word["data-source"], "book-review")
                        self.assertEqual(json.loads(word["data-meanings-ko"]), note["meanings_ko"])
                        shown.add(word["data-reading"])
                # The furigana the author printed wins over a book-wide note, but a note no word follows is wrong.
                if shown and "surface_reading" in note:
                    self.assertIn(note["surface_reading"], shown)

    def test_reviewed_books_show_the_furigana_the_author_printed(self):
        from build_aozora_work import SOURCE_ENCODING, WORKS
        from glossary_coverage import REVIEWED_WORKS, book_pages
        from reading_overrides import expand_repeat_marks, hiragana

        def marked(node) -> tuple[str, list[tuple[int, int, str]]]:
            """The text without furigana, and where each printed reading sits in it."""
            for ruby in node.select("ruby"):
                reading = "".join(rt.get_text() for rt in ruby.select("rt"))
                for part in ruby.select("rt, rp"):
                    part.decompose()
                ruby.replace_with(f"\ue000{ruby.get_text()}\ue001{reading}\ue002")
            text, spans = "", []
            for part in re.split("(\ue000.*?\ue002)", re.sub(r"\s", "", node.get_text())):
                base, _, reading = part.strip("\ue000\ue002").partition("\ue001")
                if base and reading:
                    spans.append((len(text), len(text) + len(base), hiragana(expand_repeat_marks(reading))))
                text += base
            return text, spans

        pages = book_pages(SITE)
        for work in WORKS.values():
            source = ROOT / work.source_html
            if work.work_id not in REVIEWED_WORKS or not source.is_file() or not pages[work.work_id]:
                continue
            printed_text, printed = marked(
                BeautifulSoup(source.read_text(encoding=SOURCE_ENCODING), "html.parser").select_one(".main_text")
            )
            position = 0
            for path in pages[work.work_id]:
                for sentence in BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser").select("#reading-area .tts-sentence"):
                    text, shown = marked(sentence)
                    found = printed_text.find(text, position, position + 3000 + len(text))
                    if found < 0:  # A sentence with a kanji Aozora shows as an image reads differently in the source.
                        continue
                    position = found + len(text)
                    for start, end, reading in printed:
                        if found <= start and end <= position:
                            over = "".join(r for a, b, r in shown if a + found < end and start < b + found)
                            with self.subTest(page=path.name, sentence=sentence["id"], word=printed_text[start:end]):
                                self.assertIn(reading, over)

    def test_every_lemma_note_is_checked_and_lands_on_a_form_in_the_published_book(self):
        from glossary_coverage import book_pages, meaning_flags, study_words

        pages = book_pages(SITE)
        for work, book in self.books.items():
            words = [word for path in pages[work] for word in study_words(path.read_text(encoding="utf-8"))]
            for lemma, note in book.get("lemmas", {}).items():
                with self.subTest(work=work, lemma=lemma):
                    self.assertEqual(set(note), {"lemma", "reading", "pos_ko", "meanings_ko"})
                    self.assertEqual(meaning_flags(note["meanings_ko"], "book-review"), set())
                    if words:
                        self.assertTrue(any(
                            word["data-lemma"] == note["lemma"] and word["data-source"] == "book-review"
                            and json.loads(word["data-meanings-ko"]) == note["meanings_ko"]
                            for word in words
                        ), "note matches no word")

    def test_names_in_a_reviewed_book_carry_a_korean_note(self):
        page = SITE / "yabunonaka-01-reader.html"
        if not page.is_file():
            self.skipTest("no site/ pages")
        names = BeautifulSoup(page.read_text(encoding="utf-8"), "html.parser").select("#reading-area .reference-word")
        self.assertIn("多襄丸", {name["data-word"] for name in names})
        for name in names:
            with self.subTest(name=name["data-word"]):
                self.assertTrue(json.loads(name["data-meanings-ko"]))

    def sentences_with(self, work: str, surface: str) -> set[str]:
        """Sentence ids where a sentence note overrides the book-wide note for this word."""
        return {
            sentence.split(":")[1]
            for sentence, notes in self.books[work].get("sentences", {}).items()
            if surface in notes
        }


if __name__ == "__main__":
    unittest.main()
