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
藪の中 (芥川竜之介), 倫敦塔 (夏目漱石), 陰翳礼讃 (谷崎潤一郎), and 茶の本
(岡倉天心, 村岡博訳), 坊っちゃん (夏目漱石), and こころ (夏目漱石).

`site/index.html` is the shelf page. This repository builds the books.

```sh
python scripts/build_wagahai.py
python scripts/build_aozora_work.py rashomon
python scripts/publish_site.py
```

`build_aozora_work.py` also builds yabunonaka, rondonto, inei-raisan, cha-no-hon, botchan, and kokoro. Builds land in `output/` with the word notebook and local read-aloud. `publish_site.py` copies them into `site/`, hides the notebook, and keeps Wagahai's recorded clips in `site/audio/`. Aozora source HTML stays in `aozora/`, which git ignores.

## How to use it on your computer

![Two paths. Your own chapter HTML goes through scripts/build_reader.py and becomes a reader page with furigana and tap-for-meaning word cards; an optional voice reads it aloud in the browser. Listed Aozora books go through scripts/build_aozora_work.py and become chapter pages with a 目次 (contents) page.](docs/bring-your-own-text.svg)

The steps below follow the left path. The diagram's source is
`docs/bring-your-own-text.html`.

### 1. Install

You need Python 3.12 or newer and git.

```sh
git clone https://codeberg.org/russkysong/kotodana.git
cd kotodana
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
```

On Windows, activate with `.venv\Scripts\activate` instead.

### 2. Put your text in a chapter file

Save each chapter as an HTML file, anywhere you like (for example a `sources/`
folder, which git ignores). The file needs three things:

- the chapter title in an element with class `p-novel__title`
- a source link in `<meta property="og:url" content="...">`
- the paragraphs as `<p>` elements inside `.p-novel__body .p-novel__text`

`examples/sample-chapter.html` is a complete made-up example. Copy it and
replace the title, link and paragraphs with your own text. An empty paragraph
(`<p><br></p>`) becomes a blank line.

### 3. Build a reader page

```sh
python scripts/build_reader.py examples/sample-chapter.html
```

This writes `output/sample-chapter-reader.html`. For your own file:

```sh
python scripts/build_reader.py sources/my-chapter.html
python scripts/build_reader.py sources/my-chapter.html --out output/chapter-1.html
```

The page layout comes from `examples/reader-template.html` (or from
`library-prologue-reader.html` at the repo root, if you add one). Use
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
python -m pytest tests/test_build_reader_cli.py
```
