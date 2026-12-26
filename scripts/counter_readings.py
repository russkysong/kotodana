"""Read a number and its counter together: 四本 よんほん, 三本 さんぼん, 十本 じっぽん.

The analyzer reads each part on its own, so the sound changes between them, and the
numbers that change for one counter (四時 よじ, 九月 くがつ), have to be put back.
"""
from __future__ import annotations

import re
from dataclasses import replace

from glossary_models import LearningSpan

NUMERALS = "一二三四五六七八九十拾百千万何"
NUMBER = re.compile(f"[{NUMERALS}]+")

# Counter reading -> how it changes after a number ending in that numeral.
_P = "一六八十拾百"
_COUNTERS: dict[str, tuple[str, dict[str, str]]] = {}


def _add(surfaces: str, base: str, closing: str, changed: dict[str, str]) -> None:
    """closing: numerals that end in っ before this counter; changed: {counter reading: numerals before it}."""
    after = {numeral: reading for reading, numerals in changed.items() for numeral in numerals}
    for surface in surfaces.split():
        _COUNTERS[f"{surface}␟{base}"] = (closing, after)


_add("本", "ほん", _P, {"ぽん": _P, "ぼん": "三千万何"})
_add("本引き", "ほんびき", _P, {"ぽんびき": _P, "ぼんびき": "三千万何"})
_add("匹 疋", "ひき", _P, {"ぴき": _P, "びき": "三千万何"})
_add("杯", "はい", _P, {"ぱい": _P, "ばい": "三千万何"})
_add("分", "ふん", _P, {"ぷん": _P + "三四何"})
_add("分間", "ふんかん", _P, {"ぷんかん": _P + "三四何"})
_add("返 遍 辺", "へん", _P, {"ぺん": _P, "べん": "三千万何"})
_add("返目 遍目", "へんめ", _P, {"ぺんめ": _P, "べんめ": "三千万何"})
_add("歩", "ほ", _P, {"ぽ": _P + "三何"})
_add("羽", "わ", "六八十", {"ぱ": "六八十", "ば": "三千万何"})
_add("階", "かい", _P, {"がい": "三何"})
_add("軒 間", "けん", _P, {"げん": "三何"})
for _surfaces, _base in (
    ("個", "こ"), ("回", "かい"), ("斤", "きん"), ("巻", "かん"), ("脚", "きゃく"), ("局", "きょく"),
    ("句", "く"), ("校", "こう"), ("株", "かぶ"), ("ヶ月 カ月 か月 ヵ月", "かげつ"),
    ("ヶ所 カ所 か所 箇所", "かしょ"), ("ヶ条 カ条", "かじょう"), ("ヶ年 カ年 ヵ年", "かねん"),
):
    _add(_surfaces, _base, _P, {})
for _surfaces, _base in (
    ("寸", "すん"), ("尺", "しゃく"), ("銭", "せん"), ("歳", "さい"), ("世", "せい"), ("世紀", "せいき"),
    ("冊", "さつ"), ("升", "しょう"), ("艘", "そう"), ("隻", "せき"), ("通", "つう"), ("滴", "てき"),
    ("点", "てん"), ("丁 挺 梃 町", "ちょう"), ("週間", "しゅうかん"), ("種", "しゅ"),
):
    _add(_surfaces, _base, "一八十拾", {})
_add("足", "そく", "一八十拾", {"ぞく": "三何"})

# よじ, くがつ: the counters for which 四, 七 and 九 keep their short reading.
_SHORT_NUMBERS = {
    **dict.fromkeys(("円", "人", "年", "年生", "年間", "畳", "畳敷"), {"四": "よ"}),
    **dict.fromkeys(("時", "時半", "時間"), {"四": "よ", "七": "しち", "九": "く"}),
    "月": {"四": "し", "七": "しち", "九": "く"},
}
_NUMERAL_READINGS = {"四": ("よん", "し"), "七": ("なな", "しち"), "九": ("きゅう", "く")}
_COUNTER_READINGS = {"円": "えん", "人": "にん", "年": "ねん", "時": "じ", "月": "がつ", "畳": "じょう"}
_CLOSED = {"いち": "いっ", "ろく": "ろっ", "はち": "はっ", "じゅう": "じっ", "ひゃく": "ひゃっ",
           "びゃく": "びゃっ", "ぴゃく": "ぴゃっ"}
