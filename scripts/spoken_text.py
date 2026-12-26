"""Make the read-aloud say the reading printed on the page.

The voice engine picks its own reading for each word, so 一日 on the page can be
いちにち while the voice says ついたち. A word it reads differently is respelled in
kana before recording. Every other word keeps its kanji, because the engine takes
its pitch and rhythm from them.
"""
from __future__ import annotations

import difflib
import re
from collections.abc import Callable, Sequence

# One piece of a sentence as (text, reading); the reading is None between words.
Part = tuple[str, str | None]

KANA = re.compile(r"[ぁ-ゖー]")
# The voice reads these out (○○ is まる, Ｃ is しい), but the page gives them no reading.
SAID_WITHOUT_KANA = re.compile(r"[○Ａ-Ｚａ-ｚA-Za-z0-9０-９]")
O_ROW = "おこそとのほもよろごぞどぼぽょぉ"
E_ROW = "えけせてねへめれげぜでべぺぇ"
VOWELS = {
    **dict.fromkeys("あかさたなはまやらわがざだばぱゃゎぁ", "あ"),
    **dict.fromkeys("いきしちにひみりぎじびぴぃ", "い"),
    **dict.fromkeys("うくすつぬふむゆるぐずぶぷゅぅ", "う"),
    **dict.fromkeys(E_ROW, "え"),
    **dict.fromkeys(O_ROW, "お"),
}
# Different spellings of one sound; the particles は and へ are said わ and え.
SAME_SOUND = str.maketrans("づぢをはへ", "ずじおわえ")


# The voice has no V: ヴァイオリン is said バイオリン.
V_AS_B = {"ゔぁ": "ば", "ゔぃ": "び", "ゔ": "ぶ", "ゔぇ": "べ", "ゔぉ": "ぼ"}


def hiragana(text: str) -> str:
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in text)


def katakana(text: str) -> str:
    return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in text)


def reading_fits(word: str, reading: str) -> bool:
    """False when the reading ends in a different kana than the word does (馳け出し, かけだす)."""
    last = hiragana(word[-1:])
    return not KANA.match(last) or last == "ー" or hiragana(reading).endswith(last)


def _sounds(parts: Sequence[Part]) -> tuple[str, list[int], str]:
    """The kana of the parts spelled by sound, the part each belongs to, and the kana as written."""
    kept = [
        (kana, index)
        for index, (text, reading) in enumerate(parts)
        for kana in re.sub("ゔ[ぁぃぇぉ]?", lambda v: V_AS_B[v.group()], hiragana(text if reading is None else reading))
        if KANA.match(kana)
    ]
    out: list[str] = []
    for kana, _ in kept:
        kana = kana.translate(SAME_SOUND)
        before = out[-1] if out else ""
        if kana == "ー":
            kana = VOWELS.get(before, before)
        elif kana == "う" and before and before in O_ROW:
            kana = "お"
        elif kana == "い" and before and before in E_ROW:
            kana = "え"
        out.append(kana)
    # じっぷん and じゅっぷん are both said for 十分.
    sounds, owners, written = [], [], []
    for position, kana in enumerate(out):
        if kana == "ゅ" and out[position - 1 : position + 2] == ["じ", "ゅ", "っ"]:
            continue
        sounds.append(kana)
        owners.append(kept[position][1])
        written.append(kept[position][0])
    return "".join(sounds), owners, "".join(written)


def misread_words(parts: Sequence[Part], voice: str) -> list[int]:
    """Indexes of the words whose reading is not what the voice says."""
    page, owners, page_kana = _sounds(parts)
    said, _, said_kana = _sounds([(voice, None)])
    wrong: set[int] = set()
    for tag, start, end, voice_start, _ in difflib.SequenceMatcher(None, page, said, False).get_opcodes():
        if tag == "insert":
            # An extra sound inside a word is that word's; between two words it can be either's.
            around = owners[max(0, start - 1) : start + 1]
            between = parts[around[0] if start else 0 : around[-1] + 1 if start < len(owners) else None] if around else ()
            if not any(reading is None and SAID_WITHOUT_KANA.search(text) for text, reading in between):
                wrong.update(around)
        elif tag != "equal":
            wrong.update(owners[start:end])
        else:
            for offset in range(end - start):
                at = start + offset
                # Only the last kana of a word can be the particle: 或は ends in わ, 母 is never はわ.
                inside = owners[at : at + 1] == owners[at + 1 : at + 2]
                if inside and page_kana[at] in "はへ" and said_kana[voice_start + offset] in "わえ":
                    wrong.add(owners[at])
    return sorted(index for index in wrong if parts[index][1] is not None)


def spoken_text(parts: Sequence[Part], voice_kana: Callable[[str], str]) -> tuple[str, list[int]]:
    """The text to record, and the words the voice still reads differently.

    ``voice_kana`` returns the engine's kana for a text.
    """
    spelled = [text for text, _ in parts]
    wrong = misread_words(parts, voice_kana("".join(spelled)))
    for index in list(wrong):
        # 五六歳: ごろく歳 still goes wrong (ごろくとし), ごろくさい does not. So the word
        # is tried alone first, then together with the words that touch it, then with all
        # the words nearby: in 昔し羅馬に the voice adds a し that shows up at 羅馬.
        nearby = [i for i in range(max(0, index - 4), min(len(parts), index + 4)) if parts[i][1] and reading_fits(*parts[i])]
        groups = [(index,), (index, index + 1), (index - 1, index), (index - 1, index, index + 1)]
        groups += [(i, index) for i in nearby if i < index - 1] + [nearby]
        for group in groups:
            if index not in wrong:
                break
            if not all(0 <= i < len(parts) and parts[i][1] and reading_fits(*parts[i]) for i in group):
                continue
            for script in (hiragana, katakana):
                attempt = list(spelled)
                for i in group:
                    attempt[i] = script(parts[i][1])
                if attempt == spelled:
                    continue
                left = misread_words(parts, voice_kana("".join(attempt)))
                if len(left) < len(wrong):
                    spelled, wrong = attempt, left
                    break
    return "".join(spelled), wrong
