import unittest


class SudachiAnalyzerTests(unittest.TestCase):
    def test_returns_surface_lemma_reading_pos_and_offsets(self):
        from japanese_analyzer import SudachiAnalyzer

        tokens = SudachiAnalyzer().tokenize("食べた")

        self.assertEqual(tokens[0].surface, "食べ")
        self.assertEqual(tokens[0].lemma, "食べる")
        self.assertEqual(tokens[0].reading, "たべ")
        self.assertEqual(tokens[0].pos[0], "動詞")
        self.assertEqual((tokens[0].start, tokens[0].end), (0, 2))
        self.assertEqual("".join(token.surface for token in tokens), "食べた")

    def test_preserves_surface_reading_and_exposes_canonical_lemma_reading(self):
        from japanese_analyzer import SudachiAnalyzer

        token = SudachiAnalyzer().tokenize("食べた")[0]

        self.assertEqual(token.reading, "たべ")
        self.assertEqual(token.lemma_reading, "たべる")

    def test_mode_b_keeps_mid_sized_compounds(self):
        from japanese_analyzer import SudachiAnalyzer

        tokens = SudachiAnalyzer().tokenize("選挙管理委員会")

        self.assertEqual([token.surface for token in tokens], ["選挙", "管理", "委員会"])


class LearningSpanSelectionTests(unittest.TestCase):
    def test_auxiliary_fragments_and_nominalizer_are_not_targets(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        surfaces = [
            span.surface
            for span in select_learning_spans("彼は説明しているのだ", SudachiAnalyzer(), {})
        ]

        self.assertNotIn("し", surfaces)
        self.assertNotIn("いる", surfaces)
        self.assertNotIn("の", surfaces)

    def test_sahen_surface_has_natural_dictionary_lemma(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        spans = select_learning_spans("事情を説明した", SudachiAnalyzer(), {})
        explanation = next(span for span in spans if span.surface == "説明し")

        self.assertEqual(
            (explanation.lemma, explanation.reading, explanation.lemma_reading),
            ("説明する", "せつめいし", "せつめいする"),
        )

    def test_longest_phrase_wins_without_nested_targets(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        phrases = {
            "どうにも": {"lemma": "どうにも", "reading": "どうにも"},
            "どうにもならない": {
                "lemma": "どうにもならない",
                "reading": "どうにもならない",
            }
        }

        spans = select_learning_spans("もうどうにもならない。", SudachiAnalyzer(), phrases)

        self.assertEqual(
            [(span.surface, span.start, span.end) for span in spans if span.start >= 2],
            [("どうにもならない", 2, 10)],
        )

    def test_single_kana_requires_whitelist_except_kanji(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        particle_spans = select_learning_spans("私の本", SudachiAnalyzer(), {})
        picture_spans = select_learning_spans("絵を見る", SudachiAnalyzer(), {})

        self.assertNotIn("の", [span.surface for span in particle_spans])
        self.assertIn("絵", [span.surface for span in picture_spans])

    def test_suffixes_are_not_learning_targets(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        spans = select_learning_spans("田中さん", SudachiAnalyzer(), {})

        self.assertNotIn("さん", [span.surface for span in spans])

    def test_chapter_heading_is_one_span_with_jmdict_reading(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        spans = select_learning_spans("第一章", SudachiAnalyzer(), {})
        self.assertEqual(
            [(span.surface, span.lemma, span.reading, span.lemma_reading) for span in spans],
            [("第一章", "第一章", "だいいっしょう", "だいいっしょう")],
        )

    def test_chapter_heading_does_not_swallow_following_adjective(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        spans = select_learning_spans("第四章弱い", SudachiAnalyzer(), {})
        surfaces = [span.surface for span in spans]
        self.assertEqual(surfaces[0], "第四章")
        self.assertEqual(spans[0].reading, "だいよんしょう")
        self.assertIn("弱い", surfaces)
        self.assertNotIn("第四章弱", surfaces)
        self.assertNotIn("第", surfaces)
        self.assertNotIn("四", surfaces)
        self.assertNotIn("章", surfaces)

    def test_eighth_and_tenth_chapter_use_sokuon_readings(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        analyzer = SudachiAnalyzer()
        eighth = select_learning_spans("第八章", analyzer, {})
        tenth = select_learning_spans("第十章", analyzer, {})
        self.assertEqual(
            [(span.surface, span.reading) for span in eighth],
            [("第八章", "だいはっしょう")],
        )
        self.assertEqual(
            [(span.surface, span.reading) for span in tenth],
            [("第十章", "だいじゅっしょう")],
        )

    def test_volume_counter_is_not_glued(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        surfaces = [
            span.surface
            for span in select_learning_spans("第五巻", SudachiAnalyzer(), {})
        ]
        self.assertEqual(surfaces, ["第", "五", "巻"])

    def test_arabic_numeral_chapter_is_not_glued(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        spans = select_learning_spans("第10章", SudachiAnalyzer(), {})
        surfaces = [span.surface for span in spans]
        self.assertNotIn("第10章", surfaces)
        self.assertNotIn("だいいちれいしょう", [span.reading for span in spans])

    def test_watchtower_compound_is_one_span_with_jmdict_reading(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        compounds = {
            "監視塔": {
                "lemma": "監視塔",
                "reading": "かんしとう",
                "lemma_reading": "かんしとう",
            }
        }
        spans = select_learning_spans(
            "監視塔", SudachiAnalyzer(), {}, compound_entries=compounds
        )
        self.assertEqual(
            [(span.surface, span.lemma, span.reading, span.lemma_reading) for span in spans],
            [("監視塔", "監視塔", "かんしとう", "かんしとう")],
        )

    def test_incomplete_you_fragment_is_not_glued(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        compounds = {
            "同じよう": {
                "lemma": "同じよう",
                "reading": "おなじよう",
                "lemma_reading": "おなじよう",
            }
        }
        surfaces = [
            span.surface
            for span in select_learning_spans(
                "同じよう", SudachiAnalyzer(), {}, compound_entries=compounds
            )
        ]
        self.assertNotIn("同じよう", surfaces)
        self.assertIn("同じ", surfaces)

    def test_demonstrative_place_is_not_glued(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        compounds = {
            "その場": {
                "lemma": "その場",
                "reading": "そのば",
                "lemma_reading": "そのば",
            }
        }
        surfaces = [
            span.surface
            for span in select_learning_spans(
                "その場", SudachiAnalyzer(), {}, compound_entries=compounds
            )
        ]
        self.assertNotIn("その場", surfaces)
        self.assertIn("その", surfaces)
        self.assertIn("場", surfaces)

    def test_dragon_carriage_phrase_is_one_span(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        phrases = {
            "竜車": {
                "lemma": "竜車",
                "reading": "りゅうしゃ",
                "lemma_reading": "りゅうしゃ",
            }
        }
        spans = select_learning_spans("竜車", SudachiAnalyzer(), phrases)
        self.assertEqual(
            [(span.surface, span.reading, span.lemma_reading) for span in spans],
            [("竜車", "りゅうしゃ", "りゅうしゃ")],
        )

    def test_election_committee_stays_three_spans(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        compounds = {
            "選挙管理": {
                "lemma": "選挙管理",
                "reading": "せんきょかんり",
                "lemma_reading": "せんきょかんり",
            },
            "選挙管理委員会": {
                "lemma": "選挙管理委員会",
                "reading": "せんきょかんりいいんかい",
                "lemma_reading": "せんきょかんりいいんかい",
            },
        }
        surfaces = [
            span.surface
            for span in select_learning_spans(
                "選挙管理委員会",
                SudachiAnalyzer(),
                {},
                compound_entries=compounds,
            )
        ]
        self.assertEqual(surfaces, ["選挙", "管理", "委員会"])

    def test_compound_span_uses_final_token_pos(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        compounds = {
            "間違いない": {
                "lemma": "間違いない",
                "reading": "まちがいない",
                "lemma_reading": "まちがいない",
            }
        }
        spans = select_learning_spans(
            "間違いない",
            SudachiAnalyzer(),
            {},
            compound_entries=compounds,
        )
        self.assertEqual(spans[0].surface, "間違いない")
        self.assertEqual(spans[0].pos[0], "形容詞")

    def test_tonto_bad_split_becomes_one_span(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        text = "どこで生れたかとんと見当がつかぬ"
        spans = select_learning_spans(text, SudachiAnalyzer(), {})
        surfaces = [span.surface for span in spans]
        joined = next(span for span in spans if span.surface == "とんと")

        self.assertEqual(surfaces.count("とんと"), 1)
        self.assertNotIn("んと", surfaces)
        self.assertEqual(text[joined.start:joined.end], "とんと")
        self.assertEqual((joined.lemma, joined.reading), ("とんと", "とんと"))
        self.assertEqual(joined.pos[0], "副詞")

    def test_orphan_nto_is_not_tappable(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        spans = select_learning_spans("んと", SudachiAnalyzer(), {})

        self.assertNotIn("んと", [span.surface for span in spans])

    def test_real_short_kana_words_stay_tappable(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        spans = select_learning_spans("おい、まあ。", SudachiAnalyzer(), {})

        self.assertEqual([span.surface for span in spans], ["おい", "まあ"])

    def test_grammar_endings_are_not_glued_onto_words(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        spans = select_learning_spans(
            "人間らしく教えられた。足りなくっても相違なくっても好きだった。",
            SudachiAnalyzer(),
            {},
        )
        surfaces = [span.surface for span in spans]

        self.assertIn("人間", surfaces)
        self.assertIn("教え", surfaces)
        self.assertIn("足り", surfaces)
        self.assertIn("相違", surfaces)
        self.assertIn("好き", surfaces)
        self.assertNotIn("人間らしく", surfaces)
        self.assertNotIn("教えられた", surfaces)
        self.assertNotIn("なくって", surfaces)
        self.assertNotIn("好きだっ", surfaces)
        self.assertNotIn("だった", surfaces)

    def test_katakana_iteration_and_long_vowel_stay_tappable(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        spans = select_learning_spans("バッタがあゝ、へえー。", SudachiAnalyzer(), {})
        surfaces = [span.surface for span in spans]

        self.assertIn("バッタ", surfaces)
        self.assertIn("あゝ", surfaces)
        self.assertIn("へえー", surfaces)

    def test_patto_bad_split_becomes_one_adverb(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        spans = select_learning_spans("ぱっと消えた", SudachiAnalyzer(), {})
        surfaces = [span.surface for span in spans]
        joined = next(span for span in spans if span.surface == "ぱっと")

        self.assertEqual(surfaces.count("ぱっと"), 1)
        self.assertNotIn("ぱっ", surfaces)
        self.assertEqual(joined.pos[0], "副詞")

    def test_dokka_joins_without_swallowing_the_preceding_particle(self):
        from japanese_analyzer import SudachiAnalyzer, select_learning_spans

        spans = select_learning_spans("ここもどっかへ", SudachiAnalyzer(), {})
        surfaces = [span.surface for span in spans]

        self.assertIn("どっか", surfaces)
        self.assertNotIn("もどっ", surfaces)
        self.assertNotIn("どっ", surfaces)
