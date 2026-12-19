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
from pathlib import Path

from build_readers import (
    CoverageReport,
    SudachiAnalyzer,
    extract_chapter,
    load_glossary_store,
    render_reader,
)

ROOT = Path(__file__).resolve().parents[1]

# The template's 目次 link is a placeholder that book builds point at their
# contents page. A single chapter has no contents page.
PLACEHOLDER_TOC_LINK = re.compile(
    r'[ \t]*<a class="toc-link" href="library-reader\.html"[^>]*>.*?</a>\n?', re.DOTALL
)


def default_template(root: Path) -> Path:
    local = root / "library-prologue-reader.html"
    return local if local.is_file() else root / "examples" / "reader-template.html"


def build_reader(source: Path, out: Path, template: Path, root: Path = ROOT) -> Path:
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
    page = PLACEHOLDER_TOC_LINK.sub("", page)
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
    print(build_reader(args.source, out, template))


if __name__ == "__main__":
    main()
