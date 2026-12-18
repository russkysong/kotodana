# AGENTS.md — instructions for AI coding assistants

Kotodana builds a Japanese study reader page (furigana, tap-for-meaning Korean
gloss cards, word notebook, read-aloud) from a chapter HTML file the user
supplies. This file tells an AI assistant how to turn a user's own local text
into chapter files and build reader pages. Everything runs locally.

## Rule for user files

Keep the user's source files, converted chapters, and built pages on this
computer. Never commit, push, or upload them. `sources/` and `output/` are
gitignored for this reason; keep it that way, and put user files only there.

## Setup

Python 3.12 or newer.

```sh
python3 -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Input contract: chapter HTML

`scripts/build_reader.py` reads one chapter per file through
`extract_chapter()` in `scripts/build_readers.py`. The file must be UTF-8 HTML
and contain all three of these:

| Part | Selector | Notes |
| --- | --- | --- |
| Chapter title | `.p-novel__title` | Its text becomes the page title. |
| Source link | `meta[property="og:url"]` | The `content` value becomes the source link on the page. If the text has no URL, use a local placeholder such as `file:///sources/my-story/01`. |
| Body | `.p-novel__body .p-novel__text` | Only direct `<p>` children are read. One `<p>` per paragraph. |

Details:

- Give each paragraph an `id` (`L1`, `L2`, ...). Ids are optional but keep
  read-aloud and saved positions stable.
- `<p><br></p>` (an empty paragraph) becomes a blank line.
- Paragraph ids starting with `La` start an afterword section (作者より).
- Put dialogue in its own `<p>`, keeping the original quotation marks.
- Plain text in paragraphs is enough; the builder adds furigana itself.
- If any of the three parts is missing, the build stops with exit code 1 and
  lists what is missing.

`examples/sample-chapter.html` is a complete made-up example. Copy its
structure exactly.

## Where files go

```
sources/                 user's own files and converted chapters (gitignored)
  my-story/
    01.html
    02.html
output/                  built reader pages (gitignored)
  my-story-01-reader.html
```

Name chapters so they sort in reading order (`01.html`, `02.html`, ...).

## Workflow: user's files to reader pages

1. Ask the user where their local files are (plain text, HTML, or script files
   extracted from a game they own). Work only with files already on this
   computer.
2. Inspect the format: encoding, how chapters or scenes are separated, and
   whether lines carry speaker names or markup.
3. Convert each chapter or scene into one chapter HTML file in `sources/`
   that meets the input contract above. Copy the user's text exactly; do not
   translate, rewrite, or add text. Keep speaker names as they appear in the
   source.
4. Build each chapter (see commands below).
5. Verify (see below) and tell the user the output paths and how to open them.

## Build commands

One chapter:

```sh
python scripts/build_reader.py sources/my-story/01.html
# writes output/01-reader.html
python scripts/build_reader.py sources/my-story/01.html --out output/my-story-01-reader.html
```

Several chapters into one folder:

```sh
for f in sources/my-story/*.html; do
  python scripts/build_reader.py "$f" --out "output/my-story-$(basename "$f" .html)-reader.html" || break
done
```

Open the result:

```sh
cd output && python3 -m http.server 8000
# then http://127.0.0.1:8000/my-story-01-reader.html
```

The page template is `library-prologue-reader.html` at the repo root if it
exists, otherwise `examples/reader-template.html`. `--template FILE` overrides.

The 目次 (contents) link in the header points to `library-reader.html` in the
same folder. The build removes the link when that library page is not there,
so single-chapter output never links to a missing page.

## Verify

```sh
pip install pytest
python -m pytest -q tests
```

On a fresh clone, tests that need local Aozora sources (`aozora/`) or recorded
clips (`site/audio/`) skip with a reason; there should be no failures.

Check a built page:

```sh
python scripts/build_reader.py examples/sample-chapter.html
test -s output/sample-chapter-reader.html && grep -c 'class="study-word"' output/sample-chapter-reader.html
```

For each user chapter, confirm the build exits 0, the output file is
non-empty, the `<title>` matches the chapter title, and the paragraph count
in `#novel-body` matches the source chapter.

## Repo map

- `scripts/build_reader.py` — one-chapter command-line build.
- `scripts/build_readers.py` — chapter parsing and reader rendering.
- `examples/` — sample chapter and page templates.
- `scripts/glossary_*_ko.json`, `data/` — Korean gloss data.
- `site/` — public bookshelf of public-domain Aozora books; do not put user
  pages there.
- `tests/` — test suite.
