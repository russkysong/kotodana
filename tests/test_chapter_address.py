"""Choosing a chapter puts it in the address, so a copied link opens that chapter."""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

try:
    from playwright.sync_api import Error, sync_playwright
except ImportError:
    sync_playwright = None

FILES = ["book-01-reader.html", "book-02-reader.html", "book-03-reader.html"]


def pages() -> dict[str, str]:
    from library_page import render_game_library

    shell = render_game_library(
        title="本", last_reader_key="last", loaded_part_id="1",
        parts=[{"id": str(i), "kind": "single", "label": name, "output_file": name} for i, name in enumerate(FILES, 1)],
    )
    return {"book-reader.html": shell, **{name: f"<h1>{name}</h1>" for name in FILES}}


@unittest.skipIf(sync_playwright is None, "Playwright is not installed")
class ChapterAddressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        try:
            cls.browser = cls.playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        except Error as error:
            cls.playwright.stop()
            raise unittest.SkipTest(f"no browser: {error.message.splitlines()[0]}")
        cls.files = pages()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.context = self.browser.new_context()
        self.addCleanup(self.context.close)
        self.context.route("**/*", self.serve)

    def serve(self, route):
        body = self.files.get(route.request.url.split("#")[0].rsplit("/", 1)[-1])
        route.fulfill(status=200 if body else 404, body=body or "", content_type="text/html; charset=utf-8")

    def open(self, address: str = ""):
        page = self.context.new_page()
        page.goto(f"http://book.test/book-reader.html{address}")
        return page

    def assert_shows(self, page, chapter: int):
        name = FILES[chapter - 1]
        page.frame_locator("#reader-frame").get_by_role("heading", name=name).wait_for(timeout=5000)
        page.wait_for_function("name => location.hash === '#' + name", arg=name.removesuffix(".html").removesuffix("-reader"))
        self.assertEqual(page.locator(".part-link[aria-current]").get_attribute("href"), name)

    def choose(self, page, chapter: int):
        page.locator(".part-link").nth(chapter - 1).dispatch_event("click")
        self.assert_shows(page, chapter)

    def test_back_forward_and_refresh_follow_the_chosen_chapters(self):
        page = self.open()
        self.assert_shows(page, 1)
        self.choose(page, 2)
        self.choose(page, 3)
        page.go_back()
        self.assert_shows(page, 2)
        page.reload()
        self.assert_shows(page, 2)
        page.go_forward()
        self.assert_shows(page, 3)

    def test_a_copied_link_opens_its_chapter(self):
        self.assert_shows(self.open("#" + FILES[1].removesuffix(".html").removesuffix("-reader")), 2)

    def test_an_unknown_chapter_opens_the_first(self):
        self.assert_shows(self.open("#no-such-chapter"), 1)

    def test_the_last_chapter_returns_only_when_the_address_names_none(self):
        self.choose(self.open(), 3)
        self.assert_shows(self.open(), 3)
        self.assert_shows(self.open("#" + FILES[1].removesuffix(".html").removesuffix("-reader")), 2)


if __name__ == "__main__":
    unittest.main()
