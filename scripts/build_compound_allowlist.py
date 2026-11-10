from __future__ import annotations

import argparse
import gzip
import json
from collections import defaultdict
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from lxml import etree


DEMONSTRATIVE_PREFIXES = ("その", "あの", "この", "どの")
COMPLETE_YOU_SUFFIXES = ("ように", "ようだ", "ような", "ようで")
DENIED_SURFACES = frozenset({"選挙管理", "選挙管理委員会"})


def should_keep_compound(surface: str) -> bool:
    if surface in DENIED_SURFACES:
        return False
    if surface.startswith(DEMONSTRATIVE_PREFIXES):
        return False
    if surface.endswith("よう") and not surface.endswith(COMPLETE_YOU_SUFFIXES):
        return False
    return True


def build_allowlist(
    joins: list[Mapping[str, Any]],
    readings_by_keb: Mapping[str, frozenset[str]] | None = None,
) -> dict[str, dict[str, Any]]:
    allowlist: dict[str, dict[str, Any]] = {}
    for join in joins:
        if join.get("family") != "jmdict_compound":
            continue
        surface = str(join.get("surface") or "")
        if not surface or not should_keep_compound(surface):
            continue
        if readings_by_keb is not None:
            attested = readings_by_keb.get(surface, frozenset())
            if len(attested) != 1:
                continue
            reading = next(iter(attested))
        else:
            reading = str(join.get("reading") or "")
        if not _is_kana_reading(reading):
            continue
        allowlist[surface] = {
            "lemma": surface,
            "reading": reading,
            "lemma_reading": reading,
            "jmdict_seq": join.get("jmdict_seq"),
        }
    return allowlist


def load_keb_readings(path: Path) -> dict[str, frozenset[str]]:
    collected: dict[str, set[str]] = defaultdict(set)
    for entry in _iter_jmdict_entries(path):
        kebs = [
            (element.findtext("keb") or "").strip()
            for element in entry.findall("k_ele")
        ]
        kebs = [keb for keb in kebs if keb]
        for reading_element in entry.findall("r_ele"):
            reading = _to_hiragana((reading_element.findtext("reb") or "").strip())
            if not reading:
                continue
            restricted = [
                (element.text or "").strip()
                for element in reading_element.findall("re_restr")
            ]
            targets = [keb for keb in restricted if keb] or kebs
            for keb in targets:
                collected[keb].add(reading)
        entry.clear()
        while entry.getprevious() is not None:
            del entry.getparent()[0]
    return {keb: frozenset(readings) for keb, readings in collected.items()}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jmdict", type=Path)
    arguments = parser.parse_args()
    payload = json.loads(arguments.audit.read_text(encoding="utf-8"))
    readings_by_keb = (
        load_keb_readings(arguments.jmdict) if arguments.jmdict else None
    )
    allowlist = build_allowlist(payload.get("joins", []), readings_by_keb)
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(
        json.dumps(allowlist, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _is_kana_reading(value: str) -> bool:
    return bool(value) and all(
        "ぁ" <= character <= "ゖ"
        or "ァ" <= character <= "ヶ"
        or character in {"ー", "・"}
        for character in value
    )


def _to_hiragana(value: str) -> str:
    return "".join(
        chr(ord(character) - 0x60)
        if "ァ" <= character <= "ヶ"
        else character
        for character in value
    )


def _iter_jmdict_entries(path: Path) -> Iterator[etree._Element]:
    opener = gzip.open if "".join(path.suffixes).endswith(".gz") else open
    with opener(path, "rb") as stream:
        context = etree.iterparse(
            stream,
            events=("end",),
            tag="entry",
            load_dtd=True,
            no_network=True,
            resolve_entities=True,
            huge_tree=True,
        )
        for _, entry in context:
            yield entry


if __name__ == "__main__":
    main()
