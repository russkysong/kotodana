"""Publish the built book pages into the public Kotodana site.

Builds live in output/ with the word notebook and the local read-aloud.
Publishing copies them into site/ and strips the notebook, the voice engine,
and the internal glossary source line. Wagahai keeps its recorded clips
in site/audio/.

    python scripts/publish_site.py
    python scripts/publish_site.py --dest DIR
"""
from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

from reader_work import strip_tts_chrome

# Public-domain works only. Add a work here once its pages are built in output/.
PUBLIC_WORKS = ("wagahai", "rashomon", "yabunonaka", "rondonto", "inei-raisan", "cha-no-hon", "botchan", "kokoro")

# Read-aloud online uses only clips recorded ahead of time with VOICEVOX
# (scripts/make_static_audio.py → site/audio/<page>/). A page whose recording is
# not complete gets no voice at all: never the browser's built-in voice, and
# never a request to a voice engine on the visitor's computer.
VOICE_ON = "const TTS_ENABLED = true;"
VOICE_OFF = "const TTS_ENABLED = false;"
STATIC_AUDIO_OFF = "const TTS_STATIC_AUDIO = null;"
VOICE_CREDIT = "VOICEVOX:青山龍星"


def recorded_audio_folder(source: Path, dest: Path) -> str | None:
    """'audio/<page>/' when every sentence of the page has a recorded clip."""
    import json
    from make_static_audio import sentences

    folder = dest / "audio" / source.name.removesuffix("-reader.html")
    manifest_path = folder / "manifest.json"
    if not manifest_path.exists():
        return None
    manifest = json.loads(manifest_path.read_text())
    needed = [sentence_id for sentence_id, _ in sentences(source)]
    if not needed or any(i not in manifest or not (folder / f"{i}.m4a").exists() for i in needed):
        return None
    return f"audio/{folder.name}/"

# The word notebook (単語帳, "add to notebook", "I know this word") is offline-only.
# The page script still looks these elements up, so they are hidden, not removed.
NO_NOTEBOOK_STYLE = (
    "  <style>/* kotodana: no word notebook */ "
    "#open-notebook, #save-word, #mark-known { display: none !important; }</style>\n"
)
# The word card's source line ("jlpt-anki · max", "sakana-verify · …") names
# internal build layers; readers do not need it.
# #glossary-credit is separate: Wiktionary and JMdict require that link,
# so this style must not hide it.
NO_SOURCE_STYLE = "  <style>/* kotodana: no internal source line */ #glossary-source { display: none !important; }</style>\n"
FAVICON = '  <link rel="icon" type="image/svg+xml" href="favicon.svg">\n'

# Public sites use English for menus and controls (buttons, dialog titles, links).
# Word-card content stays Korean: meanings, part of speech, 고유명사/세계관 용어.
# (Same rule as the KO·RU Legal Glossary.)
UI_ENGLISH = (
    ('target="_parent">目次</a>', 'target="_parent">Contents</a>'),
    ('aria-controls="reader-settings-panel">設定</button>', 'aria-controls="reader-settings-panel">Settings</button>'),
    ('<span class="settings-label">文字サイズ</span>', '<span class="settings-label">Text size</span>'),
    ('<div class="font-controls" aria-label="文字サイズ">', '<div class="font-controls" aria-label="Text size">'),
    ('aria-label="文字サイズを小さく"', 'aria-label="Smaller text"'),
    ('aria-label="文字サイズを大きく"', 'aria-label="Larger text"'),
    ('aria-label="単語の意味" hidden>', 'aria-label="Word meaning" hidden>'),
    ('aria-label="単語の意味を閉じる"', 'aria-label="Close"'),
    ('#open-references::before { content: "고유명사";', '#open-references::before { content: "Names";'),
    ('aria-controls="references">고유명사 · 세계관</button>', 'aria-controls="references">Names &amp; terms</button>'),
    ('<h2 id="references-title">고유명사 · 세계관</h2>', '<h2 id="references-title">Names &amp; terms</h2>'),
    ('aria-label="고유명사 목록 닫기"', 'aria-label="Close"'),
    ('이 장에 나온 이름과 작품 용어입니다.', 'Names and terms in this chapter.'),
    ('rel="noreferrer">사전에서 더 보기 ↗</a>', 'rel="noreferrer">Dictionary ↗</a>'),
    ('rel="noreferrer">青空文庫</a>', 'rel="noreferrer">Aozora Bunko</a>'),
    ('브라우저 저장소를 사용할 수 없어 이번 창에서만 단어가 유지됩니다.', 'Your browser blocks storage, so settings last only for this window.'),
    ("'verified': '검증됨'", "'verified': 'Glossary'"),
    ("'auto': '자동 뜻풀이'", "'auto': 'Glossary'"),
    ("'lookup': '사전 확인'", "'lookup': 'Dictionary'"),
    ("'작품에 등장하는 고유명사입니다.' : '한국어 뜻이 없습니다. 사전에서 확인하세요.'",
     "'A name from the story.' : 'No Korean meaning yet. Try the dictionary.'"),
    ("'이 장에는 별도로 표시할 고유명사가 없습니다.'", "'No names in this chapter.'"),
    ("nav.setAttribute('aria-label', '次の章');", "nav.setAttribute('aria-label', 'Next chapter');"),
    ("label ? `次へ · ${label}` : '次の章へ'", "label ? `Next · ${label}` : 'Next chapter'"),
    ('<a class="works-link" href="./">本棚</a>', '<a class="works-link" href="./">Shelf</a>'),
    ('<span class="settings-label">ふりがな</span>', '<span class="settings-label">Furigana</span>'),
    ('<div class="tts-controls" aria-label="読み上げ">', '<div class="tts-controls" aria-label="Read aloud">'),
    ('aria-label="読み上げ開始">▶</button>', 'aria-label="Play">▶</button>'),
    ('aria-label="読み上げ停止">■</button>', 'aria-label="Stop">■</button>'),
    ('<span class="settings-label">読み上げ</span>', '<span class="settings-label">Read aloud</span>'),
    ('<div class="tts-rate-controls" aria-label="読み上げ速度">', '<div class="tts-rate-controls" aria-label="Reading speed">'),
    ('aria-label="読み上げを遅く">遅</button>', 'aria-label="Slower">−</button>'),
    ('aria-label="読み上げを速く">速</button>', 'aria-label="Faster">＋</button>'),
    ("ttsPlaying ? '読み上げ一時停止' : '読み上げ開始'", "ttsPlaying ? 'Pause' : 'Play'"),
    ("ttsEngineLabel.textContent = engine ? 'VOICEVOX' : '未接続';", "ttsEngineLabel.textContent = engine ? 'VOICEVOX' : 'Off';"),
    ("? `VOICEVOX (${engine})`", "? 'VOICEVOX:青山龍星'"),
    (": 'VOICEVOXを起動し、http://127.0.0.1:18768 のローカルリーダーを開いてください';", ": 'Read-aloud is off for this chapter.';"),
    ('<span class="settings-label">画面</span>', '<span class="settings-label">Theme</span>'),
    ('<div class="theme-choices" role="group" aria-label="画面">', '<div class="theme-choices" role="group" aria-label="Theme">'),
    ('aria-pressed="false">明</button>', 'aria-pressed="false">Light</button>'),
    ('aria-pressed="false">暗</button>', 'aria-pressed="false">Dark</button>'),
    ('<div class="furigana-levels" role="group" aria-label="ふりがな">', '<div class="furigana-levels" role="group" aria-label="Furigana">'),
    ('aria-pressed="false" title="N1・N2の語だけ">難</button>', 'aria-pressed="false" title="N1–N2 words only">Tough</button>'),
    ('aria-pressed="false" title="N3以上の語">中</button>', 'aria-pressed="false" title="N3 and harder">Medium</button>'),
    ('aria-pressed="false" title="N4以上の語">易</button>', 'aria-pressed="false" title="N4 and harder">Okay</button>'),
)
# Strings still in Korean on purpose: only the word notebook uses them, and it is
# hidden online (see NO_NOTEBOOK_STYLE).
def english_ui(text: str, name: str) -> str:
    for korean_or_japanese, english in UI_ENGLISH:
        text = text.replace(korean_or_japanese, english)
    return text


