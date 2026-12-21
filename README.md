# Kotodana（ことだな）

A Japanese study reader you run on your own computer. You give it a chapter of
Japanese text; it builds a reader page with furigana, tap-for-meaning word cards
(Korean glosses), a word notebook, and read-aloud.

The repository has no story text. You supply your own.

License: Apache-2.0 for the code (see LICENSE and NOTICE).

## The Kotodana site

`site/` is the public Kotodana bookshelf: public-domain books (from Aozora
Bunko) built with this reader, with no login. It is a plain static site; serve
the folder as it is (for example on Cloudflare Pages with `site` as the output
directory). Today it has 吾輩は猫である (夏目漱石), 羅生門 (芥川竜之介),
藪の中 (芥川竜之介), 倫敦塔 (夏目漱石), 陰翳礼讃 (谷崎潤一郎), 茶の本
(岡倉天心, 村岡博訳), 坊っちゃん (夏目漱石), and こころ (夏目漱石).

`site/index.html` is the shelf page. This repository builds the books.

```sh
python scripts/build_wagahai.py
python scripts/build_aozora_work.py rashomon
python scripts/publish_site.py
```

`build_aozora_work.py` also builds yabunonaka, rondonto, inei-raisan, cha-no-hon, botchan, and kokoro. Builds land in `output/` with the word notebook and local read-aloud. `publish_site.py` copies them into `site/`, hides the notebook, and keeps Wagahai's recorded clips in `site/audio/`. Aozora source HTML stays in `aozora/`, which git ignores.

The recorded read-aloud clips in `site/audio/` are not included in this
repository, so Wagahai's recorded read-aloud is silent when you serve a fresh
clone's `site/` folder.

## Use with an AI assistant

Kotodana is set up so you can open this folder in an AI coding assistant
(Claude Code, Cursor, Codex, or similar) and ask it to build reader pages from
your own Japanese text. [AGENTS.md](AGENTS.md) gives the assistant the chapter
file format, where your files go, the conversion steps, and the build and
check commands.

For example, ask: "Read AGENTS.md, convert the chapters in my `sources/`
folder into Kotodana chapter files, build them, and check the result."

Your files, converted chapters, and built pages stay on your computer.
`sources/` and `output/` are ignored by git, so they are not committed.

## How to use it on your computer

![Two paths. Your own chapter HTML goes through scripts/build_reader.py and becomes a reader page with furigana and tap-for-meaning word cards; an optional voice reads it aloud in the browser. Listed Aozora books go through scripts/build_aozora_work.py and become chapter pages with a 目次 (contents) page.](docs/bring-your-own-text.svg)

The steps below follow the left path. The diagram's source is
`docs/bring-your-own-text.html`.

### 1. Install

You need Python 3.12 or newer and git.

```sh
git clone https://github.com/russkysong/kotodana.git
cd kotodana
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
```

On Windows, activate with `.venv\Scripts\activate` instead.

### 2. Bring your own files

Kotodana reads one chapter per HTML file. If your text is plain text, another
HTML format, or script files extracted from a game you own, convert each
chapter into this format first (an AI assistant can do this; see
[AGENTS.md](AGENTS.md)).

Save each chapter as a UTF-8 HTML file in `sources/`, which git ignores. The
file needs three things:

- the chapter title in an element with class `p-novel__title`
- a source link in `<meta property="og:url" content="...">`
- the paragraphs as `<p>` elements inside `.p-novel__body .p-novel__text`

`examples/sample-chapter.html` is a complete made-up example. Copy it and
replace the title, link and paragraphs with your own text. An empty paragraph
(`<p><br></p>`) becomes a blank line. If your text has no source link, put a
local placeholder in the `og:url` tag, such as `file:///sources/my-story/01`.

### 3. Build a reader page

```sh
python scripts/build_reader.py examples/sample-chapter.html
```

This writes `output/sample-chapter-reader.html`. For your own file:

```sh
python scripts/build_reader.py sources/my-chapter.html
python scripts/build_reader.py sources/my-chapter.html --out output/chapter-1.html
```

For several chapters, build each file into `output/`:

```sh
for f in sources/my-story/*.html; do
  python scripts/build_reader.py "$f" --out "output/my-story-$(basename "$f" .html)-reader.html"
done
```

The header's 目次 (contents) link appears only when a library page
is in the same output folder; otherwise it is left out.

The page layout comes from `examples/reader-template.html`. Use
`--template your-template.html` to try a different one.

### 4. Open it

```sh
cd output
python3 -m http.server 8000
```

Then open `http://127.0.0.1:8000/sample-chapter-reader.html` in your browser.

- Tap or click a word to see its reading and meaning; add it to the notebook
  (単語帳) or mark it as known. The notebook is saved in your browser.
- Press ▶ to read aloud. It uses your browser's Japanese voice. If VOICEVOX
  is running on this computer (port 50021), the reader uses it instead.

### Optional: more word meanings

Meanings come from the glossary files in `scripts/` (`glossary_*_ko.json`).
Words not in them still get a reading and a dictionary link. Dictionary data
credits are in `data/JMDICT-LICENSE.txt`.

### Run the tests

```sh
pip install pytest
python -m pytest -q tests
```

On a fresh clone, tests that need the Aozora source files in `aozora/` or the
recorded clips in `site/audio/` are skipped, because those files are not in
the repository.
