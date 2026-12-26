# Building a page from your own text

These steps make a reader page on your own computer. Your text stays there: git ignores the `sources/` and `output/` folders.

## 1. Install

You need git and Python 3.12 or newer.

```sh
git clone https://github.com/russkysong/kotodana.git
cd kotodana
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
```

On Windows, activate with `.venv\Scripts\activate`.

## 2. Try the example

```sh
python scripts/build_reader.py examples/sample-chapter.html
cd output
python3 -m http.server 8000
```

Open http://127.0.0.1:8000/sample-chapter-reader.html in your browser and tap a word.

A fresh copy of the repository has fewer meanings than the website, because one large dictionary file is not included. A word without a meaning still shows its reading and a link to a dictionary.

## 3. Prepare your text

Save each chapter as a UTF-8 HTML file in `sources/`. The file needs:

- the chapter title in an element with the class `p-novel__title`
- a source link in `<meta property="og:url" content="...">`; without one, write a placeholder such as `file:///sources/my-story/01`
- the paragraphs as `<p>` elements inside `.p-novel__body .p-novel__text`

An empty paragraph, `<p><br></p>`, becomes a blank line. The simplest way is to copy `examples/sample-chapter.html` and replace its text.

## 4. Build it

```sh
python scripts/build_reader.py sources/my-chapter.html
```

The page is written to `output/my-chapter-reader.html`. Use `--out` to choose another name:

```sh
python scripts/build_reader.py sources/my-chapter.html --out output/chapter-1.html
```

These pages also have a word notebook, saved in your browser, and read-aloud. Read-aloud uses your browser's Japanese voice, or VOICEVOX if it is running on your computer.

## Run the tests

```sh
pip install pytest
python -m pytest -q tests
```

Some tests are skipped in a fresh copy because they need the book files or the recorded voice, which are not in the repository.

## Rebuild the website's books

This needs each book's HTML file from Aozora Bunko in `aozora/`. The file names are in `WORKS` in `scripts/build_aozora_work.py`, and in `scripts/build_wagahai.py`.

```sh
python scripts/build_wagahai.py
python scripts/build_aozora_work.py rashomon
python scripts/publish_site.py
```

The other names are `yabunonaka`, `rondonto`, `inei-raisan`, `cha-no-hon`, `botchan` and `kokoro`. Build all eight before you run `publish_site.py`: it removes old chapter pages from `site/` before it copies the new ones. It also needs `scripts/private_names.txt`, a list of words that must not be published, one per line. The file may be empty.
