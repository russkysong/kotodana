"""Build one study reader page from a chapter HTML file you supply.

Usage:
    python scripts/build_reader.py path/to/chapter.html
    python scripts/build_reader.py path/to/chapter.html --out output/my-reader.html

The chapter file needs a `.p-novel__title` element, a
`<meta property="og:url">` source link, and paragraphs inside
`.p-novel__body .p-novel__text` (see examples/sample-chapter.html).
The page template is library-prologue-reader.html at the repo root if you
have one, otherwise examples/reader-template.html.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

from build_readers import (
    NOVEL_BODY_TEXT_SELECTOR,
    CoverageReport,
    SudachiAnalyzer,
    extract_chapter,
    load_glossary_store,
    novel_body_paragraph_elements,
    render_reader,
)

ROOT = Path(__file__).resolve().parents[1]

CHAPTER_FORMAT_HINT = (
    "A chapter file needs a .p-novel__title element, a "
    '<meta property="og:url" content="..."> source link, and <p> paragraphs '
    "inside .p-novel__body .p-novel__text. See examples/sample-chapter.html."
)

TOC_LINK = re.compile(r'[ \t]*<a class="toc-link" href="([^"]*)"[^>]*>.*?</a>\n?', re.S)


class BuildError(Exception):
    pass


def default_template(root: Path) -> Path:
    local = root / "library-prologue-reader.html"
    return local if local.is_file() else root / "examples" / "reader-template.html"


def check_chapter_file(source: Path) -> None:
    if not source.exists():
        raise BuildError(f"Chapter file not found: {source}. Check the path.")
    if source.is_dir():
        raise BuildError(f"{source} is a folder. Pass one chapter HTML file.")
    try:
        text = source.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise BuildError(f"{source} is not UTF-8 text. Save the chapter as UTF-8 HTML.") from None
    except OSError as error:
        raise BuildError(f"Cannot read {source}: {error.strerror}.") from None
    soup = BeautifulSoup(text, "html.parser")
    missing = []
    if soup.select_one(".p-novel__title") is None:
        missing.append(".p-novel__title (chapter title)")
    if soup.select_one('meta[property="og:url"]') is None:
        missing.append('meta[property="og:url"] (source link)')
    if not novel_body_paragraph_elements(soup):
        missing.append(f"<p> paragraphs inside {NOVEL_BODY_TEXT_SELECTOR} (chapter body)")
    if missing:
        raise BuildError(
            f"{source} is not a Kotodana chapter file. Missing: "
            + "; ".join(missing)
            + ". "
            + CHAPTER_FORMAT_HINT
        )


def check_template(template: Path) -> None:
    if not template.is_file():
        raise BuildError(f"Template file not found: {template}. Check the --template path.")


def drop_missing_toc_link(page: str, out_dir: Path) -> str:

    def keep_if_present(match: re.Match[str]) -> str:
        href = match.group(1).split("#", 1)[0]
        if not href or "://" in href or (out_dir / href).is_file():
            return match.group(0)
        return ""

    return TOC_LINK.sub(keep_if_present, page, count=1)


def build_reader(source: Path, out: Path, template: Path, root: Path = ROOT) -> Path:
    check_chapter_file(source)
    check_template(template)
    chapter = extract_chapter(source)
    entry = {
        "chapter_key": source.stem,
        "source_url": chapter.source_url,
        "route_group": "Reader",
        "route_note": source.stem,
    }
    page = render_reader(
        template.read_text(encoding="utf-8"),
        chapter,
        entry,
        SudachiAnalyzer(),
        load_glossary_store(root),
        CoverageReport(),
    )
    page = drop_missing_toc_link(page, out.parent)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path, help="chapter HTML file")
    parser.add_argument("--out", type=Path, help="output page (default: output/<name>-reader.html)")
    parser.add_argument("--template", type=Path, help="page template HTML")
    args = parser.parse_args()
    out = args.out or ROOT / "output" / f"{args.source.stem}-reader.html"
    template = args.template or default_template(ROOT)
    try:
        if out.is_dir():
            raise BuildError(f"--out {out} is a folder. Pass the output file path.")
        print(build_reader(args.source, out, template))
    except BuildError as error:
        print(f"build_reader: {error}", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