# Words that must never reach the public site.
PRIVATE_MARKERS = ("library-reader", "works.html")


def public_pages(output: Path, work_id: str) -> list[Path]:
    pages = sorted(output.glob(f"{work_id}-*reader.html"))
    if not any(path.name == f"{work_id}-reader.html" for path in pages):
        raise FileNotFoundError(f"{work_id}-reader.html is not built in {output}")
    return pages


def publish_page(source: Path, dest: Path) -> Path:
    text = source.read_text(encoding="utf-8")
    # The library's back link points at the private works hub; on Kotodana it is the shelf.
    text = text.replace('<a class="works-link" href="works.html">Works</a>',
                        '<a class="works-link" href="./">本棚</a>', 1)
    audio_folder = recorded_audio_folder(source, dest) if VOICE_ON in text else None
    if audio_folder:
        if STATIC_AUDIO_OFF not in text:
            raise ValueError(f"{source.name} has no recorded-audio switch")
        text = text.replace(STATIC_AUDIO_OFF, f"const TTS_STATIC_AUDIO = '{audio_folder}';", 1)
    elif VOICE_ON in text:
        text = strip_tts_chrome(text.replace(VOICE_ON, VOICE_OFF, 1))
        if 'id="tts-play"' in text or 'class="settings-row tts-settings"' in text:
            raise ValueError(f"{source.name} still shows read-aloud controls")
    if 'id="open-notebook"' in text and NO_NOTEBOOK_STYLE not in text:
        text = text.replace("</head>", NO_NOTEBOOK_STYLE + "</head>", 1)
        text = text.replace(" 학습 단어장과 별도로 표시합니다.", "", 1)
    if 'id="glossary-source"' in text and NO_SOURCE_STYLE not in text:
        text = text.replace("</head>", NO_SOURCE_STYLE + "</head>", 1)
    if 'rel="icon"' not in text:
        text = text.replace("</head>", FAVICON + "</head>", 1)
    # Chapter titles carry the private reader's name; on the public site it is Kotodana.
    text = re.sub(r"(<title>[^<]*?) · 学習リーダー</title>", r"\1 · ことだな</title>", text, count=1)
    text = english_ui(text, source.name)
    leaks = [marker for marker in PRIVATE_MARKERS if marker in text]
    if leaks:
        raise ValueError(f"{source.name} mentions private works: {leaks}")
    target = dest / source.name
    target.write_text(text, encoding="utf-8")
    return target


def publish(root: Path, dest: Path) -> list[Path]:
    dest.mkdir(parents=True, exist_ok=True)
    written = []
    for work_id in PUBLIC_WORKS:
        for stale in dest.glob(f"{work_id}-*reader.html"):
            stale.unlink()
        written += [publish_page(path, dest) for path in public_pages(root / "output", work_id)]
    (dest / "data").mkdir(exist_ok=True)
    shutil.copy2(root / "data" / "JMDICT-LICENSE.txt", dest / "data" / "JMDICT-LICENSE.txt")
    return written


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dest", type=Path, default=root / "site")
    args = parser.parse_args()
    for path in publish(root, args.dest):
        print(path.relative_to(args.dest.parent))


if __name__ == "__main__":
    main()
