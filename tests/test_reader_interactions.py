import sys
import unittest
from pathlib import Path

from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[1]
READER_PATH = ROOT / "library-prologue-reader.html"
sys.path.insert(0, str(ROOT / "scripts"))


@unittest.skipUnless((ROOT / "library-prologue-reader.html").is_file(), "local-only reader template (gitignored) missing")
class ReaderInteractionContractTests(unittest.TestCase):
    def test_reference_actions_stay_hidden_despite_action_display_styles(self):
        html = READER_PATH.read_text(encoding="utf-8")
        soup = BeautifulSoup(html, "html.parser")
        card = soup.select_one("#glossary-card")
        self.assertIsNotNone(card)
        self.assertEqual(card.get("aria-label"), "単語の意味")
        self.assertIn("#glossary-card [hidden] { display: none; }", html)
        for action in ("save-word", "mark-known", "dictionary-link"):
            self.assertIsNotNone(card.select_one(f"#{action}"))

    def test_root_reader_study_words_use_current_glossary_attributes(self):
        soup = BeautifulSoup(READER_PATH.read_text(encoding="utf-8"), "html.parser")
        study_words = soup.select("#novel-body .study-word")
        if not study_words:
            self.skipTest("local template has no rendered chapter")

        self.assertTrue(study_words)
        for word in study_words:
            self.assertIn("data-key", word.attrs)
            self.assertIn("data-meanings-ko", word.attrs)
            self.assertNotIn("data-meaning", word.attrs)

    def test_hover_reveals_only_furigana_and_click_opens_meaning(self):
        html = READER_PATH.read_text(encoding="utf-8")

        self.assertIn("pointerover", html)
        self.assertIn("revealFurigana(word)", html)
        self.assertNotIn("pointerenter', () => openGlossary", html)
        self.assertIn("openGlossary(word)", html)
        self.assertNotIn("querySelectorAll('.study-word, .reference-word').forEach", html)

    def test_card_has_status_lemma_source_and_meaning_fields(self):
        soup = BeautifulSoup(READER_PATH.read_text(encoding="utf-8"), "html.parser")

        for selector in (
            "#glossary-status",
            "#glossary-lemma",
            "#glossary-source",
            "#glossary-meaning",
        ):
            self.assertIsNotNone(soup.select_one(selector))

    def test_glossary_uses_all_task_6_metadata_without_fake_lookup_meaning(self):
        html = READER_PATH.read_text(encoding="utf-8")

        self.assertIn("JSON.parse(word.dataset.meaningsKo || '[]')", html)
        self.assertIn("'verified': '검증됨'", html)
        self.assertIn("'auto': '자동 뜻풀이'", html)
        self.assertIn("'jlpt': 'JLPT'", html)
        self.assertIn("'lookup': '사전 확인'", html)
        self.assertIn("STATUS_LABELS[word.dataset.status]", html)
        self.assertIn("word.dataset.source", html)
        self.assertIn("word.dataset.sourceId", html)
        self.assertNotIn("word.dataset.meaning;", html)

    def test_reader_credits_jmdict_and_edrdg(self):
        soup = BeautifulSoup(READER_PATH.read_text(encoding="utf-8"), "html.parser")
        credit = soup.select_one("#dictionary-credit")

        self.assertIsNotNone(credit)
        self.assertIn("JMdict", credit.get_text())
        self.assertIn("EDRDG", credit.get_text())
        self.assertTrue(credit.select_one('a[href="data/JMDICT-LICENSE.txt"]'))
        self.assertTrue(
            credit.select_one('a[href="https://www.edrdg.org/edrdg/licence.html"]')
        )

    def test_keyboard_and_dismissal_actions_use_glossary_contract(self):
        html = READER_PATH.read_text(encoding="utf-8")

        self.assertIn("event.key === 'Enter' || event.key === ' '", html)
        self.assertIn("openGlossary(word)", html)
        self.assertIn("event.key === 'Escape'", html)
        self.assertIn("closeGlossary()", html)
        self.assertIn("closingWord.blur()", html)
        self.assertIn("closingWord.classList.remove('is-reading-visible')", html)

    def test_known_words_use_shared_key_and_keep_library_notebook(self):
        html = READER_PATH.read_text(encoding="utf-8")

        self.assertIn("const STORAGE_KEY = 'library-forgetful-words-v1'", html)
        self.assertIn("const KNOWN_STORAGE_KEY = 'study-known-words-v1'", html)
        self.assertIn("const LEGACY_KNOWN_STORAGE_KEY = 'library-known-words-v1'", html)
        self.assertIn("migrateSharedKnownWords()", html)
        self.assertIn("library-word-notebook.json", html)

    def test_glossary_actions_confirm_without_closing(self):
        html = READER_PATH.read_text(encoding="utf-8")
        soup = BeautifulSoup(html, "html.parser")
        save = soup.select_one("#save-word")
        known = soup.select_one("#mark-known")
        self.assertIsNotNone(save)
        self.assertIsNotNone(known)
        self.assertEqual(save.get_text(strip=True), "＋ 단어장에 추가")
        self.assertEqual(known.get_text(strip=True), "✓ 이미 알아요")
        self.assertIn("syncGlossaryActions", html)
        self.assertIn("'추가됨'", html)
        self.assertIn("'숨김'", html)
        mark_known = html[html.index("const markKnown ="): html.index("const restoreKnown")]
        self.assertIn("syncGlossaryActions", mark_known)
        self.assertNotIn("closeGlossary()", mark_known)
        save_word = html[html.index("const saveWord ="): html.index("const removeWord")]
        self.assertIn("syncGlossaryActions", save_word)

    def test_known_word_identity_uses_data_key_and_migrates_legacy_keys(self):
        html = READER_PATH.read_text(encoding="utf-8")

        self.assertIn("word.dataset.key", html)
        self.assertIn(
            "`${word.dataset.lemma || word.dataset.word || ''}␟${word.dataset.reading || ''}`",
            html,
        )
        self.assertIn("`${word.dataset.lemma}|${word.dataset.reading}`", html)
        self.assertIn("legacyKey === word.dataset.lemma", html)
        self.assertIn("delete words[legacyKey]", html)

    def test_missing_meanings_metadata_defaults_to_an_empty_list(self):
        html = READER_PATH.read_text(encoding="utf-8")

        self.assertIn("JSON.parse(word.dataset.meaningsKo || '[]')", html)

    def test_reader_header_links_back_to_the_library(self):
        html = READER_PATH.read_text(encoding="utf-8")
        soup = BeautifulSoup(html, "html.parser")
        library_link = soup.select_one('a.toc-link[href="library-reader.html"]')

        self.assertIsNotNone(library_link)
        self.assertEqual(library_link.get_text(strip=True), "目次")
        self.assertEqual(library_link.get("target"), "_parent")
        self.assertIn("tocLink.addEventListener", html)
        self.assertIn("brand-row", html)

    def test_lookup_glossary_and_notebook_show_missing_korean_meaning(self):
        html = READER_PATH.read_text(encoding="utf-8")

        self.assertIn("한국어 뜻이 없습니다. 사전에서 확인하세요.", html)
        self.assertIn("한국어 뜻 없음", html)

    def test_no_duplicate_touch_listener_is_registered(self):
        html = READER_PATH.read_text(encoding="utf-8")

        self.assertNotIn("touchstart", html)
        self.assertNotIn("touchend", html)

    def test_tts_controls_speak_japanese_without_furigana(self):
        html = READER_PATH.read_text(encoding="utf-8")
        soup = BeautifulSoup(html, "html.parser")

        self.assertIsNotNone(soup.select_one("#tts-play"))
        self.assertIsNotNone(soup.select_one("#tts-stop"))
        self.assertIsNotNone(soup.select_one("#tts-slower"))
        self.assertIsNotNone(soup.select_one("#tts-faster"))
        self.assertIn("/* tts */", html)
        self.assertIn("speechSynthesis", html)
        self.assertIn("utterance.lang = 'ja-JP'", html)
        self.assertIn("const TTS_RATE_KEY = 'library-tts-rate-v1'", html)
        self.assertIn("copy.querySelectorAll('rt, rp')", html)
        self.assertIn("#novel-body .tts-sentence", html)
        self.assertIn("is-tts-current", html)
        self.assertNotIn("is-tts-word", html)
        self.assertNotIn("event.charIndex", html)
        self.assertIn("/audio_query?text=", html)
        self.assertIn("/synthesis?speaker=", html)
        self.assertIn("VOICEVOXを起動し、http://127.0.0.1:18768", html)
        self.assertIn("query.prePhonemeLength", html)
        self.assertIn("prefetchTtsClips", html)
        self.assertIn("TTS_CLIP_VERSION", html)
        self.assertIn("/speakers", html)
        self.assertIn("TTS_SPEAKER_MALE", html)
        self.assertIn("const TTS_CAST =", html)
        self.assertIn("const TTS_SINGLE_SPEAKER = false;", html)
        self.assertIn("const TTS_ENABLED = true;", html)
        self.assertIn("if (TTS_ENABLED)", html)
        self.assertIn("writing-mode: vertical-rl", html)
        self.assertIn("document.querySelector('article.novel')", html)
        self.assertNotIn(".novel:not(.wagahai)", html)
        self.assertIn("reader-header.is-hidden", html)
        self.assertIn("tategakiArticle.scrollBy", html)
        self.assertIn("mountChapterNav", html)
        self.assertIn("dataset.nextHref", html)
        self.assertIn(".chapter-next", html)
        self.assertIn("speakerForBlock", html)
        self.assertIn("characterForBlock", html)
        self.assertIn("moodForText", html)
        self.assertIn("findVoiceStyleId", html)
        self.assertNotIn("TTS_AUTHOR_SPEAKERS", html)
        self.assertIn("reader-tts-clips-v1", html)
        self.assertIn("/__tts?key=", html)
        self.assertIsNotNone(soup.select_one("#tts-engine"))
        self.assertIsNotNone(soup.select_one("#open-settings"))
        self.assertIsNotNone(soup.select_one("#reader-settings-panel"))
        self.assertEqual(soup.select_one("#open-settings").get_text(strip=True), "設定")
        self.assertNotIn("글자 크기", html)

    def test_paragraph_click_starts_tts_without_opening_glossary(self):
        html = READER_PATH.read_text(encoding="utf-8")
        handler = html[html.index("document.getElementById('novel-body').addEventListener('click'"):]
        handler = handler[: handler.index("playTts(index);") + len("playTts(index);")]

        self.assertIn("event.target.closest('.study-word, .reference-word')", handler)
        self.assertIn("#novel-body .tts-sentence, #novel-body > p:not(.blank), #novel-body > figure.vn-line", handler)
        self.assertIn("playTts(index)", handler)
        self.assertNotIn("openGlossary", handler)


@unittest.skipUnless(
    (ROOT / "scripts" / "reader_sources.json").is_file() and (ROOT / "library-reader.html").is_file(),
    "local chapter library",
)
class LibraryInteractionContractTests(unittest.TestCase):
    def test_library_persists_last_reader_and_collapses_route_groups(self):
        from build_readers import build_main_library

        html = build_main_library(ROOT).read_text(encoding="utf-8")

        self.assertIn("const LAST_READER_KEY = 'library-last-reader-v1'", html)
        self.assertIn("localStorage.setItem(LAST_READER_KEY, link.getAttribute('href'))", html)
        self.assertIn("localStorage.getItem(LAST_READER_KEY)", html)
        self.assertIn("link.getAttribute('href') === saved", html)
        self.assertIn("link.dataset.readerId === saved", html)
        self.assertIn("classList.toggle('is-collapsed'", html)
        self.assertIn("querySelector('.route-toggle')", html)
        self.assertIn("aria-expanded", html)
        self.assertIn("expandOnly(restored.closest('.route-group'))", html)
        self.assertIn("textContent === 'プロローグ'", html)


if __name__ == "__main__":
    unittest.main()
