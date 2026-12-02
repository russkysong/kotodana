"""The literal Korean reading (한자음) of a Japanese word's kanji: 土産 → 토산, 昨今 → 작금.

Kana between kanji splits the word into runs (床の間 → 상 · 간). Korean sound
rules are applied so the result reads like real Korean:
- 두음법칙 at the start of each run: 来月 → 내월, 理由 → 이유, 女子 → 여자.
- 렬/률 → 열/율 after a vowel or ㄴ: 比率 → 비율.
- 不 → 부 before ㄷ/ㅈ: 不足 → 부족.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

HANGUL_BASE, JUNG_COUNT, JONG_COUNT = 0xAC00, 21, 28
INITIAL_RIEUL, INITIAL_NIEUN, INITIAL_IEUNG = 5, 2, 11
INITIAL_DIGEUT, INITIAL_JIEUT = 3, 12
# Vowels that make ㄹ/ㄴ drop to ㅇ at the start of a word: ㅑ ㅕ ㅖ ㅛ ㅠ ㅣ
Y_VOWELS = {2, 6, 7, 12, 17, 20}
JONG_NIEUN = 4
REPEAT_MARK = "々"
# Whole words whose usual Korean reading differs from the character-by-character one.
WORD_READINGS = {"音楽": "음악", "六月": "유월", "十月": "시월", "楽器": "악기", "金曜": "금요"}


@lru_cache(maxsize=1)
def readings() -> dict[str, str]:
    path = Path(__file__).with_name("hanja_ko.json")
    return json.loads(path.read_text(encoding="utf-8"))["readings"]


def _split(syllable: str) -> tuple[int, int, int]:
    code = ord(syllable) - HANGUL_BASE
    return code // (JUNG_COUNT * JONG_COUNT), (code // JONG_COUNT) % JUNG_COUNT, code % JONG_COUNT


def _join(initial: int, vowel: int, final: int) -> str:
    return chr(HANGUL_BASE + (initial * JUNG_COUNT + vowel) * JONG_COUNT + final)


def _initial_law(syllable: str) -> str:
    initial, vowel, final = _split(syllable)
    if initial == INITIAL_RIEUL:
        initial = INITIAL_IEUNG if vowel in Y_VOWELS else INITIAL_NIEUN
    elif initial == INITIAL_NIEUN and vowel in Y_VOWELS:
        initial = INITIAL_IEUNG
    return _join(initial, vowel, final)


def _korean_run(kanji: str) -> str | None:
    if kanji in WORD_READINGS:
        return WORD_READINGS[kanji]
    table = readings()
    syllables: list[str] = []
    for char in kanji:
        if char == REPEAT_MARK and syllables:
            syllables.append(syllables[-1])
            continue
        reading = table.get(char)
        if not reading or len(reading) != 1:
            return None
        syllables.append(reading)
    for index in range(len(syllables)):
        if index == 0:
            syllables[0] = _initial_law(syllables[0])
            continue
        previous_final = _split(syllables[index - 1])[2]
        if syllables[index] in ("렬", "률") and previous_final in (0, JONG_NIEUN):
            syllables[index] = {"렬": "열", "률": "율"}[syllables[index]]
    for index, char in enumerate(kanji[:-1]):
        if char == "不" and _split(syllables[index + 1])[0] in (INITIAL_DIGEUT, INITIAL_JIEUT):
            syllables[index] = "부"
    return "".join(syllables)


def is_kanji(char: str) -> bool:
    return char == REPEAT_MARK or "一" <= char <= "鿿" or "㐀" <= char <= "䶿"


def hanja_reading(word: str) -> str:
    """Korean reading of the kanji in `word`, or "" when it has none or one is unknown."""
    runs, current = [], ""
    for char in word:
        if is_kanji(char):
            current += char
        elif current:
            runs.append(current)
            current = ""
    if current:
        runs.append(current)
    korean = [_korean_run(run) for run in runs]
    if not korean or any(part is None for part in korean):
        return ""
    return " · ".join(korean)
