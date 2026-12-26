import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
sys.path.insert(0, str(ROOT / "scripts"))


def span(surface: str, lemma: str, reading: str, lemma_reading: str, normalized: str = ""):
    from glossary_models import LearningSpan

    return LearningSpan(
        surface=surface,
        lemma=lemma,
        reading=reading,
        lemma_reading=lemma_reading,
        normalized=normalized,
        pos=("動詞",),
        start=0,
        end=len(surface),
    )


def fixture_store():
    from glossary_store import GlossaryStore, known_word_key

    verified = {
        "entries": {
            known_word_key("見つける", "みつける"): {
                "lemma": "見つける",
                "reading": "みつける",
                "pos_ko": "동사",
                "meanings_ko": ["찾다"],
                "status": "verified",
                "source": "manual",
                "source_id": None,
            }
        },
        "surface_overrides": {
            "見つけた": {
                "lemma": "見つける",
                "reading": "みつける",
                "pos_ko": "동사",
                "meanings_ko": ["찾아냈다"],
                "status": "verified",
                "source": "manual",
                "source_id": "example",
            }
        },
    }
    automatic = {
        known_word_key("自動語", "じどうご"): {
            "lemma": "自動語",
            "reading": "じどうご",
            "pos_ko": "명사",
            "meanings_ko": ["자동어"],
            "status": "auto",
            "source": "jmdict-codex",
            "source_id": "1",
        }
    }
    return GlossaryStore(verified, automatic)


