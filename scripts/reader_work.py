import json
import re
from functools import lru_cache
from pathlib import Path


NOVEL_TTS_WORKS = frozenset({"wagahai"})


@lru_cache(maxsize=8)
def worldview_keys_for_work(work_id: str) -> tuple[str, ...]:
    path = Path(__file__).with_name("glossary_worldview_ko.json")
    if not path.is_file():
        return ()
    payload = json.loads(path.read_text(encoding="utf-8"))
    return tuple(
        key for key, record in payload.get("entries", {}).items()
        if work_id in record.get("works", [work_id])
    )


def apply_work_reader_settings(
    html: str,
    *,
    notebook_key: str,
    library_href: str,
    export_name: str,
    hidden_surfaces: list[str] | None = None,
    scale_key: str | None = None,
) -> str:
    html = html.replace(
        "const STORAGE_KEY = 'reader-forgetful-words-v1';",
        f"const STORAGE_KEY = '{notebook_key}';",
    )
    html = html.replace("reader-word-notebook.json", export_name)
    html = html.replace('href="library-reader.html"', f'href="{library_href}"')
    work_id = Path(library_href).name.removesuffix("-reader.html")
    html = html.replace(
        "const TTS_RATE_KEY = 'reader-tts-rate-v1';",
        f"const TTS_RATE_KEY = '{work_id}-tts-rate-v1';",
    )
    html = html.replace(
        "const TTS_ENABLED = true;",
        f"const TTS_ENABLED = {'true' if work_id in NOVEL_TTS_WORKS else 'false'};",
    )
    html = html.replace(
        "const TTS_SINGLE_SPEAKER = false;",
        f"const TTS_SINGLE_SPEAKER = {'true' if work_id == 'wagahai' else 'false'};",
    )
    tts_cast = "null"
    html = re.sub(
        r"const TTS_CAST = .*?;",
        lambda _: f"const TTS_CAST = {tts_cast};",
        html,
        count=1,
    )
    if work_id not in NOVEL_TTS_WORKS:
        html = strip_tts_chrome(html)
    reference_keys = json.dumps(worldview_keys_for_work(work_id), ensure_ascii=False)
    html = re.sub(
        r"const HIDDEN_REFERENCE_KEYS = \[.*?\];",
        lambda _: f"const HIDDEN_REFERENCE_KEYS = {reference_keys};",
        html,
        count=1,
    )
    if scale_key:
        html = html.replace(
            "const SCALE_KEY = 'reader-reading-scale-v1';",
            f"const SCALE_KEY = '{scale_key}';",
        )
    if hidden_surfaces is not None:
        payload = json.dumps(list(hidden_surfaces), ensure_ascii=False)
        html = re.sub(
            r"const HIDDEN_NOTEBOOK_SURFACES = \[.*?\];",
            lambda _: f"const HIDDEN_NOTEBOOK_SURFACES = {payload};",
            html,
            count=1,
        )
    return html


TTS_STYLE = re.compile(r"    /\* tts \*/.*?    /\* /tts \*/", re.S)
TTS_CONTROLS = re.compile(
    r"      <div class=\"tts-controls\" aria-label=\"読み上げ\">.*?</div>\n",
    re.S,
)
TTS_SETTINGS = re.compile(
    r"          <div class=\"settings-row tts-settings\">\n"
    r"            <span class=\"settings-label\">読み上げ<span id=\"tts-engine\".*?</span></span>\n"
    r"            <div class=\"tts-rate-controls\" aria-label=\"読み上げ速度\">.*?</div>\n"
    r"          </div>\n",
    re.S,
)
TOOLBAR = re.compile(r"      <!-- reader-toolbar -->.*?<!-- /reader-toolbar -->\n", re.S)
OLD_HEADER_CONTROLS = re.compile(
    r"      <div class=\"font-controls\".*?</div>\n"
    r"(?:      <div class=\"tts-controls\".*?</div>\n)?",
    re.S,
)
FONT_CONTROLS = re.compile(r"(      <div class=\"font-controls\".*?</div>\n)", re.S)


def strip_tts_chrome(html: str) -> str:
    html = TTS_CONTROLS.sub("", html, count=1)
    html = TTS_SETTINGS.sub("", html, count=1)
    return html


def inject_tts_shell(page: str, template: str) -> str:
    tts_style = TTS_STYLE.search(template).group()
    if "/* tts */" in page:
        page = TTS_STYLE.sub(lambda _: tts_style, page, count=1)
    else:
        page = page.replace("    .font-controls {", tts_style + "\n    .font-controls {", 1)
    toolbar = TOOLBAR.search(template).group()
    if "<!-- reader-toolbar -->" in page:
        page = TOOLBAR.sub(lambda _: toolbar, page, count=1)
    elif OLD_HEADER_CONTROLS.search(page):
        page = OLD_HEADER_CONTROLS.sub(lambda _: toolbar, page, count=1)
    else:
        page = FONT_CONTROLS.sub(lambda match: match.group(1) + toolbar, page, count=1)
    return page
