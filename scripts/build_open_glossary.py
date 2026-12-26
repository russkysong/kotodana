"""Fill empty word cards from Japanese Wiktionary, with JMdict as backup.

Daijirin is a sense-count check only. Its definition text is never written.

    python scripts/build_open_glossary.py

Reads site/*.html, output/dict-cache/jawiktionary.jsonl.gz, and
output/dict-cache/JMdict_e.gz. Writes data/glossary_open_ko.json,
output/sense-gaps.tsv, and patches the card credit into the reader pages.
"""
from __future__ import annotations

import gzip
import html
import json
import re
import subprocess
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from glossary_store import known_word_key, pos_label_ko  # noqa: E402

CACHE = ROOT / "output" / "dict-cache"
WIKI_GZ = CACHE / "jawiktionary.jsonl.gz"
JMDICT_GZ = CACHE / "JMdict_e.gz"
KO_CACHE = CACHE / "ko-cache.json"
OUT_JSON = ROOT / "data" / "glossary_open_ko.json"
GAPS = ROOT / "output" / "sense-gaps.tsv"
OPEN_SOURCES = frozenset({"ja-wiktionary", "jmdict"})

# Mixed grammar the store tests keep blank on purpose.
SKIP_LEMMAS = frozenset({"よう", "もの"})
# Short Korean for the senses the books actually use. The wording follows
# the Japanese Wiktionary gloss; the bulk of the file is translated below.
HAND = {
    known_word_key("御", "ご"): ["한자어 앞에 붙어 높임말을 만드는 말", "상대의 행위 앞에서 자신을 낮추는 말"],
    known_word_key("御", "お"): ["높임말이나 공대말을 만드는 말"],
    known_word_key("細君", "さいくん"): ["남의 아내", "남 앞에서 자기 아내를 낮추어 부르는 말"],
    known_word_key("シャツ", "しゃつ"): ["셔츠", "윗도리에 입는 서양식 속옷"],
    known_word_key("生徒", "せいと"): ["중학생·고등학생"],
    known_word_key("教師", "きょうし"): ["가르치는 일을 직업으로 하는 사람"],
    known_word_key("書斎", "しょさい"): ["주로 책을 읽고 글을 쓰는 방"],
    known_word_key("障子", "しょうじ"): ["장지", "빛을 들이는 살창"],
    known_word_key("下宿", "げしゅく"): ["하숙", "일정 기간 방을 빌려 숙식하는 집"],
}
HINT = re.compile(r"^（([^）]{1,24})）")
SPAN_RE = re.compile(
    r"<span\b([^>]*class=\"[^\"]*(?:study-word|reference-word)[^\"]*\"[^>]*)>",
    re.S,
)
ATTR_RE = re.compile(r"""([\w:-]+)=(?:"([^"]*)"|'([^']*)')""")
WIKI_KIND = {
    "noun": "noun", "name": "noun", "num": "noun", "pron": "pron",
    "verb": "verb", "adj": "adj", "adv": "adv", "adverb": "adv",
    "prefix": "prefix", "suffix": "suffix", "conj": "conj",
    "intj": "intj", "det": "det", "particle": "particle",
    "character": "character",
}
CREDIT_CSS = """    .glossary-credit {
      margin: .15rem 0 0;
      font-size: .8rem;
    }
    .glossary-credit a { color: inherit; }
"""
CREDIT_P = '    <p id="glossary-credit" class="glossary-credit" hidden></p>\n'
CREDIT_FN = """      const showOpenGlossaryCredit = (word) => {
        const credit = document.getElementById('glossary-credit');
        if (!credit) return;
        credit.replaceChildren();
        const source = word.dataset.source || '';
        let label = '';
        let href = '';
        if (source === 'ja-wiktionary') {
          label = 'Wiktionary';
          const sourceId = word.dataset.sourceId || '';
          href = sourceId.startsWith('http')
            ? sourceId
            : `https://ja.wiktionary.org/wiki/${encodeURIComponent(word.dataset.lemma || '')}`;
        } else if (source === 'jmdict' || source === 'jmdict-codex') {
          label = 'JMdict (EDRDG)';
          href = 'https://www.edrdg.org/jmdict/j_jmdict.html';
        }
        if (!label) {
          credit.hidden = true;
          return;
        }
        const link = document.createElement('a');
        link.href = href;
        link.target = '_blank';
        link.rel = 'noreferrer';
        link.textContent = label;
        credit.hidden = false;
        credit.append(link);
      };

"""
SOURCE_ASSIGN = """        document.getElementById('glossary-source').textContent = word.dataset.sourceId
          ? `${word.dataset.source} · ${word.dataset.sourceId}`
          : word.dataset.source;
"""