class GlossaryStoreTests(unittest.TestCase):
    def test_resolution_precedence_is_surface_then_lemma_then_auto_then_lookup(self):
        store = fixture_store()

        self.assertEqual(
            store.resolve(span("見つけた", "見つける", "みつけた", "みつける")).meanings_ko,
            ("찾아냈다",),
        )
        self.assertEqual(
            store.resolve(span("見つけて", "見つける", "みつけて", "みつける")).status,
            "verified",
        )
        self.assertEqual(
            store.resolve(span("自動語", "自動語", "じどうご", "じどうご")).status,
            "auto",
        )
        unresolved = store.resolve(span("未知語", "未知語", "みちご", "みちご"))
        self.assertEqual(unresolved.status, "lookup")
        self.assertEqual(unresolved.meanings_ko, ())

    def test_inflections_share_canonical_identity_but_homograph_readings_do_not(self):
        from glossary_store import known_word_key

        past = span("見つけた", "見つける", "みつけた", "みつける")
        connective = span("見つけて", "見つける", "みつけて", "みつける")
        self.assertEqual(
            known_word_key(past.lemma, past.lemma_reading),
            known_word_key(connective.lemma, connective.lemma_reading),
        )
        self.assertNotEqual(
            known_word_key("生", "せい"),
            known_word_key("生", "なま"),
        )

    def test_entry_rejects_unlabeled_or_meaningful_lookup_records(self):
        from glossary_models import GlossaryEntry

        with self.assertRaises(ValueError):
            GlossaryEntry("空", "そら", "명사", (), "verified", "manual", None)
        with self.assertRaises(ValueError):
            GlossaryEntry("空", "そら", "명사", ("하늘",), "lookup", "fallback", None)
        with self.assertRaises(ValueError):
            GlossaryEntry("空", "そら", "명사", ("하늘",), "guessed", "manual", None)

    def test_store_loads_layer_files_without_promoting_auto_to_verified(self):
        from glossary_store import GlossaryStore, known_word_key

        with tempfile.TemporaryDirectory() as temporary_directory:
            directory = Path(temporary_directory)
            verified_path = directory / "verified.json"
            automatic_path = directory / "auto.json"
            verified_path.write_text(json.dumps({"entries": {}}), encoding="utf-8")
            automatic_path.write_text(json.dumps({
                known_word_key("自動語", "じどうご"): {
                    "lemma": "自動語", "reading": "じどうご", "pos_ko": "명사",
                    "meanings_ko": ["자동어"], "status": "auto",
                    "source": "jmdict-codex", "source_id": "1",
                }
            }), encoding="utf-8")

            entry = GlossaryStore.from_files(verified_path, automatic_path).resolve(
                span("自動語", "自動語", "じどうご", "じどうご")
            )

        self.assertEqual(entry.status, "auto")
        self.assertEqual(entry.meanings_ko, ("자동어",))

    def test_auto_record_uses_jmdict_seq_as_source_id(self):
        from glossary_store import GlossaryStore, known_word_key

        store = GlossaryStore(
            {"entries": {}},
            {
                known_word_key("少女", "しょうじょ"): {
                    "lemma": "少女",
                    "reading": "しょうじょ",
                    "pos_ko": "명사",
                    "meanings_ko": ["소녀"],
                    "status": "auto",
                    "source": "jmdict-codex",
                    "jmdict_seq": "1580290",
                }
            },
        )

        entry = store.resolve(span("少女", "少女", "しょうじょ", "しょうじょ"))

        self.assertEqual(entry.status, "auto")
        self.assertEqual(entry.source_id, "1580290")

    def test_store_rejects_auto_record_from_verified_layer(self):
        from glossary_store import GlossaryStore, known_word_key

        automatic_record = {
            "lemma": "自動語", "reading": "じどうご", "pos_ko": "명사",
            "meanings_ko": ["자동어"], "status": "auto",
            "source": "jmdict-codex", "source_id": "1",
        }

        with self.assertRaisesRegex(ValueError, "verified.*auto"):
            GlossaryStore(
                {"entries": {known_word_key("自動語", "じどうご"): automatic_record}},
                {},
            )

    def test_store_rejects_verified_record_from_auto_layer(self):
        from glossary_store import GlossaryStore, known_word_key

        verified_record = {
            "lemma": "검증어", "reading": "けんしょうご", "pos_ko": "명사",
            "meanings_ko": ["검증어"], "status": "verified",
            "source": "manual", "source_id": None,
        }

        with self.assertRaisesRegex(ValueError, "auto.*verified"):
            GlossaryStore({}, {known_word_key("検証語", "けんしょうご"): verified_record})

    @unittest.skipUnless((ROOT / "scripts" / "glossary_auto_ko.json").is_file(), "local automatic glossary")
    def test_clipped_grammar_lemmas_defer_to_jlpt(self):
        from glossary_store import GlossaryStore

        store = GlossaryStore.from_files(
            ROOT / "scripts" / "glossary_verified_ko.json",
            ROOT / "scripts" / "glossary_auto_ko.json",
        )
        for lemma in ("はず", "つもり", "ろくに", "わけ", "せい"):
            entry = store.resolve(span(lemma, lemma, lemma, lemma))
            self.assertEqual(entry.status, "jlpt", lemma)
            self.assertTrue(entry.meanings_ko, lemma)
        anagachi = store.resolve(span("あながち", "あながち", "あながち", "あながち"))
        self.assertEqual(anagachi.status, "verified")

    def test_jlpt_layer_wins_over_auto_but_loses_to_verified(self):
        from glossary_store import GlossaryStore, known_word_key

        identity = known_word_key("会う", "あう")
        verified_identity = known_word_key("見つける", "みつける")
        store = GlossaryStore(
            {
                "entries": {
                    verified_identity: {
                        "lemma": "見つける",
                        "reading": "みつける",
                        "pos_ko": "동사",
                        "meanings_ko": ["찾다"],
                        "status": "verified",
                        "source": "manual",
                    }
                }
            },
            {
                identity: {
                    "lemma": "会う",
                    "reading": "あう",
                    "pos_ko": "동사",
                    "meanings_ko": ["자동 번역 만나다"],
                    "status": "auto",
                    "source": "jmdict-codex",
                    "source_id": "1",
                }
            },
            jlpt={
                "entries": {
                    identity: {
                        "lemma": "会う",
                        "reading": "あう",
                        "pos_ko": "동사",
                        "meanings_ko": ["만나다"],
                        "status": "jlpt",
                        "source": "jmdict",
                        "jlpt_level": "N5",
                    }
                }
            },
        )

        meeting = store.resolve(span("会った", "会う", "あった", "あう"))
        self.assertEqual(meeting.status, "jlpt")
        self.assertEqual(meeting.meanings_ko, ("만나다",))
        self.assertEqual(meeting.jlpt_level, "N5")
        self.assertEqual(
            store.resolve(span("見つけて", "見つける", "みつけて", "みつける")).status,
            "verified",
        )

    def test_jlpt_unique_lemma_fallback_matches_when_reading_differs(self):
        from glossary_store import GlossaryStore, known_word_key

        identity = known_word_key("青い", "あおい")
        store = GlossaryStore(
            {"entries": {}},
            {},
            jlpt={
                "entries": {
                    identity: {
                        "lemma": "青い",
                        "reading": "あおい",
                        "pos_ko": "형용사",
                        "meanings_ko": ["파랗다"],
                        "status": "jlpt",
                        "source": "jmdict",
                        "jlpt_level": "N5",
                    }
                }
            },
        )

        entry = store.resolve(span("青い", "青い", "あおい", "あをい"))
        self.assertEqual(entry.status, "jlpt")
        self.assertEqual(entry.meanings_ko, ("파랗다",))

    def test_automatic_exact_reading_wins_over_same_spelling_with_another_reading(self):
        from glossary_store import GlossaryStore, known_word_key

        def record(reading, meaning, status):
            return {
                "lemma": "間", "reading": reading, "pos_ko": "명사",
                "meanings_ko": [meaning], "status": status, "source": "jmdict",
            }

        store = GlossaryStore(
            {"entries": {}},
            {known_word_key("間", "あいだ"): record("あいだ", "동안", "auto")},
            jlpt={"entries": {known_word_key("間", "ま"): record("ま", "틈", "jlpt")}},
        )

        self.assertEqual(store.resolve(span("間", "間", "あいだ", "あいだ")).meanings_ko, ("동안",))
        self.assertEqual(store.resolve(span("間", "間", "ま", "ま")).meanings_ko, ("틈",))

    def test_normalized_kanji_identity_matches_jlpt(self):
        from glossary_store import GlossaryStore, known_word_key

        identity = known_word_key("物", "もの")
        store = GlossaryStore(
            {"entries": {}},
            {},
            jlpt={
                "entries": {
                    identity: {
                        "lemma": "物",
                        "reading": "もの",
                        "pos_ko": "명사",
                        "meanings_ko": ["물건 · 것"],
                        "status": "jlpt",
                        "source": "jmdict",
                        "jlpt_level": "N4",
                    }
                }
            },
        )
        entry = store.resolve(span("もの", "もの", "もの", "もの", "物"))
        self.assertEqual(entry.status, "jlpt")
        self.assertEqual(entry.meanings_ko, ("물건 · 것",))

    def test_existence_kana_matches_auto_aru(self):
        from glossary_store import GlossaryStore, known_word_key

        identity = known_word_key("在る", "ある")
        store = GlossaryStore(
            {"entries": {}},
            {
                identity: {
                    "lemma": "在る",
                    "reading": "ある",
                    "pos_ko": "동사",
                    "meanings_ko": ["이다", "살다", "가지다"],
                    "status": "auto",
                    "source": "jmdict-codex",
                }
            },
        )
        entry = store.resolve(span("ある", "ある", "ある", "ある", "有る"))
        self.assertEqual(entry.status, "auto")
        self.assertEqual(entry.meanings_ko, ("이다", "살다", "가지다"))

    def test_when_kana_does_not_steal_five(self):
        from glossary_store import GlossaryStore, known_word_key

        identity = known_word_key("五", "いつ")
        store = GlossaryStore(
            {"entries": {}},
            {},
            jlpt={
                "entries": {
                    identity: {
                        "lemma": "五",
                        "reading": "いつ",
                        "pos_ko": "명사",
                        "meanings_ko": ["다섯"],
                        "status": "jlpt",
                        "source": "jmdict",
                        "jlpt_level": "N5",
                    }
                }
            },
        )
        entry = store.resolve(span("いつ", "いつ", "いつ", "いつ", "いつ"))
        self.assertEqual(entry.status, "lookup")

    def test_occurrence_key_joins_stable_fields(self):
        from glossary_store import occurrence_key

        self.assertEqual(
            occurrence_key("prologue", "L1", "これ", "これ", 0),
            "prologue\u241fL1\u241fこれ\u241fこれ\u241f0",
        )

    def test_context_occurrence_beats_context_lemma_and_jlpt(self):
        from glossary_store import GlossaryStore, known_word_key

        identity = known_word_key("これ", "これ")
        store = GlossaryStore(
            {"entries": {}},
            {},
            jlpt={
                "entries": {
                    identity: {
                        "lemma": "これ",
                        "reading": "これ",
                        "pos_ko": "대명사",
                        "meanings_ko": ["이것", "이 사람", "지금"],
                        "status": "jlpt",
                        "source": "jmdict",
                        "jlpt_level": "N5",
                    }
                }
            },
            context={
                "entries": {
                    identity: {
                        "lemma": "これ",
                        "reading": "これ",
                        "pos_ko": "대명사",
                        "meanings_ko": ["이것"],
                        "status": "jlpt",
                        "source": "kotodana-context",
                        "jlpt_level": "N5",
                    }
                },
                "occurrence_overrides": {
                    "prologue\u241fL1\u241fこれ\u241fこれ\u241f0": {
                        "lemma": "これ",
                        "reading": "これ",
                        "pos_ko": "대명사",
                        "meanings_ko": ["이 사람"],
                        "status": "jlpt",
                        "source": "kotodana-context",
                        "jlpt_level": "N5",
                    }
                },
            },
        )
        default = store.resolve(span("これ", "これ", "これ", "これ"))
        self.assertEqual(default.meanings_ko, ("이것",))
        self.assertEqual(default.source, "kotodana-context")
        person = store.resolve(
            span("これ", "これ", "これ", "これ"),
            occurrence_key="prologue\u241fL1\u241fこれ\u241fこれ\u241f0",
        )
        self.assertEqual(person.meanings_ko, ("이 사람",))

    def test_worldview_beats_jlpt_and_loses_to_verified(self):
        from glossary_store import GlossaryStore, known_word_key

        identity = known_word_key("星渡り", "ほし渡り")
        verified_identity = known_word_key("見つける", "みつける")
        store = GlossaryStore(
            {
                "entries": {
                    verified_identity: {
                        "lemma": "見つける",
                        "reading": "みつける",
                        "pos_ko": "동사",
                        "meanings_ko": ["찾다"],
                        "status": "verified",
                        "source": "manual",
                    }
                }
            },
            {},
            jlpt={
                "entries": {
                    identity: {
                        "lemma": "星渡り",
                        "reading": "ほし渡り",
                        "pos_ko": "명사",
                        "meanings_ko": ["별을 건너다"],
                        "status": "jlpt",
                        "source": "jmdict",
                        "jlpt_level": "N1",
                    }
                }
            },
            worldview={
                "entries": {
                    identity: {
                        "lemma": "星渡り",
                        "reading": "ほし渡り",
                        "pos_ko": "명사",
                        "meanings_ko": ["별 건너기"],
                        "status": "verified",
                        "source": "worldview",
                    }
                },
                "phrase_entries": {
                    "星渡り": {
                        "lemma": "星渡り",
                        "reading": "ほし渡り",
                        "lemma_reading": "ほし渡り",
                        "pos": ["句"],
                    }
                },
            },
        )
        entry = store.resolve(span("星渡り", "星渡り", "ほし渡り", "ほし渡り"))
        self.assertEqual(entry.status, "verified")
        self.assertEqual(entry.source, "worldview")
        self.assertEqual(entry.meanings_ko, ("별 건너기",))
        self.assertIn("星渡り", store.phrase_entries)
        self.assertEqual(
            store.resolve(span("見つけて", "見つける", "みつけて", "みつける")).status,
            "verified",
        )

    def test_verified_still_beats_context(self):
        from glossary_store import GlossaryStore, known_word_key

        identity = known_word_key("見つける", "みつける")
        store = GlossaryStore(
            {
                "entries": {
                    identity: {
                        "lemma": "見つける",
                        "reading": "みつける",
                        "pos_ko": "동사",
                        "meanings_ko": ["찾다"],
                        "status": "verified",
                        "source": "manual",
                    }
                }
            },
            {},
            context={
                "entries": {
                    identity: {
                        "lemma": "見つける",
                        "reading": "みつける",
                        "pos_ko": "동사",
                        "meanings_ko": ["발견하다"],
                        "status": "jlpt",
                        "source": "kotodana-context",
                    }
                }
            },
        )
        entry = store.resolve(span("見つけて", "見つける", "みつけて", "みつける"))
        self.assertEqual(entry.status, "verified")
        self.assertEqual(entry.meanings_ko, ("찾다",))

    def test_lookup_with_empty_pos_is_meaning_free(self):
        from glossary_store import GlossaryStore
        from glossary_models import LearningSpan

        unresolved = GlossaryStore({"entries": {}}, {}).resolve(LearningSpan(
            surface="未知語",
            lemma="未知語",
            reading="みちご",
            lemma_reading="みちご",
            pos=(),
            start=0,
            end=3,
        ))

        self.assertEqual((unresolved.status, unresolved.pos_ko, unresolved.meanings_ko), ("lookup", "", ()))


