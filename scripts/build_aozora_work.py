"""Build Aozora readers from ruby HTML, one shared builder for every work.

Each work is a row in WORKS: id, title, author, Aozora HTML URL, the
Shift_JIS file saved under aozora/, and how to split .main_text into pages:

- "single": the whole text is one page (羅生門, 倫敦塔, 陰翳礼讃).
- "single_headings": one page, but h4.naka-midashi headings stay as
  headings inside the page (藪の中).
- "chapters": one page per h4.naka-midashi heading (茶の本, 坊っちゃん).
- "parts": h3.o-midashi parts, each split into pages of at most
  max_sections numbered h4 sections, as evenly as possible (こころ).

The Aozora files are kept on disk in their original Shift_JIS encoding,
so they are decoded as Shift_JIS here. 吾輩は猫である keeps its own
builder (build_wagahai.py); this module reuses its paragraph, sentence,
and annotation helpers.

    python scripts/build_aozora_work.py rashomon
    python scripts/build_aozora_work.py yabunonaka
"""
from __future__ import annotations

import argparse
import html
import re
from dataclasses import dataclass, field
from pathlib import Path

from bs4 import BeautifulSoup, Tag

from build_readers import CoverageReport, annotate_fragment, load_book_glosses, load_glossary_store, load_old_spellings
from build_wagahai import chapter_key, heading_wrapper, paragraphs_from, refine_paragraphs, split_sentences, unwrap_aozora_markup
from character_names import character_name_notes, default_character_names
from game_library import render_game_library, write_game_library
from game_reader import hidden_surfaces_for_work, write_game_html
from japanese_analyzer import SudachiAnalyzer
from reader_work import apply_work_reader_settings

SOURCE_ENCODING = "shift_jis"

# Re-exported so this builder exposes the same sentence API as Wagahai's.
__all__ = ["split_sentences"]


@dataclass(frozen=True)
class AozoraWork:
    work_id: str
    title: str
    author: str
    source_url: str
    source_file: str
    split: str
    # "chapters": exact h4 titles, one page each, in order.
    chapter_titles: tuple[str, ...] = ()
    # "chapters": h4 titles before the first chapter (茶の本 has 目次).
    skip_headings: tuple[str, ...] = ()
    # "single_headings": exact h4 titles that stay inside the one page.
    internal_headings: tuple[str, ...] = ()
    # "parts": exact h3 part titles, in order.
    part_titles: tuple[str, ...] = ()
    # "parts": most numbered sections allowed on one page.
    max_sections: int = 12

    @property
    def source_html(self) -> Path:
        return Path("aozora") / self.source_file

    @property
    def library_file(self) -> str:
        return f"{self.work_id}-reader.html"

    def chapter_id(self, index: int) -> str:
        return f"{index:02d}"

    def output_file(self, index: int) -> str:
        return f"{self.work_id}-{self.chapter_id(index)}-reader.html"


WORKS: dict[str, AozoraWork] = {
    "rashomon": AozoraWork(
        work_id="rashomon",
        title="羅生門",
        author="芥川竜之介",
        source_url="https://www.aozora.gr.jp/cards/000879/files/127_15260.html",
        source_file="127_15260.html",
        split="single",
    ),
    "yabunonaka": AozoraWork(
        work_id="yabunonaka",
        title="藪の中",
        author="芥川竜之介",
        source_url="https://www.aozora.gr.jp/cards/000879/files/179_15255.html",
        source_file="179_15255.html",
        split="single_headings",
        internal_headings=(
            "検非違使に問われたる木樵りの物語",
            "検非違使に問われたる旅法師の物語",
            "検非違使に問われたる放免の物語",
            "検非違使に問われたる媼の物語",
            "多襄丸の白状",
            "清水寺に来れる女の懺悔",
            "巫女の口を借りたる死霊の物語",
        ),
    ),
    "rondonto": AozoraWork(
        work_id="rondonto",
        title="倫敦塔",
        author="夏目漱石",
        source_url="https://www.aozora.gr.jp/cards/000148/files/1076_14974.html",
        source_file="1076_14974.html",
        split="single",
    ),
    "inei-raisan": AozoraWork(
        work_id="inei-raisan",
        title="陰翳礼讃",
        author="谷崎潤一郎",
        source_url="https://www.aozora.gr.jp/cards/001383/files/56642_59575.html",
        source_file="56642_59575.html",
        split="single",
    ),
    "cha-no-hon": AozoraWork(
        work_id="cha-no-hon",
        title="茶の本",
        author="岡倉天心",
        source_url="https://www.aozora.gr.jp/cards/000238/files/1276_31472.html",
        source_file="1276_31472.html",
        split="chapters",
        chapter_titles=(
            "第一章　人情の碗",
            "第二章　茶の諸流",
            "第三章　道教と禅道",
            "第四章　茶室",
            "第五章　芸術鑑賞",
            "第六章　花",
            "第七章　茶の宗匠",
            "注",
        ),
        skip_headings=("目次",),
    ),
    "botchan": AozoraWork(
        work_id="botchan",
        title="坊っちゃん",
        author="夏目漱石",
        source_url="https://www.aozora.gr.jp/cards/000148/files/752_14964.html",
        source_file="752_14964.html",
        split="chapters",
        chapter_titles=("一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一"),
    ),
    "kokoro": AozoraWork(
        work_id="kokoro",
        title="こころ",
        author="夏目漱石",
        source_url="https://www.aozora.gr.jp/cards/000148/files/773_14560.html",
        source_file="773_14560.html",
        split="parts",
        part_titles=("上　先生と私", "中　両親と私", "下　先生と遺書"),
        max_sections=12,
    ),
}