def hira(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "")
    return "".join(
        chr(ord(ch) - 0x60) if "ァ" <= ch <= "ヶ" else ch
        for ch in value
    )


def wanted_kind(pos: str) -> str:
    if "접두" in pos or "接頭" in pos:
        return "prefix"
    if "접미" in pos or "接尾" in pos:
        return "suffix"
    if "동사" in pos or "動詞" in pos:
        return "verb"
    if "형용" in pos or "形容" in pos:
        return "adj"
    if "부사" in pos or "副詞" in pos:
        return "adv"
    if "대명" in pos or "代名" in pos:
        return "pron"
    if "접속" in pos or "接続" in pos:
        return "conj"
    if "감탄" in pos or "感嘆" in pos or "感動" in pos:
        return "intj"
    if "관형" in pos or "連体" in pos:
        return "det"
    if any(token in pos for token in ("명사", "名詞", "지명", "인명", "등장")):
        return "noun"
    return ""


def load_words() -> dict[str, dict]:
    words: dict[str, dict] = {}
    for path in sorted((ROOT / "site").glob("*.html")):
        if path.name in {"index.html", "404.html"}:
            continue
        text = path.read_text(encoding="utf-8")
        for match in SPAN_RE.finditer(text):
            attrs = {}
            for attr in ATTR_RE.finditer(match.group(1)):
                attrs[attr.group(1)] = html.unescape(
                    attr.group(2) if attr.group(2) is not None else attr.group(3)
                )
            key = attrs.get("data-key") or ""
            lemma = attrs.get("data-lemma") or ""
            if not key or not lemma or "※" in lemma:
                continue
            meanings = attrs.get("data-meanings-ko", "[]")
            # Cards this script filled before count as empty, so a rerun
            # rebuilds them instead of dropping them.
            empty = meanings in {"[]", "", "null"} or attrs.get("data-source") in OPEN_SOURCES
            window = re.sub(r"<[^>]+>", "", text[max(0, match.start() - 280): match.end() + 280])
            window = re.sub(r"\s+", "", window)
            rec = words.setdefault(key, {
                "lemma": lemma,
                "reading": key.split("\u241f", 1)[-1],
                "pos": attrs.get("data-pos") or "",
                "category": attrs.get("data-category") or "",
                "empty": True,
                "n": 0,
                "samples": [],
            })
            rec["n"] += 1
            if not empty:
                rec["empty"] = False
            elif len(rec["samples"]) < 3 and window not in rec["samples"]:
                rec["samples"].append(window)
    return words