class JMdictSubsetTests(unittest.TestCase):
    @unittest.skipUnless((ROOT / "scripts" / "build_jmdict_subset.py").is_file(), "local JMdict builder")
    def test_jmdict_match_respects_reading_restrictions(self):
        from build_jmdict_subset import build_subset

        subset = build_subset(
            FIXTURES / "jmdict-small.xml.gz",
            {("生", "せい"), ("生", "なま")},
        )

        self.assertEqual([entry["jmdict_seq"] for entry in subset["生␟せい"]], ["100"])
        self.assertEqual([entry["jmdict_seq"] for entry in subset["生␟なま"]], ["200"])
        self.assertEqual(
            subset["生␟せい"][0]["senses"],
            [{"pos": ["noun"], "meanings_en": ["life", "existence"]}],
        )

    @unittest.skipUnless((ROOT / "scripts" / "build_jmdict_subset.py").is_file(), "local JMdict builder")
    def test_jmdict_normalizes_katakana_readings_for_kana_only_entries(self):
        from build_jmdict_subset import build_subset

        subset = build_subset(FIXTURES / "jmdict-small.xml.gz", {("ドア", "どあ")})

        self.assertEqual(subset["ドア␟どあ"][0]["readings"], ["どあ"])
        self.assertEqual(subset["ドア␟どあ"][0]["meanings_en"], ["door"])

    @unittest.skipUnless((ROOT / "scripts" / "build_jmdict_subset.py").is_file(), "local JMdict builder")
    def test_jmdict_senses_honor_spelling_and_reading_restrictions(self):
        from build_jmdict_subset import build_subset

        subset = build_subset(
            FIXTURES / "jmdict-small.xml.gz",
            {("速い", "はやい"), ("早い", "はやい"), ("上る", "のぼる"), ("上る", "あがる")},
        )

        self.assertEqual(subset["速い␟はやい"][0]["meanings_en"], ["fast"])
        self.assertEqual(subset["早い␟はやい"][0]["meanings_en"], ["early"])
        self.assertEqual(subset["上る␟のぼる"][0]["meanings_en"], ["to climb"])
        self.assertEqual(subset["上る␟あがる"][0]["meanings_en"], ["to climb", "to rise"])

    @unittest.skipUnless((ROOT / "scripts" / "build_jmdict_subset.py").is_file(), "local JMdict builder")
    def test_jmdict_does_not_apply_no_kanji_readings_to_kanji_spellings(self):
        from build_jmdict_subset import build_subset

        subset = build_subset(FIXTURES / "jmdict-small.xml.gz", {("仮名", "かな")})

        self.assertNotIn("仮名␟かな", subset)

    @unittest.skipUnless((ROOT / "scripts" / "validate_glossary_data.py").is_file(), "local glossary validator")
    def test_auto_record_retains_english_source_and_korean_candidates(self):
        from validate_glossary_data import validate_auto_record

        validate_auto_record({
            "lemma": "見つける", "reading": "みつける",
            "pos_ko": "동사",
            "jmdict_pos": ["Ichidan verb", "transitive verb"],
            "meanings_en": ["to discover", "to find"],
            "meanings_ko": ["발견하다", "찾아내다"], "jmdict_seq": "1587720",
            "status": "auto", "source": "jmdict-codex", "generated_on": "2026-08-19",
            "translation_reference": "codex-manual-review",
        })

    @unittest.skipUnless((ROOT / "scripts" / "validate_glossary_data.py").is_file(), "local glossary validator")
    def test_auto_validation_rejects_invalid_candidate_records(self):
        from validate_glossary_data import validate_auto_records

        valid = {
            "lemma": "見つける", "reading": "みつける",
            "pos_ko": "동사",
            "jmdict_pos": ["Ichidan verb", "transitive verb"],
            "meanings_en": ["to discover"], "meanings_ko": ["발견하다"],
            "jmdict_seq": "1587720", "status": "auto", "source": "jmdict-codex",
            "generated_on": "2026-08-19", "translation_reference": "codex-manual-review",
        }
        invalid_records = [
            {**valid, "meanings_en": []},
            {**valid, "meanings_ko": []},
            {key: value for key, value in valid.items() if key != "pos_ko"},
            {key: value for key, value in valid.items() if key != "jmdict_pos"},
            {key: value for key, value in valid.items() if key != "jmdict_seq"},
            {**valid, "status": "verified"},
            {**valid, "source": "manual"},
            {**valid, "meanings_ko": ["discover"]},
            {key: value for key, value in valid.items() if key != "translation_reference"},
            {**valid, "translation_reference": "unreviewed-machine-translation"},
        ]

        for record in invalid_records:
            with self.subTest(record=record):
                with self.assertRaises(ValueError):
                    validate_auto_records({"見つける␟みつける": record})

        with self.assertRaises(ValueError):
            validate_auto_records({
                "見つける␟みつける": valid,
                "別のキー": valid,
            })

    @unittest.skipUnless((ROOT / "scripts" / "validate_glossary_data.py").is_file(), "local glossary validator")
    def test_auto_validation_rejects_pos_incompatible_with_retained_jmdict_pos(self):
        from validate_glossary_data import validate_auto_record

        base = {
            "lemma": "事実", "reading": "じじつ",
            "meanings_en": ["fact"], "meanings_ko": ["사실"],
            "jmdict_seq": "1313960", "status": "auto",
            "source": "jmdict-codex", "generated_on": "2026-08-19",
            "translation_reference": "codex-manual-review",
        }
        valid_categories = [
            (["adverb (fukushi)", "noun (common) (futsuumeishi)"], "부사"),
            (["noun or participle which takes the aux. verb suru"], "명사"),
            (["suru verb - special class", "transitive verb"], "동사"),
            (["expressions (phrases, clauses, etc.)"], "표현"),
        ]
        for jmdict_pos, pos_ko in valid_categories:
            with self.subTest(jmdict_pos=jmdict_pos):
                validate_auto_record({**base, "jmdict_pos": jmdict_pos, "pos_ko": pos_ko})

        with self.assertRaisesRegex(ValueError, "pos_ko.*JMdict"):
            validate_auto_record({
                **base,
                "jmdict_pos": ["adverb (fukushi)"],
                "pos_ko": "동사",
            })
        with self.assertRaisesRegex(ValueError, "jmdict_pos"):
            validate_auto_record({**base, "pos_ko": "부사"})


