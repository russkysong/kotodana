import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


class GlossaryContextTests(unittest.TestCase):
    def test_queue_keeps_multi_sense_jlpt_and_stable_keys(self):
        from glossary_context import build_queue
        from glossary_store import occurrence_key

        html = """
        <div id="novel-body">
          <p id="L1"><span class="study-word" data-status="jlpt" data-word="これ" data-lemma="これ" data-key="これ\u241fこれ" data-meanings-ko='["이것","이 사람","지금"]'>これ</span></p>
          <p id="L2"><span class="study-word" data-status="jlpt" data-word="会う" data-lemma="会う" data-key="会う\u241fあう" data-meanings-ko='["만나다"]'>会う</span></p>
          <p id="L3"><span class="study-word" data-status="verified" data-word="これ" data-lemma="これ" data-key="これ\u241fこれ" data-meanings-ko='["이것"]'>これ</span></p>
        </div>
        """
        queue = build_queue([("prologue", html)])
        self.assertEqual(len(queue), 1)
        item = queue[0]
        self.assertEqual(item["identity"], "これ\u241fこれ")
        self.assertEqual(item["candidates"], ["이것", "이 사람", "지금"])
        self.assertEqual(
            item["samples"][0]["occurrence_key"],
            occurrence_key("prologue", "L1", "これ", "これ", 0),
        )

    def test_apply_reviews_rejects_invented_korean(self):
        from glossary_context import apply_reviews
        from glossary_store import known_word_key

        identity = known_word_key("これ", "これ")
        jlpt = {
            "entries": {
                identity: {
                    "lemma": "これ",
                    "reading": "これ",
                    "pos_ko": "대명사",
                    "meanings_ko": ["이것", "이 사람"],
                    "status": "jlpt",
                    "source": "jlpt-anki",
                    "jlpt_level": "N5",
                }
            }
        }
        with self.assertRaises(ValueError):
            apply_reviews(
                jlpt,
                [
                    {
                        "identity": identity,
                        "lemma_meanings": ["저것"],
                        "overrides": [],
                    }
                ],
            )

    def test_apply_reviews_writes_pruned_lemma_and_override(self):
        from glossary_context import CONTEXT_SOURCE, apply_reviews
        from glossary_store import known_word_key

        identity = known_word_key("これ", "これ")
        jlpt = {
            "entries": {
                identity: {
                    "lemma": "これ",
                    "reading": "これ",
                    "pos_ko": "대명사",
                    "meanings_ko": ["이것", "이 사람", "지금"],
                    "status": "jlpt",
                    "source": "jlpt-anki",
                    "source_id": "max",
                    "jlpt_level": "N5",
                }
            }
        }
        payload = apply_reviews(
            jlpt,
            [
                {
                    "identity": identity,
                    "lemma_meanings": ["이것"],
                    "overrides": [
                        {
                            "occurrence_key": "prologue\u241fL1\u241fこれ\u241fこれ\u241f0",
                            "meanings_ko": ["이 사람"],
                        }
                    ],
                }
            ],
        )
        self.assertEqual(payload["entries"][identity]["meanings_ko"], ["이것"])
        self.assertEqual(payload["entries"][identity]["source"], CONTEXT_SOURCE)
        self.assertEqual(payload["entries"][identity]["status"], "jlpt")
        override = payload["occurrence_overrides"][
            "prologue\u241fL1\u241fこれ\u241fこれ\u241f0"
        ]
        self.assertEqual(override["meanings_ko"], ["이 사람"])

    def test_reviewer_keeps_demonstrative_default_and_drops_unused_senses(self):
        from glossary_context import review_queue_item

        review = review_queue_item(
            {
                "identity": "これ\u241fこれ",
                "lemma": "これ",
                "candidates": ["이것", "이 사람", "지금"],
                "samples": [
                    {
                        "occurrence_key": "prologue\u241fL1\u241fこれ\u241fこれ\u241f0",
                        "paragraph": "――これは思ったより重い。",
                        "surface": "これ",
                    }
                ],
            }
        )
        self.assertEqual(review["lemma_meanings"], ["이것"])
        self.assertEqual(review["overrides"], [])

    def test_reviewer_overrides_pale_aoi_and_keeps_meta_koto(self):
        from glossary_context import review_queue_item

        aoi = review_queue_item(
            {
                "identity": "青い\u241fあおい",
                "lemma": "青い",
                "candidates": ["파랗다", "(과일이나 신호등이) 초록색이다", "(얼굴이) 창백하다"],
                "samples": [
                    {
                        "occurrence_key": "a\u241fL1\u241f青く\u241f青い\u241f0",
                        "paragraph": "知らせを聞いた店主は顔色を青くして奥へ走っていく。",
                        "surface": "青く",
                    },
                    {
                        "occurrence_key": "a\u241fL2\u241f青い\u241f青い\u241f0",
                        "paragraph": "窓の外に青い空が広がっている。",
                        "surface": "青い",
                    },
                ],
            }
        )
        self.assertEqual(aoi["lemma_meanings"], ["파랗다"])
        self.assertEqual(
            aoi["overrides"][0]["meanings_ko"],
            ["(얼굴이) 창백하다"],
        )
        koto = review_queue_item(
            {
                "identity": "こと\u241fこと",
                "lemma": "こと",
                "candidates": [
                    "감동을 나타냄",
                    "질문의 뜻을 나타냄",
                    "동의를 구하거나 권유하는 뜻을 나타냄",
                ],
                "samples": [
                    {
                        "occurrence_key": "a\u241fL1\u241fこと\u241fこと\u241f0",
                        "paragraph": "雨が早く止んでほしい、ということばかり考えていた。",
                        "surface": "こと",
                    }
                ],
            }
        )
        self.assertEqual(
            koto["lemma_meanings"],
            [
                "감동을 나타냄",
                "질문의 뜻을 나타냄",
                "동의를 구하거나 권유하는 뜻을 나타냄",
            ],
        )

    def test_reviewer_does_not_map_korekara_to_ima(self):
        from glossary_context import review_queue_item

        review = review_queue_item(
            {
                "identity": "これ\u241fこれ",
                "lemma": "これ",
                "candidates": ["이것", "이 사람", "지금"],
                "samples": [
                    {
                        "occurrence_key": "arc-01-001\u241fL89\u241fこれ\u241fこれ\u241f0",
                        "paragraph": "私はこれから駅まで歩いていく。",
                        "surface": "これ",
                    }
                ],
            }
        )
        self.assertEqual(review["lemma_meanings"], ["이것"])
        self.assertEqual(review["overrides"], [])

    def test_reviewer_keeps_toori_as_pattern_sense(self):
        from glossary_context import review_queue_item

        review = review_queue_item(
            {
                "identity": "通り\u241fとおり",
                "lemma": "通り",
                "candidates": ["거리", "~대로", "종류 · 가지"],
                "samples": [
                    {
                        "occurrence_key": "arc-01-001\u241fL89\u241f通り\u241f通り\u241f0",
                        "paragraph": "初期設定通りの手順なら、私はこれから駅まで歩いていく。",
                        "surface": "通り",
                    }
                ],
            }
        )
        self.assertEqual(review["lemma_meanings"], ["거리", "종류 · 가지"])
        self.assertEqual(
            review["overrides"][0]["meanings_ko"],
            ["~대로"],
        )

    def test_queue_uses_jlpt_overlay_when_html_already_pruned(self):
        from glossary_context import build_queue
        from glossary_store import known_word_key

        identity = known_word_key("これ", "これ")
        html = """
        <div id="novel-body">
          <p id="L1"><span class="study-word" data-status="jlpt" data-word="これ" data-lemma="これ" data-key="これ\u241fこれ" data-meanings-ko='["이것"]'>これ</span></p>
        </div>
        """
        queue = build_queue(
            [("prologue", html)],
            {
                identity: {
                    "lemma": "これ",
                    "reading": "これ",
                    "meanings_ko": ["이것", "이 사람", "지금"],
                }
            },
        )
        self.assertEqual(len(queue), 1)
        self.assertEqual(queue[0]["candidates"], ["이것", "이 사람", "지금"])


if __name__ == "__main__":
    unittest.main()