def load_jmdict(lemmas: set[str], readings: set[str]) -> tuple[dict, dict]:
    by_keb: dict[str, list] = defaultdict(list)
    by_reb: dict[str, list] = defaultdict(list)
    seq = ""
    kebs: list[str] = []
    rebs: list[str] = []
    senses: list[dict] = []
    cur: dict | None = None
    common = False

    def finish() -> None:
        nonlocal common
        if not (set(kebs) & lemmas or set(rebs) & readings):
            return
        rec = {
            "seq": seq,
            "keb": list(kebs),
            "reb": list(rebs),
            "senses": list(senses),
            "common": common,
        }
        for keb in kebs:
            by_keb[keb].append(rec)
        for reb in rebs:
            by_reb[reb].append(rec)

    with gzip.open(JMDICT_GZ, "rb") as handle:
        for event, elem in ET.iterparse(handle, events=("start", "end")):
            tag = elem.tag
            if event == "start" and tag == "entry":
                seq, kebs, rebs, senses, common = "", [], [], [], False
                cur = None
            elif event == "end" and tag == "ent_seq":
                seq = (elem.text or "").strip()
            elif event == "end" and tag == "keb":
                kebs.append((elem.text or "").strip())
            elif event == "end" and tag == "reb":
                rebs.append(hira((elem.text or "").strip()))
            elif event == "end" and tag in {"ke_pri", "re_pri"}:
                if (elem.text or "")[:4] in {"ichi", "news", "spec", "gai1"}:
                    common = True
            elif event == "start" and tag == "sense":
                cur = {"pos": [], "gloss": [], "stagk": [], "stagr": []}
            elif event == "end" and tag == "pos" and cur is not None:
                cur["pos"].append((elem.text or "").strip())
            elif event == "end" and tag == "gloss" and cur is not None:
                lang = elem.attrib.get("{http://www.w3.org/XML/1998/namespace}lang", "eng")
                if lang == "eng" and (elem.text or "").strip():
                    cur["gloss"].append(elem.text.strip())
            elif event == "end" and tag == "stagk" and cur is not None:
                cur["stagk"].append((elem.text or "").strip())
            elif event == "end" and tag == "stagr" and cur is not None:
                cur["stagr"].append(hira((elem.text or "").strip()))
            elif event == "end" and tag == "sense":
                if cur and cur["gloss"]:
                    senses.append(cur)
                cur = None
            elif event == "end" and tag == "entry":
                finish()
                elem.clear()
    return by_keb, by_reb


def load_wiki(need: set[str]) -> dict[str, list[dict]]:
    wiki: dict[str, list[dict]] = defaultdict(list)
    word_re = re.compile(r'"word": "((?:\\.|[^"\\])*)"')
    with gzip.open(WIKI_GZ, "rt", encoding="utf-8") as handle:
        for line in handle:
            if '"lang_code": "ja"' not in line:
                continue
            found = word_re.search(line)
            if not found:
                continue
            word = json.loads(f'"{found.group(1)}"')
            if word not in need:
                continue
            obj = json.loads(line)
            if obj.get("lang_code") != "ja":
                continue
            glosses = []
            for sense in obj.get("senses") or []:
                texts = [g.strip() for g in (sense.get("glosses") or []) if g and g.strip()]
                if texts:
                    glosses.append(texts[0])
            if glosses:
                wiki[word].append({"pos": obj.get("pos") or "", "glosses": glosses})
    return wiki


def jm_hits(by_keb, by_reb, lemma: str, reading: str) -> list[dict]:
    hits = []
    seen: set[int] = set()
    for rec in by_keb.get(lemma, []):
        if reading and rec["reb"] and reading not in rec["reb"]:
            continue
        if id(rec) not in seen:
            hits.append(rec)
            seen.add(id(rec))
    if not hits:
        for rec in by_reb.get(reading, []):
            if lemma in rec["keb"] or hira(lemma) == reading or not rec["keb"]:
                if id(rec) not in seen:
                    hits.append(rec)
                    seen.add(id(rec))
    hits.sort(key=lambda rec: (not rec["common"], len(rec["senses"])))
    return hits


def kind_entries(entries: list[dict], kind: str) -> list[dict]:
    usable = [entry for entry in entries if entry["pos"] != "character"]
    if not kind:
        return usable or entries
    matched = [entry for entry in usable if WIKI_KIND.get(entry["pos"], entry["pos"]) == kind]
    if matched:
        return matched
    if kind == "adv":
        nominal = [entry for entry in usable if entry["pos"] == "noun"]
        if nominal:
            return nominal
    plain = [entry for entry in usable if entry["pos"] != "name"]
    return plain or usable