class GlossaryCoverageTests(unittest.TestCase):
    @unittest.skipUnless((ROOT / "scripts" / "glossary_auto_ko.json").is_file(), "local automatic glossary")
    def test_mixed_context_identities_resolve_as_lookup(self):
        from glossary_store import GlossaryStore

        store = GlossaryStore.from_files(
            ROOT / "scripts" / "glossary_verified_ko.json",
            ROOT / "scripts" / "glossary_auto_ko.json",
        )

        for surface, lemma, reading in [
            ("よう", "よう", "よう"),
            ("もの", "もの", "もの"),
        ]:
            with self.subTest(lemma=lemma):
                self.assertEqual(
                    store.resolve(span(surface, lemma, reading, reading)).status,
                    "lookup",
                )

    @unittest.skipUnless((ROOT / "scripts" / "glossary_auto_ko.json").is_file(), "local automatic glossary")
    def test_automatic_futsu_senses_exclude_unsupported_contextual_korean(self):
        automatic = json.loads(
            (ROOT / "scripts" / "glossary_auto_ko.json").read_text(encoding="utf-8")
        )

        self.assertNotIn("문득", automatic["ふっ␟ふっ"]["meanings_ko"])

    @unittest.skipUnless(
        (ROOT / "scripts" / "reader_sources.json").is_file()
        and (ROOT / "output" / "glossary-coverage.json").is_file(),
        "local coverage report",
    )
    def test_verified_plus_auto_cover_honest_percentage_of_eligible_occurrences(self):
        manifest = json.loads((ROOT / "scripts" / "reader_sources.json").read_text(encoding="utf-8"))
        report = json.loads(
            (ROOT / "output" / "glossary-coverage.json").read_text(encoding="utf-8")
        )

        self.assertEqual(len(report["chapters"]), 1 + len(manifest["readers"]))
        self.assertGreater(report["eligible_occurrences"], 0)
        self.assertGreaterEqual(
            report["korean_coverage_percentage"],
            88.51,
        )

    @unittest.skipUnless(
        (ROOT / "output" / "glossary-coverage.json").is_file(),
        "local coverage report",
    )
    def test_empty_automatic_glossary_keeps_coverage_below_ninety_percent(self):
        report = json.loads(
            (ROOT / "output" / "glossary-coverage.json").read_text(encoding="utf-8")
        )

        self.assertLess(
            report["verified_occurrences"] / report["eligible_occurrences"],
            0.90,
        )


