"""Recognise pure vocal sounds (cries, laughs, groans), which carry no meaning to look up."""
from __future__ import annotations

import re

from japanese_analyzer import katakana_to_hiragana

SMALL_VOWELS = str.maketrans("ぁぃぅぇぉゎ", "あいうえおわ")
VOWEL_ROWS = {
    "あ": "あかさたなはまやらわがざだばぱゃ",
    "い": "いきしちにひみりぎじぢびぴ",
    "う": "うくすつぬふむゆるぐずづぶぷゅゔ",
    "え": "えけせてねへめれげぜでべぺ",
    "お": "おこそとのほもよろごぞどぼぽょを",
}
LONG_VOWEL = re.compile("|".join(
    [f"(?<=[{row}]){vowel}+" for vowel, row in VOWEL_ROWS.items()] + ["(?<=ほ)う+"]
))
REPEATED_UNIT = re.compile(r"(.+?)\1+")
SCREAM = re.compile(r"([あいうえおん])\1{3,}")
LAUGH = re.compile(r"([はひふへほく])っ?\1っ?\1")

SOUND_CORES = frozenset(
    "あ う え お は ひ ふ へ ほ く ぐ ぬ む わ ん な を "
    "うわ うお うぐ うへ うひ うひゃ うほ うふ うむ うおほん おほん えへん ごほ ごほん げほ "
    "あは あはん えへ おほ おわ わは がは いひ むふ ふほ ふは きゃ ぎゃ ひゃ ぎゃは ひゃは "
    "ぐは ぐわ ぐお ぐあ ぐぎゃ ぬお ぬわ むぐ くお ふむ ふん ふあ げ け ち し ぷ ぐえ ほわ こほん うん あん その "
    "ぎゃお ぴぎゃ あちゃ てへ でへ とほ んと えと あら おや あれ あの いや はい えい".split()
)
SOUND_SURFACES = frozenset(
    "おっと おおっと おぉっと ほうほう ほほう ほうっ ああん あわわ わーい わあい かかか かっかっかっ えーん ちぇ ちぇっ うぇっ".split()
)
# These cores are also everyday words (ほお is 頬, くう is 空), so they need an interjection
# label or a clipped or drawn-out spelling such as クッ or ほー.
NOT_SOUNDS = frozenset({"ぐー"})
INTERJECTION_ONLY = frozenset({"ほ", "く", "な", "し", "ち", "け", "げ", "えい", "えと", "んと", "あん"})
# Sudachi reads these groans as verbs (うう as 植う, ぬおっ as 縫う).
VERB_LOOKALIKES = frozenset({"う", "ぐ", "ぬお", "ぬわ"})


def sound_core(surface: str) -> str:
    core = katakana_to_hiragana(surface).translate(SMALL_VOWELS)
    core = re.sub(r"[っー～〜・]", "", core)
    core = LONG_VOWEL.sub("", core)
    return REPEATED_UNIT.sub(r"\1", core)


def is_vocal_sound(surface: str, major_pos: str, following: str = "") -> bool:
    kana = katakana_to_hiragana(surface)
    hiragana = kana.translate(SMALL_VOWELS)
    if not re.fullmatch(r"[ぁ-ゖー～〜・]+", hiragana):
        return False
    # ハッと and ムッと are mimetic adverbs with a meaning of their own.
    if hiragana.endswith("っ") and following.startswith("と"):
        return False
    # グウの音 is an idiom, グー is the rock in rock-paper-scissors.
    if hiragana in NOT_SOUNDS or following.startswith("の"):
        return False
    if SCREAM.search(hiragana) or LAUGH.search(hiragana):
        return True
    if kana in SOUND_SURFACES and major_pos != "動詞":
        return True
    core = sound_core(surface)
    if core not in SOUND_CORES:
        return False
    if major_pos == "動詞":
        # それをおおっている is 覆う, not a cry.
        if following.startswith(("て", "た")):
            return False
        return core in VERB_LOOKALIKES or (core == "お" and len(hiragana) > 2)
    return (
        core not in INTERJECTION_ONLY
        or major_pos == "感動詞"
        or kana.endswith(("っ", "ー"))
    )
