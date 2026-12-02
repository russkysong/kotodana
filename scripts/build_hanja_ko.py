"""Build scripts/hanja_ko.json: the Korean (한자음) reading of each kanji.

    python scripts/build_hanja_ko.py UNIHAN_READINGS UNIHAN_VARIANTS KANJIDIC2_XML

Order of preference for each character:
1. Unihan kHangul readings flagged "E" (the standard reading taught in Korean
   schools), e.g. 金 → 금 (not 김), 行 → 행 (not 항), 度 → 도.
2. The same for its traditional / semantic variant (Japanese 両 → 兩 → 량).
3. KANJIDIC2's first korean_h reading (covers Japanese forms: 円 → 원),
   then Unihan's first reading.
4. A few fixes where the Japanese form means a different character:
   欠 (= 缺) → 결, 芸 (= 藝) → 예, 楽 (= 樂) → 락.

Sources: Unihan (Unicode License v3) and KANJIDIC2 (EDRDG, CC BY-SA 4.0).
"""
from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

CHARACTER_FIXES = {"欠": "결", "芸": "예", "楽": "락"}
VARIANT_FIELDS = ("kTraditionalVariant", "kZVariant", "kSemanticVariant", "kSpecializedSemanticVariant")


def parse_codepoints(value: str) -> list[str]:
    return [chr(int(token.split("<")[0][2:], 16)) for token in value.split() if token.startswith("U+")]


def load_unihan_hangul(path: Path) -> dict[str, list[tuple[str, str]]]:
    readings: dict[str, list[tuple[str, str]]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "\tkHangul\t" not in line:
            continue
        codepoint, _, value = line.split("\t")
        char = chr(int(codepoint[2:], 16))
        readings[char] = [tuple(item.split(":", 1)) if ":" in item else (item, "") for item in value.split()]
    return readings


def load_variants(path: Path) -> dict[str, list[str]]:
    variants: dict[str, list[str]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        codepoint, field, value = line.split("\t")
        if field in VARIANT_FIELDS:
            variants.setdefault(chr(int(codepoint[2:], 16)), []).extend(parse_codepoints(value))
    return variants


def load_kanjidic_korean(path: Path) -> dict[str, list[str]]:
    korean: dict[str, list[str]] = {}
    for character in ET.parse(path).getroot().iter("character"):
        readings = [r.text for r in character.iter("reading") if r.get("r_type") == "korean_h" and r.text]
        if readings:
            korean[character.findtext("literal")] = readings
    return korean


def standard_reading(entries: list[tuple[str, str]]) -> str | None:
    for reading, flags in entries:
        if "E" in flags:
            return reading
    return None


def build_table(unihan: dict, variants: dict, kanjidic: dict) -> dict[str, str]:
    table: dict[str, str] = {}
    for char in sorted(set(unihan) | set(kanjidic)):
        reading = standard_reading(unihan.get(char, []))
        if reading is None:
            for variant in variants.get(char, []):
                if reading := standard_reading(unihan.get(variant, [])):
                    break
        if reading is None and kanjidic.get(char):
            reading = kanjidic[char][0]
        if reading is None and unihan.get(char):
            reading = unihan[char][0][0]
        reading = CHARACTER_FIXES.get(char, reading)
        if reading:
            table[char] = reading
    return table


def main() -> None:
    readings_path, variants_path, kanjidic_path = (Path(arg) for arg in sys.argv[1:4])
    table = build_table(
        load_unihan_hangul(readings_path), load_variants(variants_path), load_kanjidic_korean(kanjidic_path)
    )
    out = Path(__file__).with_name("hanja_ko.json")
    out.write_text(
        json.dumps({"sources": "Unihan (Unicode License v3); KANJIDIC2 (EDRDG, CC BY-SA 4.0)", "readings": table},
                   ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"{len(table)} kanji → {out}")


if __name__ == "__main__":
    main()
