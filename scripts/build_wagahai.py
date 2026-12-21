"""Build 吾輩は猫である readers from the Aozora ruby HTML."""
from __future__ import annotations

import html
import re
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString, Tag

from build_readers import CoverageReport, annotate_fragment, load_book_glosses, load_glossary_store, load_old_spellings
from character_names import character_name_notes, default_character_names
from game_library import render_game_library, write_game_library
from game_reader import hidden_surfaces_for_work, write_game_html
from japanese_analyzer import SudachiAnalyzer
from reader_work import apply_work_reader_settings

WORK_ID = "wagahai"
WORK_TITLE = "吾輩は猫である"
AUTHOR = "夏目漱石"
SOURCE_URL = "https://www.aozora.gr.jp/cards/000148/files/789_14547.html"
SOURCE_HTML = Path("aozora") / "789_14547.html"
LIBRARY_FILE = "wagahai-reader.html"
CHAPTER_TITLES = ("一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一")
SENTENCE_END = frozenset("。？！")
MAX_SENTENCE_CHARS = 400


def chapter_id(index: int) -> str:
    return f"{index:02d}"


def output_file(index: int) -> str:
    return f"{WORK_ID}-{chapter_id(index)}-reader.html"


def chapter_key(chapter: dict[str, object]) -> str:
    """The page's name without its ending (wagahai-01): chapter numbers alone repeat across books."""
    return str(chapter["output_file"]).removesuffix("-reader.html")


def heading_wrapper(node: Tag) -> Tag:
    parent = node.find_parent("div", class_=lambda value: value and "jisage" in value)
    return parent or node


def split_aozora_chapters(html_text: str) -> list[dict[str, object]]:
    soup = BeautifulSoup(html_text, "html.parser")
    main = soup.select_one(".main_text")
    if main is None:
        raise ValueError("Aozora HTML is missing .main_text")
    headings = main.select("h4.naka-midashi")
    titles = tuple(heading.get_text(strip=True) for heading in headings)
    if titles != CHAPTER_TITLES:
        raise ValueError(f"Unexpected Aozora chapter titles: {titles}")

    chapters: list[dict[str, object]] = []
    for index, heading in enumerate(headings, 1):
        start = heading_wrapper(heading)
        end = heading_wrapper(headings[index]) if index < len(headings) else None
        nodes: list[object] = []
        for sibling in start.next_siblings:
            if end is not None and sibling is end:
                break
            if isinstance(sibling, Tag) and "bibliographical_information" in (sibling.get("class") or []):
                break
            nodes.append(sibling)
        paragraphs = refine_paragraphs(paragraphs_from(nodes))
        if not paragraphs:
            raise ValueError(f"Chapter {titles[index - 1]} has no paragraphs")
        chapters.append({
            "id": chapter_id(index),
            "title": titles[index - 1],
            "output_file": output_file(index),
            "paragraphs": paragraphs,
        })
    return chapters


def unwrap_aozora_markup(markup: str) -> str:
    soup = BeautifulSoup(markup, "html.parser")
    for img in soup.select("img.gaiji"):
        img.replace_with("※")
    for note in soup.select("span.notes"):
        note.decompose()
    for rb in soup.find_all("rb"):
        rb.unwrap()
    return soup.decode_contents()


def paragraphs_from(nodes: list[object]) -> list[str]:
    buf: list[str] = []
    paragraphs: list[str] = []

    def flush() -> None:
        markup = unwrap_aozora_markup("".join(buf)).strip().lstrip("　 \t")
        buf.clear()
        if markup:
            paragraphs.append(markup)

    for node in nodes:
        if isinstance(node, NavigableString):
            text = str(node)
            if text.strip():
                buf.append(text)
            continue
        if not isinstance(node, Tag):
            continue
        if node.name == "br":
            flush()
            continue
        buf.append(str(node))
    flush()
    return paragraphs


def iter_visible(markup: str):
    in_tag = False
    for index, char in enumerate(markup):
        if char == "<":
            in_tag = True
        if in_tag:
            if char == ">":
                in_tag = False
            continue
        yield index, char


def visible_length(markup: str) -> int:
    return sum(1 for _ in iter_visible(markup))


def split_sentences(markup: str) -> list[str]:
    pieces: list[str] = []
    start = 0
    depth = 0
    for index, char in iter_visible(markup):
        if char == "「":
            depth += 1
        elif char == "」" and depth:
            depth -= 1
        elif char in SENTENCE_END and depth == 0:
            chunk = markup[start:index + 1].strip().lstrip("　 \t")
            if chunk:
                pieces.extend(split_long_sentence(chunk))
            start = index + 1
    rest = markup[start:].strip().lstrip("　 \t")
    if rest:
        pieces.extend(split_long_sentence(rest))
    return pieces or [markup]