_SINO = {"三": "さん", "四": "し", "五": "ご", "六": "ろく", "七": "しち", "八": "はち"}
_NATIVE = {"ひと": "いち", "ふた": "に", "みっ": "さん"}
_INSIDE = (
    ("さんひゃく", "さんびゃく"), ("ろくひゃく", "ろっぴゃく"), ("はちひゃく", "はっぴゃく"),
    ("さんせん", "さんぜん"), ("はちせん", "はっせん"), ("いちせん", "いっせん"),
)
_RANGES = (("三四", "さんよん", "さんし"), ("四五", "よんご", "しご"),
           ("六七", "ろくなな", "ろくしち"), ("七八", "ななはち", "しちはち"))
# 二、三日 にさんにち counts as one number; 三日 alone is みっか.
_DAY_RANGES = ("二三", "三四", "四五", "五六", "六七", "七八")
_NEXT = {"三": "四", "四": "五", "六": "七", "七": "八"}


def _swap_end(reading: str, old: str, new: str) -> str:
    return reading[:-len(old)] + new if reading.endswith(old) else reading


def _base_reading(surface: str, reading: str) -> str | None:
    """The counter's plain reading: ぽん, ぼん and ほん are all 本␟ほん."""
    for key, (_, after) in _COUNTERS.items():
        counter, base = key.split("␟")
        if counter == surface and (reading == base or reading in after.values()):
            return base
    return None


def _number_reading(surface: str, reading: str) -> str:
    for old, new in _INSIDE:
        reading = reading.replace(old, new)
    for numerals, old, new in _RANGES:
        if numerals in surface:
            reading = reading.replace(old, new)
    return reading


def apply_counter_readings(text: str, spans: list[LearningSpan]) -> list[LearningSpan]:
    """Correct the readings shown over numbers and counters. The meaning is still looked up as before."""
    result = sorted(spans, key=lambda span: span.start)
    numbers = [bool(NUMBER.fullmatch(span.surface)) for span in result]

    def touches(left: int, right: int) -> bool:
        return 0 <= left and right < len(result) and result[left].end == result[right].start

    def show(index: int, reading: str) -> None:
        result[index] = replace(result[index], reading=reading)

    for index, span in enumerate(result):
        if not numbers[index]:
            continue
        show(index, _number_reading(span.surface, span.reading))
        last = span.surface[-1]
        # 十 + 四 + 五, 四、五日: a range, whose 四 and 七 are し and しち.
        following = text[span.end:].removeprefix("、")[:1]
        before = text[:span.start].removesuffix("、")[-1:]
        in_range = len(span.surface) == 1 and (
            (_NEXT.get(last) == following and last in "四七") or (before == "六" and last == "七")
        )
        if in_range:
            show(index, _SINO[last])
        if not touches(index, index + 1) or numbers[index + 1]:
            continue
        counter = result[index + 1]
        if counter.surface == "日" and span.surface == "十":
            show(index, "とお")
            continue
        range_of_days = (before + span.surface)[-2:]
        if counter.surface == "日" and (range_of_days in _DAY_RANGES or range_of_days == "両三"):
            if len(span.surface) == 1:
                show(index, _SINO[last])
            result[index + 1] = replace(counter, reading="にち", lemma_reading="にち")
            continue
        short = _SHORT_NUMBERS.get(counter.surface, {}).get(last)
        if short and counter.reading.startswith(_COUNTER_READINGS[counter.surface[0]]) and "三四" not in span.surface:
            for reading in _NUMERAL_READINGS[last]:
                show(index, _swap_end(result[index].reading, reading, short))
        base = _base_reading(counter.surface, counter.reading)
        if base is None:
            continue
        closing, after = _COUNTERS[f"{counter.surface}␟{base}"]
        reading = result[index].reading
        reading = _NATIVE.get(reading, reading)
        changed = after.get(last, base)
        if last in closing:
            for plain, closed in _CLOSED.items():
                if reading.endswith(plain):
                    reading = _swap_end(reading, plain, closed)
                    break
        show(index, reading)
        show(index + 1, changed)
    return result