def reading_hints(gloss: str) -> list[str] | None:
    match = HINT.match(gloss.strip())
    if not match:
        return None
    return [hira(part.strip()) for part in re.split(r"[、,，]", match.group(1)) if part.strip()]


def glosses_for_reading(entries: list[dict], reading: str) -> list[str]:
    glosses = [gloss for entry in entries for gloss in entry["glosses"]]
    hinted = [(reading_hints(gloss), gloss) for gloss in glosses]
    if not any(hints for hints, _ in hinted):
        return glosses
    return [gloss for hints, gloss in hinted if hints and reading in hints]


def blocked(gloss: str, sentence: str) -> bool:
    if "漢字表記" in gloss:
        return True
    if "参照" in gloss and len(gloss) < 40:
        return True
    if "俗称" in gloss and "鼻" not in sentence and "俗" not in sentence:
        return True
    return False


def first_sentence(gloss: str) -> str:
    gloss = gloss.strip()
    if "。" in gloss:
        return gloss.split("。", 1)[0] + "。"
    return gloss


def choose_wiki_glosses(glosses: list[str], sentence: str, lemma: str) -> list[str]:
    kept = [gloss for gloss in glosses if not blocked(gloss, sentence)]
    if not kept:
        kept = [
            gloss for gloss in glosses
            if "参照" not in gloss and "漢字表記" not in gloss and "俗称" not in gloss
        ]
    def score(gloss: str) -> int:
        words = [word for word in re.findall(r"[一-龯]{2,}", gloss) if word != lemma]
        return sum(1 for word in words if word in sentence)

    ordered = sorted(enumerate(kept), key=lambda item: (-score(item[1]), item[0]))
    chosen = []
    for _, gloss in ordered:
        if len(chosen) == 2:
            break
        chosen.append(first_sentence(gloss))
    return chosen


def jm_pos_ok(pos_list: list[str], kind: str) -> bool:
    blob = " ".join(pos_list).lower()
    table = {
        "noun": ("noun",),
        "verb": ("verb",),
        "adj": ("adjective", "adjectival"),
        "adv": ("adverb",),
        "prefix": ("prefix", "noun"),
        "suffix": ("suffix",),
        "pron": ("pronoun",),
        "conj": ("conjunction",),
        "intj": ("interjection",),
        "det": ("pre-noun", "adnominal"),
    }
    return any(token in blob for token in table.get(kind, ()))


def choose(word: dict, wiki, by_keb, by_reb) -> dict | None:
    lemma, reading = word["lemma"], word["reading"]
    kind = wanted_kind(word["pos"])
    sentence = "".join(word["samples"])
    hits = jm_hits(by_keb, by_reb, lemma, reading)
    headword = None
    glosses: list[str] = []
    if lemma in wiki:
        glosses = glosses_for_reading(kind_entries(wiki[lemma], kind), reading)
        if glosses:
            headword = lemma
    if not glosses:
        for rec in hits:
            for keb in rec["keb"]:
                if keb not in wiki:
                    continue
                glosses = glosses_for_reading(kind_entries(wiki[keb], kind), reading)
                if glosses:
                    headword = keb
                    break
            if headword:
                break
    if glosses and headword:
        chosen = choose_wiki_glosses(glosses, sentence, lemma)
        if chosen:
            return {
                "source": "ja-wiktionary",
                "source_id": "https://ja.wiktionary.org/wiki/" + quote(headword, safe=""),
                "lang": "ja",
                "texts": chosen,
                "open_senses": len(glosses),
                "gap_glosses": glosses,
            }
    if not hits:
        return None
    entry = hits[0]
    senses = []
    for sense in entry["senses"]:
        if sense["stagk"] and lemma not in sense["stagk"]:
            continue
        if sense["stagr"] and reading not in sense["stagr"]:
            continue
        if kind and sense["pos"] and not jm_pos_ok(sense["pos"], kind):
            continue
        senses.append(sense["gloss"])
    if not senses:
        senses = [sense["gloss"] for sense in entry["senses"]]
    texts = ["; ".join(gloss[:3]) for gloss in senses[:2] if gloss]
    if not texts:
        return None
    return {
        "source": "jmdict",
        "source_id": entry["seq"],
        "lang": "en",
        "texts": texts,
        "open_senses": len(senses),
        "gap_glosses": [gloss[0] for gloss in senses if gloss],
    }


