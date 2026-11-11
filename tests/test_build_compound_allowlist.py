import unittest
from pathlib import Path


class CompoundAllowlistFilterTests(unittest.TestCase):
    def test_keeps_real_dictionary_compounds_and_set_phrases(self):
        from build_compound_allowlist import should_keep_compound

        self.assertTrue(should_keep_compound("監視塔"))
        self.assertTrue(should_keep_compound("間違いない"))
        self.assertTrue(should_keep_compound("魔法使い"))
        self.assertTrue(should_keep_compound("今すぐ"))
        self.assertTrue(should_keep_compound("同じように"))

    def test_rejects_demonstratives_incomplete_you_and_mid_size_committee(self):
        from build_compound_allowlist import should_keep_compound

        self.assertFalse(should_keep_compound("その場"))
        self.assertFalse(should_keep_compound("あの子"))
        self.assertFalse(should_keep_compound("この上ない"))
        self.assertFalse(should_keep_compound("どの道"))
        self.assertFalse(should_keep_compound("同じよう"))
        self.assertFalse(should_keep_compound("選挙管理"))
        self.assertFalse(should_keep_compound("選挙管理委員会"))

    def test_builds_allowlist_from_jmdict_compound_joins_only(self):
        from build_compound_allowlist import build_allowlist

        allowlist = build_allowlist(
            [
                {
                    "surface": "監視塔",
                    "family": "jmdict_compound",
                    "reading": "かんしとう",
                    "jmdict_seq": "1213700",
                },
                {
                    "surface": "その場",
                    "family": "jmdict_compound",
                    "reading": "そのば",
                    "jmdict_seq": "2205240",
                },
                {
                    "surface": "大罪司教",
                    "family": "other_kanji_run",
                    "reading": None,
                    "jmdict_seq": None,
                },
            ]
        )

        self.assertEqual(list(allowlist), ["監視塔"])
        self.assertEqual(allowlist["監視塔"]["reading"], "かんしとう")
        self.assertEqual(allowlist["監視塔"]["lemma_reading"], "かんしとう")
        self.assertEqual(allowlist["監視塔"]["jmdict_seq"], "1213700")

    def test_drops_keb_when_jmdict_reading_is_ambiguous(self):
        from build_compound_allowlist import build_allowlist

        allowlist = build_allowlist(
            [
                {
                    "surface": "二度",
                    "family": "jmdict_compound",
                    "reading": "ふたたび",
                    "jmdict_seq": "1292300",
                },
                {
                    "surface": "監視塔",
                    "family": "jmdict_compound",
                    "reading": "かんしとう",
                    "jmdict_seq": "1213700",
                },
            ],
            readings_by_keb={
                "二度": frozenset({"ふたたび", "にど"}),
                "監視塔": frozenset({"かんしとう"}),
            },
        )
        self.assertNotIn("二度", allowlist)
        self.assertEqual(allowlist["監視塔"]["reading"], "かんしとう")

    def test_uses_restricted_reading_when_exactly_one_applies(self):
        from build_compound_allowlist import build_allowlist

        allowlist = build_allowlist(
            [
                {
                    "surface": "種姓",
                    "family": "jmdict_compound",
                    "reading": "すじょう",
                    "jmdict_seq": "1397290",
                }
            ],
            readings_by_keb={"種姓": frozenset({"しゅせい"})},
        )
        self.assertEqual(allowlist["種姓"]["reading"], "しゅせい")

    @unittest.skipUnless(
        (Path(__file__).resolve().parents[1] / "scripts" / "jmdict_compound_allowlist.json").is_file(),
        "local compound allowlist",
    )
    def test_shipped_allowlist_drops_ambiguous_readings_and_denied_surfaces(self):
        import json
        from pathlib import Path

        from build_compound_allowlist import should_keep_compound

        allowlist = json.loads(
            (Path(__file__).resolve().parents[1] / "scripts" / "jmdict_compound_allowlist.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertNotIn("二度", allowlist)
        self.assertNotIn("その場", allowlist)
        self.assertNotIn("同じよう", allowlist)
        self.assertNotIn("選挙管理委員会", allowlist)
        self.assertEqual(allowlist["監視塔"]["reading"], "かんしとう")
        for surface, entry in allowlist.items():
            self.assertTrue(should_keep_compound(surface), surface)
            reading = entry["reading"]
            self.assertTrue(reading)
            self.assertNotEqual(reading, surface)
