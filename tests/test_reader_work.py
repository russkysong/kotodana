import unittest
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


SAMPLE = """
<script>
  const STORAGE_KEY = 'library-forgetful-words-v1';
  const KNOWN_STORAGE_KEY = 'study-known-words-v1';
  const LEGACY_KNOWN_STORAGE_KEY = 'library-known-words-v1';
  const HIDDEN_NOTEBOOK_SURFACES = [];
  const HIDDEN_REFERENCE_KEYS = [];
  const SCALE_KEY = 'library-reading-scale-v1';
  const TTS_RATE_KEY = 'library-tts-rate-v1';
  const TTS_ENABLED = true;
  const TTS_SINGLE_SPEAKER = false;
  const TTS_CAST = null;
  link.download = 'library-word-notebook.json';
</script>
<a class="source-link" href="library-reader.html" target="_parent">目次</a>
"""


class ReaderWorkSettingsTests(unittest.TestCase):
    def test_wagahai_uses_a_single_narrator_speaker(self):
        from reader_work import apply_work_reader_settings

        html = apply_work_reader_settings(
            SAMPLE,
            notebook_key="wagahai-forgetful-words-v1",
            library_href="wagahai-reader.html",
            export_name="wagahai-word-notebook.json",
            scale_key="wagahai-reading-scale-v1",
        )
        self.assertIn("const TTS_SINGLE_SPEAKER = true;", html)
        self.assertIn("const TTS_ENABLED = true;", html)
        self.assertNotIn("const TTS_ENABLED = false;", html)
        self.assertIn("const TTS_RATE_KEY = 'wagahai-tts-rate-v1'", html)
        self.assertNotIn("const TTS_SINGLE_SPEAKER = false;", html)
        self.assertIn("const TTS_CAST = null;", html)
        self.assertNotIn('"voicevox":"玄野武宏"', html)

    def test_name_notes_are_korean_text_for_wagahai(self):
        from character_names import character_name_notes

        notes = character_name_notes("wagahai")
        self.assertIn("吾輩", notes)
        note, kind = notes["吾輩"]
        self.assertIn("고양이", note)
        self.assertEqual(kind, "등장인물")


if __name__ == "__main__":
    unittest.main()