def get_work(work_id: str) -> AozoraWork:
    try:
        return WORKS[work_id]
    except KeyError:
        raise ValueError(f"Unknown Aozora work: {work_id} (known: {', '.join(WORKS)})") from None


def _is_bibliographical(node: object) -> bool:
    return isinstance(node, Tag) and "bibliographical_information" in (node.get("class") or [])


def _main_text(html_text: str) -> Tag:
    soup = BeautifulSoup(html_text, "html.parser")
    main = soup.select_one(".main_text")
    if main is None:
        raise ValueError("Aozora HTML is missing .main_text")
    return main


def _heading_text(heading: Tag) -> str:
    soup = BeautifulSoup(str(heading), "html.parser")
    for node in soup.find_all(["rt", "rp"]):
        node.decompose()
    return soup.get_text().strip()


def _heading_paragraph(heading: Tag) -> dict[str, object]:
    return {"heading": unwrap_aozora_markup(heading.decode_contents())}


def _paragraphs(nodes: list[object]) -> list[dict[str, object]]:
    return list(refine_paragraphs(paragraphs_from(nodes)))


def _body_paragraphs(start: Tag, end: Tag | None) -> list[dict[str, object]]:
    nodes: list[object] = []
    for sibling in start.next_siblings:
        if end is not None and sibling is end:
            break
        if _is_bibliographical(sibling):
            break
        nodes.append(sibling)
    return _paragraphs(nodes)


def _whole_text_paragraphs(main: Tag) -> list[dict[str, object]]:
    nodes: list[object] = []
    for node in main.children:
        if _is_bibliographical(node):
            break
        nodes.append(node)
    return _paragraphs(nodes)


def _single_chapter(work: AozoraWork, paragraphs: list[dict[str, object]]) -> list[dict[str, object]]:
    if not paragraphs:
        raise ValueError(f"{work.title} has no paragraphs")
    return [{
        "id": work.chapter_id(1),
        "title": work.title,
        "output_file": work.output_file(1),
        "paragraphs": paragraphs,
    }]


def _split_single(work: AozoraWork, main: Tag) -> list[dict[str, object]]:
    return _single_chapter(work, _whole_text_paragraphs(main))


def _split_single_headings(work: AozoraWork, main: Tag) -> list[dict[str, object]]:
    headings = main.select("h4.naka-midashi")
    titles = tuple(_heading_text(heading) for heading in headings)
    if titles != work.internal_headings:
        raise ValueError(f"Unexpected Aozora internal headings: {titles}")
    wrappers = {id(heading_wrapper(heading)): heading for heading in headings}
    paragraphs: list[dict[str, object]] = []
    nodes: list[object] = []

    def flush() -> None:
        if nodes:
            paragraphs.extend(_paragraphs(list(nodes)))
            nodes.clear()

    for node in main.children:
        if _is_bibliographical(node):
            break
        heading = wrappers.get(id(node)) if isinstance(node, Tag) else None
        if heading is not None:
            flush()
            paragraphs.append(_heading_paragraph(heading))
            continue
        nodes.append(node)
    flush()
    return _single_chapter(work, paragraphs)


def _split_chapters(work: AozoraWork, main: Tag) -> list[dict[str, object]]:
    headings = main.select("h4.naka-midashi")
    titles = tuple(_heading_text(heading) for heading in headings)
    expected = work.skip_headings + work.chapter_titles
    if titles != expected:
        raise ValueError(f"Unexpected Aozora chapter titles: {titles}")
    chapter_headings = headings[len(work.skip_headings):]
    chapters: list[dict[str, object]] = []
    for index, heading in enumerate(chapter_headings, 1):
        # Headings before the chapters (for example 目次) shift the position
        # of the next heading in the full list.
        next_heading = headings[len(work.skip_headings) + index] if index < len(chapter_headings) else None
        end = heading_wrapper(next_heading) if next_heading is not None else None
        paragraphs = _body_paragraphs(heading_wrapper(heading), end)
        if not paragraphs:
            raise ValueError(f"Chapter {_heading_text(heading)} has no paragraphs")
        chapters.append({
            "id": work.chapter_id(index),
            "title": _heading_text(heading),
            "output_file": work.output_file(index),
            "paragraphs": paragraphs,
        })
    return chapters


