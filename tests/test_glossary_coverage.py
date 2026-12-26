"""Each published book shows a Korean meaning for enough of its words, and a reviewed book for all of them."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
sys.path.insert(0, str(ROOT / "scripts"))


def book(coverage: float, unresolved: int = 0, flagged: int = 0) -> dict:
    return {
        "korean_coverage_percentage": coverage,
        "unresolved": [{"identity": str(index)} for index in range(unresolved)],
        "flagged": [{"identity": str(index)} for index in range(flagged)],
    }


class MeaningFlagTests(unittest.TestCase):
    def test_plain_glosses_pass(self):
        from glossary_coverage import meaning_flags

        for meanings in (["귀뚜라미"], ["하인", "종"], ["(비·눈이) 내리다"], ["펴다 · 펴지다", "(꽃이) 피다"]):
            with self.subTest(meanings=meanings):
                self.assertEqual(meaning_flags(meanings, "kotodana-audit"), set())

    def test_japanese_left_inside_a_meaning_is_flagged(self):
        from glossary_coverage import meaning_flags

        self.assertEqual(meaning_flags(["해고 (暇を出す)"]), {"japanese"})

    def test_pointer_to_another_entry_is_flagged(self):
        from glossary_coverage import meaning_flags

        self.assertEqual(meaning_flags(["→ 다른 항목"]), {"cross-reference"})
        self.assertEqual(meaning_flags(["다른 항목 참조"]), {"cross-reference"})

    def test_dictionary_definitions_are_flagged(self):
        from glossary_coverage import meaning_flags

        for meanings, source in (
            (["7일을 1주기로 하는 시간의 단위"], "ja-wiktionary"),
            (["얼굴 옆의 부드러운 부분을 가리키는 말"], "ja-wiktionary"),
            (["Gryllus bimaculatus"], "jmdict"),
            (["(맥) 얇은 피부"], "ja-wiktionary"),
        ):
            with self.subTest(meanings=meanings):
                self.assertEqual(meaning_flags(meanings, source), {"definition"})

    def test_usage_note_in_brackets_is_only_suspect_in_machine_translated_layers(self):
        from glossary_coverage import meaning_flags

        self.assertEqual(meaning_flags(["(감기가) 들다"], "kotodana-audit"), set())
        self.assertEqual(meaning_flags(["(감기가) 들다"], "kotodana-audit"), set())


class CoverageBarTests(unittest.TestCase):
    def test_bar_is_at_least_ninety_five_percent(self):
        from glossary_coverage import MIN_COVERAGE

        self.assertGreaterEqual(MIN_COVERAGE, 95.0)

    def test_book_below_the_bar_fails(self):
        from glossary_coverage import MIN_COVERAGE, failures

        report = {"books": {"kokoro": book(MIN_COVERAGE - 0.01), "botchan": book(MIN_COVERAGE)}}
        problems = failures(report)
        self.assertEqual(len(problems), 1)
        self.assertIn("kokoro", problems[0])

    def test_reviewed_book_fails_on_any_gap_or_flag(self):
        from glossary_coverage import REVIEWED_WORKS, failures

        reviewed = REVIEWED_WORKS[0]
        self.assertEqual(failures({"books": {reviewed: book(100.0)}}), [])
        self.assertEqual(len(failures({"books": {reviewed: book(99.9, unresolved=1)}})), 1)
        self.assertEqual(len(failures({"books": {reviewed: book(100.0, flagged=1)}})), 1)
        # A book nobody has read through yet may still have meanings to look at.
        self.assertEqual(failures({"books": {"not-reviewed": book(99.0, unresolved=3, flagged=9)}}), [])

    def test_report_counts_words_and_rejects_a_meaningless_non_lookup(self):
        import tempfile

        from glossary_coverage import book_report

        def word(key: str, status: str, meanings: str) -> str:
            return (
                f'<span class="study-word" data-lemma="語" data-key="{key}" data-status="{status}" '
                f"data-source=\"jmdict\" data-meanings-ko='{meanings}'>語</span>"
            )

        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "book-01-reader.html"
            body = word("語␟ご", "jlpt", '["말"]') * 3 + word("謎␟なぞ", "lookup", "[]")
            page.write_text(f'<article id="reading-area">{body}</article>', encoding="utf-8")
            result = book_report([page])
            self.assertEqual(result["eligible_occurrences"], 4)
            self.assertEqual(result["korean_coverage_percentage"], 75.0)
            self.assertEqual([item["identity"] for item in result["unresolved"]], ["謎␟なぞ"])
            page.write_text(f'<article id="reading-area">{word("語␟ご", "jlpt", "[]")}</article>', encoding="utf-8")
            with self.assertRaises(ValueError):
                book_report([page])


def card(word: str, reading: str, meanings: str, kind: str = "study-word") -> str:
    return (
        f'<span class="{kind}" data-word="{word}" data-lemma="{word}" data-key="{word}␟{reading}" '
        f'data-reading="{reading}" data-status="verified" data-source="kotodana-audit" '
        f"data-meanings-ko='{meanings}'>{word}</span>"
    )


def write_page(folder: Path, name: str, body: str) -> Path:
    folder.mkdir(exist_ok=True)
    page = folder / f"{name}-reader.html"
    page.write_text(f'<article id="reading-area">{body}</article>', encoding="utf-8")
    return page


class CardlessWordTests(unittest.TestCase):
    """A kanji with no card has no meaning either, so "100%" must not hide it."""

    BODY = (
        '<p class="eyebrow">夏目漱石 · 青空文庫</p>'
        '<span class="tts-sentence" id="L1">' + card("三", "さん", '["셋"]') + "人が"
        + '<span class="study-word" data-word="飛び上る" data-lemma="飛び上る" data-key="k" data-status="verified" '
        "data-source=\"kotodana-audit\" data-meanings-ko='[\"뛰어오르다\"]'><ruby>飛び上る<rt>とびあがる</rt></ruby></span>"
        + "。その後、<ruby>※<rt>き</rt></ruby>を見た。</span>"
    )

    def test_kanji_outside_any_card_is_found_and_the_byline_is_not_story_text(self):
        from glossary_coverage import cardless_words

        self.assertEqual(cardless_words(f'<article id="reading-area">{self.BODY}</article>'), ["人", "後", "見"])

    def test_the_next_chapter_label_on_the_page_frame_is_not_story_text(self):
        from glossary_coverage import cardless_words

        page = f'<article id="reading-area" data-next-label="二">{self.BODY}</article>'
        self.assertEqual(cardless_words(page), ["人", "後", "見"])

    def test_cardless_words_count_against_the_book(self):
        import tempfile

        from glossary_coverage import REVIEWED_WORKS, book_report, failures

        with tempfile.TemporaryDirectory() as folder:
            page = write_page(Path(folder), "book-01", self.BODY)
            result = book_report([page])
            self.assertEqual(result["eligible_occurrences"], 2)
            self.assertEqual(result["cardless_occurrences"], 3)
            self.assertEqual(result["tappable_coverage_percentage"], 100.0)
            self.assertEqual(result["korean_coverage_percentage"], 40.0)
            self.assertEqual({item["text"] for item in result["cardless"]}, {"人", "後", "見"})
            problems = failures({"books": {REVIEWED_WORKS[0]: {**result, "korean_coverage_percentage": 99.0}}})
            self.assertEqual(len(problems), 1)
            self.assertIn("3 words with no card", problems[0])


class ChangedCardTests(unittest.TestCase):
    """A reviewed book's cards are on record; a card that differs fails until someone accepts it."""

    SWEAT = '<span class="tts-sentence" id="L1">あせを' + card("かい", "かい", '["(땀을) 흘리다"]') + "て</span>"
    TAKEN_OVER = '<span class="tts-sentence" id="L1">あせを' + card("かい", "かい", '["이렇게"]') + "て</span>"

    def test_cards_are_read_with_their_sentence_and_names_count(self):
        from glossary_coverage import page_cards

        page = (
            '<article id="reading-area"><h1>' + card("門", "もん", '["문"]') + "</h1>"
            + self.SWEAT
            + '<span class="tts-sentence" id="L2">'
            + card("多襄丸", "たじょうまる", '["다조마루"]', "reference-word character-name")
            + "</span></article>"
        )
        self.assertEqual(page_cards(page), [
            ("", ("門", "もん", "門", ("문",))),
            ("L1", ("かい", "かい", "かい", ("(땀을) 흘리다",))),
            ("L2", ("多襄丸", "たじょうまる", "多襄丸", ("다조마루",))),
        ])

    def test_a_card_taken_over_in_a_reviewed_book_fails_until_it_is_accepted(self):
        import tempfile

        from glossary_coverage import REVIEWED_WORKS, book_cards, book_report, failures, load_accepted, write_accepted

        work = REVIEWED_WORKS[0]
        with tempfile.TemporaryDirectory() as folder:
            accepted_path = Path(folder) / "accepted.json"
            page = write_page(Path(folder), f"{work}-01", self.SWEAT)
            write_accepted({work: book_cards([page])}, accepted_path)
            accepted = load_accepted(accepted_path)[work]
            self.assertEqual(failures({"books": {work: book_report([page], accepted)}}), [])

            # Same coverage, nothing flagged: only the comparison sees the wrong meaning.
            write_page(Path(folder), f"{work}-01", self.TAKEN_OVER)
            report = book_report([page], accepted)
            self.assertEqual(report["korean_coverage_percentage"], 100.0)
            self.assertEqual(report["flagged"], [])
            problems = failures({"books": {work: report}})
            self.assertEqual(len(problems), 1)
            self.assertIn("かい", problems[0])
            self.assertEqual(report["card_changes"], [{
                "word": "かい",
                "was": [{"reading": "かい", "lemma": "かい", "meanings_ko": ["(땀을) 흘리다"], "occurrences": 1}],
                "now": [{"reading": "かい", "lemma": "かい", "meanings_ko": ["이렇게"], "occurrences": 1}],
            }])

            write_accepted({work: book_cards([page])}, accepted_path)
            self.assertEqual(failures({"books": {work: book_report([page], load_accepted(accepted_path)[work])}}), [])

    def test_a_reviewed_book_with_no_accepted_list_fails(self):
        import tempfile
        from collections import Counter

        from glossary_coverage import REVIEWED_WORKS, book_report, failures

        with tempfile.TemporaryDirectory() as folder:
            page = write_page(Path(folder), f"{REVIEWED_WORKS[0]}-01", self.SWEAT)
            self.assertEqual(len(failures({"books": {REVIEWED_WORKS[0]: book_report([page], Counter())}})), 1)

    def test_comparing_two_builds_lists_changed_cards_and_words_cut_differently(self):
        import tempfile

        from glossary_coverage import compare_builds

        apart = '<span class="tts-sentence" id="L2">' + card("次第", "しだい", '["순서"]') + "に</span>"
        joined = '<span class="tts-sentence" id="L2">' + card("次第に", "しだいに", '["점차"]') + "</span>"
        with tempfile.TemporaryDirectory() as folder:
            before, after = Path(folder) / "before", Path(folder) / "after"
            write_page(before, "botchan-01", self.SWEAT + apart)
            write_page(after, "botchan-01", self.TAKEN_OVER + joined)
            result = compare_builds(before, after)["books"]["botchan"]
            self.assertEqual(
                [(item["word"], item["was"]["meanings_ko"], item["now"]["meanings_ko"], item["first"]) for item in result["changed"]],
                [("かい", ["(땀을) 흘리다"], ["이렇게"], "botchan-01:L1")],
            )
            self.assertEqual(len(result["recut"]), 1)
            self.assertEqual(result["recut"][0]["where"], "botchan-01:L2")
            self.assertEqual([item["word"] for item in result["recut"][0]["was"]], ["次第"])
            self.assertEqual([item["word"] for item in result["recut"][0]["now"]], ["次第に"])
            # An unchanged build has nothing to read.
            same = compare_builds(after, after)["books"]["botchan"]
            self.assertEqual((same["changed"], same["recut"]), ([], []))


class PublishedCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from glossary_coverage import book_pages, coverage_report

        if not any(book_pages(SITE).values()):
            raise unittest.SkipTest("no site/ pages")
        cls.report = coverage_report(SITE)

    def test_every_book_meets_the_bar(self):
        from glossary_coverage import MIN_COVERAGE
        from publish_site import PUBLIC_WORKS

        self.assertEqual(sorted(self.report["books"]), sorted(PUBLIC_WORKS))
        for work, result in self.report["books"].items():
            with self.subTest(work=work):
                self.assertGreater(result["eligible_occurrences"], 0)
                self.assertGreaterEqual(result["korean_coverage_percentage"], MIN_COVERAGE)

    def test_reviewed_books_have_no_gaps_and_nothing_to_look_at(self):
        from glossary_coverage import REVIEWED_WORKS, failures

        self.assertEqual(failures(self.report), [])
        for work in REVIEWED_WORKS:
            with self.subTest(work=work):
                result = self.report["books"][work]
                self.assertEqual(result["card_changes"], [])
                self.assertEqual(result["korean_coverage_percentage"], 100.0)
                self.assertEqual(result["cardless"], [])
                self.assertEqual(result["unresolved"], [])
                self.assertEqual(result["flagged"], [])


if __name__ == "__main__":
    unittest.main()