def compile_tool(source: Path, binary: Path, library: bool = False) -> Path:
    if binary.exists() and binary.stat().st_mtime >= source.stat().st_mtime:
        return binary
    binary.parent.mkdir(parents=True, exist_ok=True)
    command = ["swiftc", "-O", "-o", str(binary), str(source)]
    if library:
        command.insert(1, "-parse-as-library")
    subprocess.check_call(command)
    return binary


def translate(jobs: list[tuple[str, str]]) -> dict[tuple[str, str], str]:
    cache: dict[str, str] = {}
    if KO_CACHE.is_file():
        cache = json.loads(KO_CACHE.read_text(encoding="utf-8"))
    missing = [(lang, text) for lang, text in jobs if f"{lang}\n{text}" not in cache]
    if not missing:
        return {pair: cache[f"{pair[0]}\n{pair[1]}"] for pair in jobs if f"{pair[0]}\n{pair[1]}" in cache}
    binary = compile_tool(
        ROOT / "tools" / "translate_gloss.swift",
        CACHE / "translate_gloss",
        library=True,
    )
    payload = "".join(
        json.dumps({"id": str(index), "lang": lang, "text": text}, ensure_ascii=False) + "\n"
        for index, (lang, text) in enumerate(missing)
    )
    result = subprocess.run(
        [str(binary)],
        input=payload,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr[-2000:])
    by_id = {str(index): pair for index, pair in enumerate(missing)}
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        pair = by_id.get(row.get("id", ""))
        if pair and row.get("ko"):
            cache[f"{pair[0]}\n{pair[1]}"] = row["ko"]
    KO_CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return {pair: cache[f"{pair[0]}\n{pair[1]}"] for pair in jobs if f"{pair[0]}\n{pair[1]}" in cache}


def _is_general_sense(meaning: str) -> bool:
    """A plain meaning, not a grammar note (…을 나타냄), a template (~로) or a labelled special use."""
    return not (
        any(mark in meaning for mark in ("나타냄", "문어", "겠니", "～", "~로"))
        or meaning == "않니"
        or meaning.startswith(("~", "(", "（"))
    )


def polish(text: str) -> list[str]:
    text = text.strip().strip("。.").strip()
    text = text.replace("서양풍", "서양식").replace("지칭하는 말", "가리키는 말")
    text = text.replace("받는 자", "받는 사람").replace("하는 자", "하는 사람").replace("인 자", "인 사람")
    parts = re.split(r"\s*[;；/]\s*", text) if ";" in text or "；" in text else [text]
    meanings = []
    for part in parts:
        part = part.strip().strip("。.").strip()
        if part and any("가" <= ch <= "힣" for ch in part) and part not in meanings:
            meanings.append(part)
    general = [meaning for meaning in meanings if _is_general_sense(meaning)]
    return general or meanings


def gap_reason(glosses: list[str], category: str, open_senses: int, daijirin_senses: int) -> str:
    """Why this card may be missing the sense the book uses, or "" when it looks complete."""
    if category != "study" or daijirin_senses < open_senses + 2:
        return ""
    if glosses and all(re.search(r"姓|人名|地名|苗字|家名", gloss) for gloss in glosses):
        return "name-only"
    if glosses and all(re.search(r"古語|廃語|死語", gloss) for gloss in glosses):
        return "archaic-only"
    return "fewer-senses"


