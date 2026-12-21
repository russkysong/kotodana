from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class JapaneseToken:
    surface: str
    lemma: str
    normalized: str
    reading: str
    pos: tuple[str, ...]
    start: int
    end: int
    lemma_reading: str = ""


@dataclass(frozen=True)
class LearningSpan:
    surface: str
    lemma: str
    reading: str
    pos: tuple[str, ...]
    start: int
    end: int
    phrase_key: str | None = None
    lemma_reading: str = ""
    normalized: str = ""


@dataclass(frozen=True)
class GlossaryEntry:
    lemma: str
    reading: str
    pos_ko: str
    meanings_ko: tuple[str, ...]
    status: Literal["verified", "auto", "lookup", "jlpt"]
    source: str
    source_id: str | None
    jlpt_level: str | None = None
    # The usual spelling of a word written in katakana for effect (エンリョ → 遠慮).
    kana_spelling_of: str | None = None

    def __post_init__(self):
        if self.status not in {"verified", "auto", "lookup", "jlpt"}:
            raise ValueError(f"{self.lemma}: unknown glossary status {self.status!r}")
        if self.status != "lookup" and not self.meanings_ko:
            raise ValueError(f"{self.lemma}: Korean meanings required")
        if self.status == "lookup" and self.meanings_ko:
            raise ValueError(f"{self.lemma}: lookup cannot claim meanings")