class PrologueMigrationTests(unittest.TestCase):
    def test_verified_glossary_holds_nothing_from_private_texts(self):
        from glossary_store import known_word_key

        verified = json.loads(
            (ROOT / "scripts" / "glossary_verified_ko.json").read_text(encoding="utf-8")
        )
        entries = verified["entries"]
        private = {"prologue-reader", "legacy-phrase-glossary", "vocabulary-review", "sakana-verify"}
        for section in ("entries", "surface_overrides"):
            self.assertEqual(
                [key for key, entry in verified[section].items() if entry["source"] in private], []
            )
        self.assertEqual(
            entries[known_word_key("倒れる", "たおれる")]["meanings_ko"], ["쓰러지다"]
        )
        self.assertEqual(
            entries[known_word_key("殺す", "ころす")]["meanings_ko"], ["죽이다"]
        )

    @unittest.skipUnless((ROOT / "prologue-reader.html").is_file(), "local-only reader template (gitignored) missing")
    def test_migration_reads_prologue_without_rewriting_it(self):
        from migrate_prologue_glossary import migrate

        source_path = ROOT / "prologue-reader.html"
        original = source_path.read_bytes()
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "verified.json"
            migrate(ROOT, output_path)
            self.assertTrue(output_path.is_file())

        self.assertEqual(source_path.read_bytes(), original)

    @unittest.skipUnless((ROOT / "prologue-reader.html").is_file(), "local-only reader template (gitignored) missing")
    def test_migration_keeps_legacy_phrase_readings_resolvable(self):
        from glossary_models import LearningSpan
        from glossary_store import GlossaryStore
        from migrate_prologue_glossary import migrate

        with tempfile.TemporaryDirectory() as temporary_directory:
            verified_path = Path(temporary_directory) / "verified.json"
            automatic_path = Path(temporary_directory) / "auto.json"
            automatic_path.write_text("{}\n", encoding="utf-8")
            migrate(ROOT, verified_path)
            store = GlossaryStore.from_files(verified_path, automatic_path)

        phrase = LearningSpan(
            surface="どうにもならない",
            lemma="どうにもならない",
            reading="どうにもならない",
            lemma_reading="どうにもならない",
            pos=("句",),
            start=0,
            end=8,
            phrase_key="どうにもならない",
        )
        self.assertEqual(store.resolve(phrase).meanings_ko, ("어찌할 도리가 없다",))

    def test_migration_uses_correct_canonical_readings_for_compound_lemmas(self):
        from glossary_store import known_word_key

        entries = json.loads(
            (ROOT / "scripts" / "glossary_verified_ko.json").read_text(encoding="utf-8")
        )["entries"]

        for lemma, reading in (
            ("通り抜ける", "とおりぬける"),
            ("焼き尽くす", "やきつくす"),
            ("吐き出す", "はきだす"),
        ):
            self.assertEqual(entries[known_word_key(lemma, reading)]["reading"], reading)

    @unittest.skipUnless((ROOT / "scripts" / "migrate_prologue_glossary.py").is_file(), "local prologue migration")
    def test_migration_preserves_homographs_with_distinct_canonical_readings(self):
        from glossary_store import known_word_key
        from migrate_prologue_glossary import migrate

        prologue = """<p id=\"L1\">
          <span class=\"study-word\" data-word=\"生\" data-lemma=\"生\" data-reading=\"せい\" data-pos=\"명사\" data-meaning=\"삶\"></span>
          <span class=\"study-word\" data-word=\"生\" data-lemma=\"生\" data-reading=\"なま\" data-pos=\"명사\" data-meaning=\"날것\"></span>
        </p>"""
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "scripts").mkdir()
            (root / "prologue-reader.html").write_text(prologue, encoding="utf-8")
            (root / "scripts" / "glossary_ko.json").write_text("{}\n", encoding="utf-8")
            payload = migrate(root, root / "verified.json")

        self.assertEqual(
            payload["entries"][known_word_key("生", "せい")]["meanings_ko"], ["삶"]
        )
        self.assertEqual(
            payload["entries"][known_word_key("生", "なま")]["meanings_ko"], ["날것"]
        )