def _even_groups(items: list, max_size: int) -> list[list]:
    page_count = -(-len(items) // max_size)
    base, remainder = divmod(len(items), page_count)
    groups: list[list] = []
    start = 0
    for page in range(page_count):
        size = base + 1 if page < remainder else base
        groups.append(items[start:start + size])
        start += size
    return groups


def _split_parts(work: AozoraWork, main: Tag) -> list[dict[str, object]]:
    parts = main.select("h3.o-midashi")
    part_titles = tuple(_heading_text(part) for part in parts)
    if part_titles != work.part_titles:
        raise ValueError(f"Unexpected Aozora part titles: {part_titles}")
    ordered = main.find_all(["h3", "h4"])
    chapters: list[dict[str, object]] = []
    index = 0
    for part_index, part in enumerate(parts):
        part_wrapper = heading_wrapper(part)
        next_part_wrapper = heading_wrapper(parts[part_index + 1]) if part_index + 1 < len(parts) else None
        position = ordered.index(part)
        sections: list[Tag] = []
        for heading in ordered[position + 1:]:
            if heading.name == "h3":
                break
            sections.append(heading)
        if not sections:
            raise ValueError(f"Part {_heading_text(part)} has no sections")
        preface = _body_paragraphs(part_wrapper, heading_wrapper(sections[0]))
        part_short = _heading_text(part).split("　")[0]
        for group_index, group in enumerate(_even_groups(sections, work.max_sections)):
            paragraphs: list[dict[str, object]] = []
            if group_index == 0:
                paragraphs.extend(preface)
            for section in group:
                paragraphs.append(_heading_paragraph(section))
                section_position = ordered.index(section)
                end = heading_wrapper(ordered[section_position + 1]) if section_position + 1 < len(ordered) else None
                paragraphs.extend(_body_paragraphs(heading_wrapper(section), end))
            if not paragraphs:
                raise ValueError(f"Part {_heading_text(part)} has no paragraphs")
            index += 1
            first_title = _heading_text(group[0])
            last_title = _heading_text(group[-1])
            title = f"{part_short} {first_title}〜{last_title}" if len(group) > 1 else f"{part_short} {first_title}"
            chapters.append({
                "id": work.chapter_id(index),
                "title": title,
                "output_file": work.output_file(index),
                "paragraphs": paragraphs,
            })
    return chapters


_SPLITTERS = {
    "single": _split_single,
    "single_headings": _split_single_headings,
    "chapters": _split_chapters,
    "parts": _split_parts,
}


def split_aozora_chapters(work: AozoraWork, html_text: str) -> list[dict[str, object]]:
    main = _main_text(html_text)
    try:
        splitter = _SPLITTERS[work.split]
    except KeyError:
        raise ValueError(f"Unknown split mode for {work.work_id}: {work.split}") from None
    return splitter(work, main)


_SECTION_HEADING_STYLE = (
    "  <style>/* aozora: in-page section headings */ "
    "#novel-body .section-heading { margin: 1.6em 0 .8em; font-size: 1.25em; font-weight: 600; line-height: 1.6; } "
    "#novel-body .section-heading:first-child { margin-top: 0; }</style>\n"
)


def render_chapter(
    root: Path,
    work: AozoraWork,
    chapter: dict[str, object],
    analyzer: SudachiAnalyzer,
    store,
    coverage: CoverageReport,
    names: dict[str, str],
    next_chapter: dict[str, object] | None = None,
) -> str:
    rendered: list[str] = []
    paragraphs = chapter["paragraphs"]
    assert isinstance(paragraphs, list)
    sentence_n = 0
    paragraph_n = 0
    has_headings = any(isinstance(paragraph, dict) and "heading" in paragraph for paragraph in paragraphs)
    for paragraph in paragraphs:
        if isinstance(paragraph, dict) and "heading" in paragraph:
            rendered.append(
                '<h2 class="section-heading">'
                f"{annotate_fragment(str(paragraph['heading']), analyzer, store, coverage, chapter_key(chapter), names, keep_source_ruby=True)}"
                "</h2>"
            )
            continue
        paragraph_n += 1
        sentences = paragraph["sentences"] if isinstance(paragraph, dict) else [paragraph]
        spans: list[str] = []
        for inner_html in sentences:
            sentence_n += 1
            sentence_id = f"L{sentence_n}"
            spans.append(
                f'<span class="tts-sentence" id="{html.escape(sentence_id, quote=True)}">'
                f"{annotate_fragment(inner_html, analyzer, store, coverage, chapter_key(chapter), names, paragraph_id=sentence_id, keep_source_ruby=True)}"
                "</span>"
            )
        rendered.append(f'<p id="P{paragraph_n}">' + "".join(spans) + "</p>")
    title = str(chapter["title"])
    annotated_title = annotate_fragment(title, analyzer, store, coverage, chapter_key(chapter), names, keep_source_ruby=True)
    next_attrs = ""
    if next_chapter:
        next_attrs = (
            f' data-next-href="{html.escape(str(next_chapter["output_file"]), quote=True)}"'
            f' data-next-label="{html.escape(str(next_chapter["title"]), quote=True)}"'
        )
    article = (
        f'<article id="reading-area" class="novel {html.escape(work.work_id)}" aria-labelledby="chapter-title"{next_attrs}>\n'
        f'  <p class="eyebrow">{html.escape(work.author)} · 青空文庫</p>\n'
        f'  <h1 id="chapter-title">{annotated_title}</h1>\n'
        '  <div id="novel-body">\n'
        + "\n".join(rendered)
        + "\n  </div>\n</article>"
    )
    if has_headings:
        article = _SECTION_HEADING_STYLE + article
    template = (root / "examples" / "book-reader-template.html").read_text(encoding="utf-8")
    document_title = work.title if title == work.title else f"{work.title}　{title}"
    result, title_count = re.subn(
        r"<title>.*?</title>",
        f"<title>{html.escape(document_title)} · 学習リーダー</title>",
        template,
        count=1,
        flags=re.DOTALL,
    )
    for template_brand in ("<strong>学習リーダー</strong>",):
        if template_brand in result:
            result = result.replace(template_brand, f"<strong>{html.escape(work.title)}</strong>", 1)
            break
    result = result.replace("<span>JAPANESE READING MODE</span>", f"<span>{html.escape(work.author)}</span>", 1)
    result, source_count = re.subn(
        r'(<a class="source-link" href=")[^"]+',
        rf"\g<1>{work.source_url}",
        result,
        count=1,
    )
    result = result.replace(">原文</a>", ">青空文庫</a>", 1)
    result, article_count = re.subn(
        r'<article id="reading-area".*?</article>',
        lambda _: article,
        result,
        count=1,
        flags=re.DOTALL,
    )
    if (title_count, source_count, article_count) != (1, 1, 1):
        raise ValueError("Reader template did not contain the expected title, source link, and article")
    return apply_work_reader_settings(
        result,
        notebook_key=f"{work.work_id}-forgetful-words-v1",
        library_href=work.library_file,
        export_name=f"{work.work_id}-word-notebook.json",
        hidden_surfaces=hidden_surfaces_for_work(work.work_id),
        scale_key=f"{work.work_id}-reading-scale-v1",
    )


def write_library(root: Path, work: AozoraWork, chapters: list[dict[str, object]]) -> Path:
    parts = [
        {
            "id": chapter["id"],
            "label": chapter["title"],
            "output_file": chapter["output_file"],
        }
        for chapter in chapters
    ]
    html_text = render_game_library(
        title=work.title,
        last_reader_key=f"{work.work_id}-last-reader-v1",
        parts=parts,
        loaded_part_id=str(chapters[0]["id"]),
    )
    html_text = html_text.replace("All parts", work.author, 1)
    destination = root / "output" / work.library_file
    destination.parent.mkdir(exist_ok=True)
    write_game_library(destination, html_text)
    return destination


def build_work(root: Path, work: AozoraWork | str) -> list[Path]:
    if isinstance(work, str):
        work = get_work(work)
    source = (root / work.source_html).read_text(encoding=SOURCE_ENCODING)
    chapters = split_aozora_chapters(work, source)
    analyzer = SudachiAnalyzer()
    store = load_glossary_store(root, work.work_id)
    store.old_spellings = load_old_spellings(work.work_id)
    store.book_glosses = load_book_glosses(work.work_id)
    store.name_notes = character_name_notes(work.work_id)
    coverage = CoverageReport()
    names = default_character_names(work.work_id)
    generated = [write_library(root, work, chapters)]
    for index, chapter in enumerate(chapters):
        print(f"[{chapter['id']}/{len(chapters):02d}] {chapter['title']}", flush=True)
        nxt = chapters[index + 1] if index + 1 < len(chapters) else None
        page = render_chapter(root, work, chapter, analyzer, store, coverage, names, nxt)
        generated.append(write_game_html(root, str(chapter["output_file"]), page))
    return generated


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("work", choices=sorted(WORKS), help="work id from WORKS, for example rashomon")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    for path in build_work(root, args.work):
        print(path.name, flush=True)


if __name__ == "__main__":
    main()