def split_long_sentence(markup: str, max_chars: int = MAX_SENTENCE_CHARS) -> list[str]:
    if visible_length(markup) <= max_chars:
        return [markup]
    visible = 0
    vis_at: dict[int, int] = {}
    commas: list[int] = []
    for index, char in iter_visible(markup):
        visible += 1
        if char == "、":
            end = index + 1
            commas.append(end)
            vis_at[end] = visible
    if not commas:
        return [markup]
    pieces: list[str] = []
    start = 0
    consumed = 0
    previous: tuple[int, int] | None = None
    for end in commas:
        vis = vis_at[end]
        if vis - consumed >= max_chars:
            cut_end, cut_vis = previous if previous is not None else (end, vis)
            chunk = markup[start:cut_end].strip().lstrip("　 \t")
            if chunk:
                pieces.append(chunk)
            start = cut_end
            consumed = cut_vis
            previous = None if end == cut_end else (end, vis)
        else:
            previous = (end, vis)
    rest = markup[start:].strip().lstrip("　 \t")
    if rest:
        pieces.append(rest)
    return pieces or [markup]


def refine_paragraphs(paragraphs: list[str]) -> list[dict[str, list[str]]]:
    refined: list[dict[str, list[str]]] = []
    for paragraph in paragraphs:
        sentences = split_sentences(paragraph)
        if sentences:
            refined.append({"sentences": sentences})
    return refined


def render_chapter(
    root: Path,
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
    for index, paragraph in enumerate(paragraphs, 1):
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
        rendered.append(f'<p id="P{index}">' + "".join(spans) + "</p>")
    title = str(chapter["title"])
    annotated_title = annotate_fragment(
        title, analyzer, store, coverage, chapter_key(chapter), names, keep_source_ruby=True,
    )
    next_attrs = ""
    if next_chapter:
        next_attrs = (
            f' data-next-href="{html.escape(str(next_chapter["output_file"]), quote=True)}"'
            f' data-next-label="{html.escape(str(next_chapter["title"]), quote=True)}"'
        )
    article = (
        f'<article id="reading-area" class="novel wagahai" aria-labelledby="chapter-title"{next_attrs}>\n'
        f'  <p class="eyebrow">{html.escape(AUTHOR)} · 青空文庫</p>\n'
        f'  <h1 id="chapter-title">{annotated_title}</h1>\n'
        '  <div id="novel-body">\n'
        + "\n".join(rendered)
        + "\n  </div>\n</article>"
    )
    template = (root / "examples" / "book-reader-template.html").read_text(encoding="utf-8")
    result, title_count = re.subn(
        r"<title>.*?</title>",
        f"<title>{html.escape(WORK_TITLE)}　{html.escape(title)} · 学習リーダー</title>",
        template,
        count=1,
        flags=re.DOTALL,
    )
    for template_brand in ("<strong>学習リーダー</strong>",):
        if template_brand in result:
            result = result.replace(template_brand, f"<strong>{html.escape(WORK_TITLE)}</strong>", 1)
            break
    result = result.replace("<span>JAPANESE READING MODE</span>", f"<span>{html.escape(AUTHOR)}</span>", 1)
    result, source_count = re.subn(
        r'(<a class="source-link" href=")[^"]+',
        rf"\g<1>{SOURCE_URL}",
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
        notebook_key=f"{WORK_ID}-forgetful-words-v1",
        library_href=LIBRARY_FILE,
        export_name=f"{WORK_ID}-word-notebook.json",
        hidden_surfaces=hidden_surfaces_for_work(WORK_ID),
        scale_key=f"{WORK_ID}-reading-scale-v1",
    )


def write_library(root: Path, chapters: list[dict[str, object]]) -> Path:
    parts = [
        {
            "id": chapter["id"],
            "label": chapter["title"],
            "output_file": chapter["output_file"],
        }
        for chapter in chapters
    ]
    html_text = render_game_library(
        title=WORK_TITLE,
        last_reader_key=f"{WORK_ID}-last-reader-v1",
        parts=parts,
        loaded_part_id=str(chapters[0]["id"]),
    )
    html_text = html_text.replace("All parts", AUTHOR, 1)
    destination = root / "output" / LIBRARY_FILE
    destination.parent.mkdir(exist_ok=True)
    write_game_library(destination, html_text)
    return destination


def build_wagahai(root: Path) -> list[Path]:
    source = (root / SOURCE_HTML).read_text(encoding="utf-8")
    chapters = split_aozora_chapters(source)
    analyzer = SudachiAnalyzer()
    store = load_glossary_store(root, WORK_ID)
    store.name_notes = character_name_notes(WORK_ID)
    store.curated_names = True
    store.old_spellings = load_old_spellings(WORK_ID)
    store.book_glosses = load_book_glosses(WORK_ID)
    coverage = CoverageReport()
    names = default_character_names(WORK_ID)
    generated = [write_library(root, chapters)]
    for index, chapter in enumerate(chapters):
        print(f"[{chapter['id']}/11] {chapter['title']}", flush=True)
        nxt = chapters[index + 1] if index + 1 < len(chapters) else None
        page = render_chapter(root, chapter, analyzer, store, coverage, names, nxt)
        generated.append(write_game_html(root, str(chapter["output_file"]), page))
    return generated


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    for path in build_wagahai(root):
        print(path.name, flush=True)


if __name__ == "__main__":
    main()