def daijirin_counts(lemmas: list[str]) -> dict[str, int]:
    binary = compile_tool(ROOT / "tools" / "daijirin_check.swift", ROOT / "tools" / "daijirin_check")
    result = subprocess.run(
        [str(binary), "--senses"],
        input="".join(lemma + "\n" for lemma in lemmas),
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr[-2000:])
    counts = {}
    for line in result.stdout.splitlines():
        count, _, lemma = line.partition("\t")
        if count.isdigit() and lemma:
            counts[lemma] = int(count)
    return counts


def set_attr(tag: str, name: str, value: str) -> str:
    rendered = f'{name}="{html.escape(value, quote=True)}"'
    pattern = re.compile(rf"""\b{re.escape(name)}=(?:"[^"]*"|'[^']*')""")
    if pattern.search(tag):
        return pattern.sub(rendered, tag, count=1)
    return tag[:-1] + " " + rendered + ">"


def patch_credit(text: str) -> str:
    if 'id="glossary-card"' not in text:
        return text
    if ".glossary-credit a { color: inherit; }" not in text:
        text = text.replace(
            "    .dictionary-credit a { color: inherit; }\n",
            "    .dictionary-credit a { color: inherit; }\n" + CREDIT_CSS,
            1,
        )
    if 'id="glossary-credit"' not in text:
        text = text.replace(
            '    <p id="glossary-source" class="glossary-meta"></p>\n',
            '    <p id="glossary-source" class="glossary-meta"></p>\n' + CREDIT_P,
            1,
        )
    if "showOpenGlossaryCredit" not in text:
        text = text.replace("      const openGlossary = (word) => {\n", CREDIT_FN + "      const openGlossary = (word) => {\n", 1)
        text = text.replace(SOURCE_ASSIGN, SOURCE_ASSIGN + "        showOpenGlossaryCredit(word);\n", 1)
    return text


def patch_pages(entries: dict[str, dict]) -> int:
    updated = 0
    pages = [
        ROOT / "examples" / "reader-template.html",
        *sorted((ROOT / "site").glob("*.html")),
        *sorted((ROOT / "output").glob("*.html")),
    ]
    for path in pages:
        text = path.read_text(encoding="utf-8")
        original = text

        def replace(match: re.Match) -> str:
            tag = match.group(0)
            attrs = {}
            for attr in ATTR_RE.finditer(match.group(1)):
                attrs[attr.group(1)] = html.unescape(
                    attr.group(2) if attr.group(2) is not None else attr.group(3)
                )
            key = attrs.get("data-key") or ""
            record = entries.get(key)
            if record is None:
                return tag
            ours = attrs.get("data-source") in {"ja-wiktionary", "jmdict"}
            empty = attrs.get("data-meanings-ko", "[]") in {"[]", "", "null"}
            if not ours and not (empty and attrs.get("data-status") == "lookup"):
                return tag
            tag = set_attr(tag, "data-meanings-ko", json.dumps(record["meanings_ko"], ensure_ascii=False, separators=(",", ":")))
            tag = set_attr(tag, "data-status", "auto")
            tag = set_attr(tag, "data-source", record["source"])
            tag = set_attr(tag, "data-source-id", record["source_id"] or "")
            return tag

        if 'class="study-word"' in text or 'class="reference-word"' in text:
            text = SPAN_RE.sub(replace, text)
        text = patch_credit(text)
        if text != original:
            path.write_text(text, encoding="utf-8")
            updated += 1
    return updated


