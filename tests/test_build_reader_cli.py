import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

SCRIPT = ROOT / "scripts" / "build_reader.py"
SAMPLE = ROOT / "examples" / "sample-chapter.html"
TEMPLATE = ROOT / "examples" / "reader-template.html"


def run_cli(*args: object) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


class BuildReaderCliTests(unittest.TestCase):
    def test_sample_chapter_builds_with_example_template(self):
        from build_reader import build_reader

        with tempfile.TemporaryDirectory() as tmp:
            out = build_reader(
                SAMPLE,
                Path(tmp) / "sample-reader.html",
                TEMPLATE,
            )
            page = out.read_text(encoding="utf-8")
        self.assertIn("<title>第一話　雨の日の駅 · 学習リーダー</title>", page)
        self.assertIn('href="https://example.com/my-story/1/"', page)
        self.assertIn('<p id="L1">', page)
        self.assertIn('class="study-word"', page)
        self.assertIn("<rt>あめ</rt>", page)
        self.assertNotIn('class="toc-link"', page)
        self.assertNotIn("library-reader.html", page)

    def test_toc_link_is_dropped_when_no_library_page_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "sample-reader.html"
            result = run_cli(SAMPLE, "--out", out, "--template", TEMPLATE)
            self.assertEqual(result.returncode, 0, result.stderr)
            page = out.read_text(encoding="utf-8")
        self.assertNotIn('class="toc-link"', page)
        self.assertNotIn('href="library-reader.html"', page)
        self.assertIn('<div class="brand-row">', page)

    def test_toc_link_is_kept_when_library_page_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "library-reader.html").write_text("<!doctype html>", encoding="utf-8")
            out = Path(tmp) / "sample-reader.html"
            result = run_cli(SAMPLE, "--out", out, "--template", TEMPLATE)
            self.assertEqual(result.returncode, 0, result.stderr)
            page = out.read_text(encoding="utf-8")
        self.assertIn('<a class="toc-link" href="library-reader.html" target="_parent">目次</a>', page)

    def assert_clean_error(self, result: subprocess.CompletedProcess, *expected: str):
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("Traceback", result.stderr)
        self.assertTrue(result.stderr.startswith("build_reader: "), result.stderr)
        for text in expected:
            self.assertIn(text, result.stderr)

    def test_missing_chapter_file_reports_clean_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "my-chapter.html"
            result = run_cli(missing, "--out", Path(tmp) / "out.html")
        self.assert_clean_error(result, "Chapter file not found", "my-chapter.html")

    def test_folder_as_chapter_reports_clean_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli(tmp, "--out", Path(tmp) / "out.html")
        self.assert_clean_error(result, "is a folder")

    def test_plain_text_chapter_reports_missing_parts(self):
        with tempfile.TemporaryDirectory() as tmp:
            plain = Path(tmp) / "chapter.txt"
            plain.write_text("　朝から雨が降っていた。\n", encoding="utf-8")
            result = run_cli(plain, "--out", Path(tmp) / "out.html")
        self.assert_clean_error(
            result,
            "is not a Kotodana chapter file",
            ".p-novel__title",
            'meta[property="og:url"]',
            ".p-novel__body .p-novel__text",
            "examples/sample-chapter.html",
        )

    def test_non_utf8_chapter_reports_clean_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "chapter.html"
            bad.write_bytes(b"\xff\xfe\x00\x01")
            result = run_cli(bad, "--out", Path(tmp) / "out.html")
        self.assert_clean_error(result, "not UTF-8")

    def test_missing_template_reports_clean_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli(SAMPLE, "--out", Path(tmp) / "out.html", "--template", Path(tmp) / "nope.html")
        self.assert_clean_error(result, "Template file not found", "nope.html")


if __name__ == "__main__":
    unittest.main()
