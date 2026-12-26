from __future__ import annotations

import html
import json
from pathlib import Path


GROUPED_KINDS = frozenset({"episode", "case"})
# Runs before the page paints, so a reader who chose dark never sees a light flash.
THEME_SCRIPT = """<script>
    (() => {
      const applyTheme = () => {
        try { document.documentElement.dataset.theme = localStorage.getItem('study-theme-v1') === 'dark' ? 'dark' : 'light'; } catch (error) {}
      };
      applyTheme();
      // A choice made in another frame or tab, and a page restored by the back button.
      window.addEventListener('storage', applyTheme);
      window.addEventListener('pageshow', (event) => { if (event.persisted) applyTheme(); });
    })();
  </script>"""


def load_parts(path: Path) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_loaded_part_id(path: Path) -> str:
    return json.loads(Path(path).read_text(encoding="utf-8"))["loaded_part_id"]


def _part_link(label: str, href: str, current: bool) -> str:
    current_attr = ' aria-current="page"' if current else ""
    loaded_class = " is-loaded" if current else ""
    return (
        f'<a class="part-link{loaded_class}" href="{html.escape(href, quote=True)}" '
        f'target="reader-frame"{current_attr}>{html.escape(label)}</a>'
    )


def render_game_library(
    *,
    title: str,
    last_reader_key: str,
    parts: list[dict],
    loaded_part_id: str,
    scenes_by_part: dict[str, list[dict]] | None = None,
    grouped_kinds: frozenset[str] | None = None,
) -> str:
    scenes_by_part = scenes_by_part or {}
    grouped_kinds = grouped_kinds or GROUPED_KINDS
    items: list[str] = []
    loaded_href = ""
    for part in parts:
        if part.get("kind") in grouped_kinds:
            scenes = scenes_by_part.get(part["id"], [])
            current_in_group = any(scene["id"] == loaded_part_id for scene in scenes)
            collapsed = "" if current_in_group else " is-collapsed"
            aria_expanded = "true" if current_in_group else "false"
            scene_items = []
            for scene in scenes:
                current = scene["id"] == loaded_part_id
                if current:
                    loaded_href = scene["output_file"]
                scene_items.append(
                    "<li>"
                    + _part_link(scene["label"], scene["output_file"], current)
                    + "</li>"
                )
            nested = "\n            ".join(scene_items)
            items.append(
                "<li>"
                f'<section class="adv-group{collapsed}">'
                f'<button type="button" class="adv-toggle" aria-expanded="{aria_expanded}">'
                f'{html.escape(part["label"])}</button>'
                f"<ol>\n            {nested}\n          </ol>"
                "</section>"
                "</li>"
            )
            continue
        current = part["id"] == loaded_part_id
        if current:
            loaded_href = part["output_file"]
        items.append(
            "<li>" + _part_link(part["label"], part["output_file"], current) + "</li>"
        )
    if not loaded_href:
        raise ValueError(f"Unknown loaded part: {loaded_part_id}")

    nav = "\n        ".join(items)
    escaped_title = html.escape(title)
    escaped_key = html.escape(last_reader_key, quote=True)
    return f"""<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escaped_title}</title>
  {THEME_SCRIPT}
  <style>
    :root {{
      color-scheme: light;
      --rail-width: 19rem;
      --rail: #e9e4d8;
      --rail-raised: #f2eee5;
      --ink: #26231f;
      --muted: #6b655b;
      --line: #d6cfc0;
      --bookmark: #2f4f8f;
      --frame: #e9e4d8;
      --rail-shadow: rgb(40 30 20 / 14%);
      --control-radius: .55rem;
      --header-offset: 4.15rem;
    }}
    /* The reader's bar is shorter on phones; the drawer starts where it ends. */
    @media (max-width: 700px) {{ :root {{ --header-offset: 3.4rem; }} }}
    @media (orientation: landscape) and (max-height: 500px) {{ :root {{ --header-offset: 3.35rem; }} }}
    :root[data-theme="dark"] {{
      color-scheme: dark;
      --rail: #171714;
      --rail-raised: #24231f;
      --ink: #f1ede3;
      --muted: #aaa397;
      --line: #454139;
      --bookmark: #ea9982;
      --frame: #171714;
      --rail-shadow: rgb(0 0 0 / 28%);
    }}
    * {{ box-sizing: border-box; }}
    html, body {{ width: 100%; height: 100%; margin: 0; overflow: hidden; }}
    body {{
      position: relative;
      color: var(--ink);
      background: var(--rail);
      font-family: "Avenir Next", "Hiragino Sans", "Yu Gothic", sans-serif;
    }}
    #library-toggle {{
      position: absolute;
      width: 1px;
      height: 1px;
      overflow: hidden;
      clip: rect(0 0 0 0);
      clip-path: inset(50%);
      white-space: nowrap;
      border: 0;
      padding: 0;
    }}
    #library-backdrop {{
      position: fixed;
      inset: var(--header-offset) 0 0 0;
      z-index: 20;
      border: 0;
      background: rgb(0 0 0 / 18%);
      cursor: pointer;
    }}
    body.sidebar-closed #library-backdrop {{ display: none; }}
    aside {{
      position: fixed;
      inset: var(--header-offset) auto 0 0;
      z-index: 30;
      width: min(var(--rail-width), calc(100vw - 3rem));
      height: auto;
      display: flex;
      flex-direction: column;
      overflow: hidden;
      border-right: 1px solid var(--line);
      background: var(--rail-raised);
      box-shadow: 12px 0 32px var(--rail-shadow);
      transform: translateX(0);
      transition: transform 180ms ease;
    }}
    body.sidebar-closed aside {{
      transform: translateX(-105%);
      visibility: hidden;
      pointer-events: none;
    }}
    .library-head {{ flex: 0 0 auto; padding: .9rem 1.25rem .5rem; border-bottom: 1px solid var(--line); }}
    .library-mark {{ display: grid; gap: .2rem; margin: 0 0 .4rem; }}
    .library-mark strong {{ font-size: 1.05rem; }}
    .library-mark span, .works-link {{ color: var(--muted); font-size: .78rem; }}
    .works-link {{ display: inline-flex; align-items: center; min-width: 44px; min-height: 44px; margin: -12.5px 0 calc(.6rem - 12.5px); color: var(--bookmark); }}
    nav {{ flex: 1; overflow: auto; padding: 0 0 2rem; }}
    ol {{ list-style: none; margin: 0; padding: 0; }}
    .part-link {{
      display: block;
      padding: .7rem 1.25rem;
      border-bottom: 1px solid var(--line);
      color: inherit;
      text-decoration: none;
      line-height: 1.35;
    }}
    .part-link[aria-current="page"] {{ background: color-mix(in srgb, var(--bookmark) 12%, transparent); font-weight: 600; }}
    .adv-group {{ display: grid; gap: .35rem; }}
    .adv-toggle {{
      display: block;
      width: 100%;
      padding: .55rem .7rem;
      border: 1px solid var(--line);
      border-radius: var(--control-radius);
      color: inherit;
      background: transparent;
      font: inherit;
      font-weight: 700;
      text-align: left;
      cursor: pointer;
    }}
    .adv-group.is-collapsed > ol {{ display: none; }}
    iframe {{ position: absolute; inset: 0; width: 100%; height: 100%; border: 0; background: var(--frame); }}
  </style>
</head>
<body class="sidebar-closed">
  <button type="button" id="library-toggle" aria-controls="library-sidebar" aria-expanded="false">目次</button>
  <button type="button" id="library-backdrop" tabindex="-1" aria-hidden="true"></button>
  <aside id="library-sidebar" aria-label="Chapter parts">
    <div class="library-head">
      <p class="library-mark"><strong>{escaped_title}</strong><span>All parts</span></p>
      <a class="works-link" href="works.html">Works</a>
    </div>
    <nav>
      <ol>
        {nav}
      </ol>
    </nav>
  </aside>
  <iframe id="reader-frame" name="reader-frame" title="Selected part" src="{html.escape(loaded_href, quote=True)}"></iframe>
  <script>
    (() => {{
      const LAST_READER_KEY = '{escaped_key}';
      const body = document.body;
      const toggle = document.getElementById('library-toggle');
      const backdrop = document.getElementById('library-backdrop');
      const frame = document.getElementById('reader-frame');
      const links = [...document.querySelectorAll('.part-link')];
      const groups = [...document.querySelectorAll('.adv-group')];
      const setClosed = (closed) => {{
        body.classList.toggle('sidebar-closed', closed);
        toggle.setAttribute('aria-expanded', String(!closed));
      }};
      const setGroupOpen = (group, open) => {{
        group.classList.toggle('is-collapsed', !open);
        const button = group.querySelector('.adv-toggle');
        if (button) button.setAttribute('aria-expanded', String(open));
      }};
      const expandOnly = (group) => {{
        groups.forEach((item) => setGroupOpen(item, item === group));
      }};
      const chapterName = (href) => decodeURIComponent((href || '').split(/[?#]/)[0].split('/').pop()).replace(/(-reader)?(\\.html)?$/, '');
      const linkNamed = (name) => links.find((link) => chapterName(link.getAttribute('href')) === name);
      const addressedLink = () => {{
        try {{ return linkNamed(decodeURIComponent(location.hash.slice(1))); }} catch (error) {{ return undefined; }}
      }};
      const framedLink = () => {{
        try {{ return linkNamed(chapterName(frame.contentWindow.location.pathname)); }} catch (error) {{ return undefined; }}
      }};
      const addressFor = (link) => `#${{encodeURIComponent(chapterName(link.getAttribute('href')))}}`;
      let awaited = null;
      const markReader = (link) => {{
        links.forEach((item) => item.removeAttribute('aria-current'));
        link.setAttribute('aria-current', 'page');
        expandOnly(link.closest('.adv-group'));
      }};
      // replace() keeps the frame out of the history, so Back moves one chapter per press.
      const showReader = (link) => {{
        markReader(link);
        awaited = link;
        frame.contentWindow.location.replace(new URL(link.getAttribute('href'), location.href).href);
        try {{ localStorage.setItem(LAST_READER_KEY, link.getAttribute('href')); }} catch (error) {{}}
        setClosed(true);
      }};
      const selectReader = (link) => {{
        if (link !== addressedLink()) history.pushState(null, '', addressFor(link));
        showReader(link);
      }};
      toggle.addEventListener('click', () => {{
        setClosed(!body.classList.contains('sidebar-closed'));
      }});
      backdrop.addEventListener('click', () => setClosed(true));
      document.addEventListener('keydown', (event) => {{
        if (event.key === 'Escape') setClosed(true);
      }});
      groups.forEach((group) => {{
        const button = group.querySelector('.adv-toggle');
        if (!button) return;
        button.addEventListener('click', () => {{
          setGroupOpen(group, group.classList.contains('is-collapsed'));
        }});
      }});
      links.forEach((link) => link.addEventListener('click', (event) => {{
        event.preventDefault();
        selectReader(link);
      }}));
      const firstLink = links.find((link) => link.hasAttribute('aria-current')) || links[0];
      // Links inside a chapter can change the frame by themselves; the address follows.
      frame.addEventListener('load', () => {{
        const framed = framedLink();
        if (!framed || (awaited && framed !== awaited)) return;
        awaited = null;
        if (framed === addressedLink()) return;
        history.replaceState(null, '', addressFor(framed));
        markReader(framed);
      }});
      window.addEventListener('popstate', () => {{
        const link = addressedLink() || firstLink;
        if (link !== framedLink()) showReader(link);
      }});
      let saved = null;
      if (!location.hash) {{
        try {{ saved = localStorage.getItem(LAST_READER_KEY); }} catch (error) {{}}
      }}
      const restored = addressedLink() || (saved && links.find((link) => link.getAttribute('href') === saved));
      if (restored) showReader(restored);
      history.replaceState(null, '', addressFor(restored || firstLink));
    }})();
  </script>
</body>
</html>
"""


def write_game_library(path: Path, html_text: str) -> Path:
    output = Path(path)
    output.write_text(html_text, encoding="utf-8")
    return output