def main() -> None:
    words = load_words()
    buckets = {"wiktionary": 0, "jmdict": 0, "neither": 0}
    lemmas = {word["lemma"] for word in words.values()}
    readings = {word["reading"] for word in words.values()}
    print(f"tappable {len(words)}", flush=True)
    by_keb, by_reb = load_jmdict(lemmas, readings)
    need = set(lemmas)
    for recs in by_keb.values():
        for rec in recs:
            need.update(rec["keb"])
    wiki = load_wiki(need)
    print(f"jmdict keb {len(by_keb)} wiki {len(wiki)}", flush=True)
    chosen: dict[str, dict] = {}
    for key, word in words.items():
        hits = jm_hits(by_keb, by_reb, word["lemma"], word["reading"])
        wiki_hit = word["lemma"] in wiki or any(
            keb in wiki for rec in hits for keb in rec["keb"]
        )
        if wiki_hit:
            buckets["wiktionary"] += 1
        elif hits:
            buckets["jmdict"] += 1
        else:
            buckets["neither"] += 1
        if not word["empty"]:
            continue
        if word["lemma"] in SKIP_LEMMAS and word["reading"] == word["lemma"]:
            continue
        pick = choose(word, wiki, by_keb, by_reb)
        if pick is not None:
            chosen[key] = {**pick, "word": word}
    print(
        f"coverage wiktionary {buckets['wiktionary']} jmdict-only {buckets['jmdict']} neither {buckets['neither']}",
        flush=True,
    )
    print(f"empty cards to fill {len(chosen)}", flush=True)
    jobs = []
    seen_jobs = set()
    for pick in chosen.values():
        if known_word_key(pick["word"]["lemma"], pick["word"]["reading"]) in HAND:
            continue
        for text in pick["texts"]:
            pair = (pick["lang"], text)
            if pair not in seen_jobs:
                seen_jobs.add(pair)
                jobs.append(pair)
    print(f"translate {len(jobs)}", flush=True)
    translated = translate(jobs) if jobs else {}
    entries = {}
    gap_rows = []
    lemmas_for_check = sorted({pick["word"]["lemma"] for pick in chosen.values()})
    print(f"daijirin counts {len(lemmas_for_check)}", flush=True)
    counts = daijirin_counts(lemmas_for_check)
    for key, pick in chosen.items():
        word = pick["word"]
        identity = known_word_key(word["lemma"], word["reading"])
        if identity in HAND:
            meanings = list(HAND[identity])
        else:
            meanings = []
            for text in pick["texts"]:
                meanings.extend(polish(translated.get((pick["lang"], text), "")))
            deduped = []
            for meaning in meanings:
                if meaning not in deduped:
                    deduped.append(meaning)
            meanings = deduped[:3]
        if not meanings:
            continue
        entries[key] = {
            "lemma": word["lemma"],
            "reading": word["reading"],
            "pos_ko": pos_label_ko(word["pos"]),
            "meanings_ko": meanings,
            "status": "auto",
            "source": pick["source"],
            "source_id": pick["source_id"],
        }
        reason = gap_reason(
            pick["gap_glosses"],
            word["category"],
            pick["open_senses"],
            counts.get(word["lemma"], 0),
        )
        if reason:
            gap_rows.append((
                word["lemma"],
                word["reading"],
                pick["source"],
                str(pick["open_senses"]),
                str(counts.get(word["lemma"], 0)),
                reason,
            ))
    payload = {
        "license": "CC BY-SA 4.0",
        "sources": [
            {
                "name": "Japanese Wiktionary",
                "url": "https://ja.wiktionary.org/",
                "license": "CC BY-SA 4.0",
                "extract": "https://kaikki.org/jawiktionary/raw-wiktextract-data.jsonl.gz",
            },
            {
                "name": "JMdict",
                "url": "https://www.edrdg.org/jmdict/j_jmdict.html",
                "license": "CC BY-SA 4.0",
                "credit": "Electronic Dictionary Research and Development Group",
            },
        ],
        "entries": dict(sorted(entries.items())),
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    gap_lines = ["lemma\treading\topen_source\topen_senses\tdaijirin_senses\treason"]
    gap_lines.extend("\t".join(row) for row in sorted(gap_rows))
    GAPS.write_text("\n".join(gap_lines) + "\n", encoding="utf-8")
    patched = patch_pages(entries)
    print(f"entries {len(entries)} gaps {len(gap_rows)} pages {patched}", flush=True)


if __name__ == "__main__":
    main()
