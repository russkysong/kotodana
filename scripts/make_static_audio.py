"""Record a book's read-aloud once, sentence by sentence, for the online site.

    python scripts/make_static_audio.py wagahai [--dest site/audio] [--speaker 13]

Needs the VOICEVOX engine running (http://127.0.0.1:50021). Uses the same
settings as the offline reader's single narrator (青山龍星 ノーマル): pauses,
intonation and no rising questions, so online and offline sound the same.

A word the engine reads differently from the page is respelled in kana first
(see spoken_text.py), so the voice says the furigana.

Writes <dest>/<page>/<sentence id>.m4a plus manifest.json ({id: sha1 of what
was read out}). Sentences already recorded that way are skipped, so the script
can be stopped and run again. --only FILE records just the sentences listed in
it, one "wagahai-01:L94" per line. --count records nothing and prints how many
clips are out of date.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString, Tag

from spoken_text import Part, spoken_text

ENGINE = "http://127.0.0.1:50021"
SENTENCE_END = ("。", "？", "！")


def sentences(page: Path) -> list[tuple[str, str]]:
    """(sentence id, text) exactly as the reader's speakableText() sees it."""
    soup = BeautifulSoup(page.read_text(encoding="utf-8"), "html.parser")
    found = []
    for span in soup.select("#novel-body .tts-sentence"):
        for reading in span.select("rt, rp"):
            reading.decompose()
        text = span.get_text()
        if text.strip():
            found.append((span["id"], text))
    return found


def sentence_parts(page: Path) -> dict[str, list[Part]]:
    """Each sentence of sentences() as pieces of text, with the reading of every word."""
    soup = BeautifulSoup(page.read_text(encoding="utf-8"), "html.parser")

    def pieces(node: Tag) -> list[Part]:
        found: list[Part] = []
        for child in node.children:
            if isinstance(child, NavigableString):
                found.append((str(child), None))
            elif child.get("data-reading"):
                found.append((child.get_text(), child["data-reading"]))
            else:
                found.extend(pieces(child))
        return found

    result = {}
    for span in soup.select("#novel-body .tts-sentence"):
        for reading in span.select("rt, rp"):
            reading.decompose()
        if span.get_text().strip():
            result[span["id"]] = pieces(span)
    return result


def audio_query(text: str, speaker: int) -> dict:
    url = f"{ENGINE}/audio_query?" + urllib.parse.urlencode({"text": text, "speaker": speaker})
    return json.load(urllib.request.urlopen(urllib.request.Request(url, method="POST"), timeout=120))


def voice_kana(text: str, speaker: int) -> str:
    try:
        query = audio_query(text, speaker)
    except urllib.error.HTTPError:
        return ""  # The engine fails on some respellings of the long letters; that one is then not used.
    return "".join(mora["text"] for phrase in query["accent_phrases"] for mora in phrase["moras"])


def synthesize(text: str, speaker: int) -> bytes:
    query = audio_query(text, speaker)
    query["speedScale"] = 1.0
    query["prePhonemeLength"] = 0.04
    query["postPhonemeLength"] = 0.16 if text.strip().endswith(SENTENCE_END) else 0.07
    query["intonationScale"] = 0.86
    query["pauseLengthScale"] = 1.18
    request = urllib.request.Request(
        f"{ENGINE}/synthesis?speaker={speaker}&enable_interrogative_upspeak=false",
        data=json.dumps(query).encode(),
        headers={"Content-Type": "application/json"},
    )
    return urllib.request.urlopen(request, timeout=300).read()


def to_m4a(wav: bytes, target: Path) -> None:
    with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
        tmp.write(wav)
        tmp.flush()
        subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", "-b", "48000", tmp.name, str(target)], check=True)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument("work")
    parser.add_argument("--dest", type=Path, default=root / "site" / "audio")
    parser.add_argument("--speaker", type=int, default=13)
    parser.add_argument("--only", type=Path)
    parser.add_argument("--count", action="store_true")
    args = parser.parse_args()
    only = set(args.only.read_text().split()) if args.only else None

    pages = sorted((root / "output").glob(f"{args.work}-[0-9]*-reader.html"))
    jobs = [
        (page.name.removesuffix("-reader.html"), sentence_id, parts)
        for page in pages
        for sentence_id, parts in sentence_parts(page).items()
    ]
    if only is not None:
        jobs = [job for job in jobs if f"{job[0]}:{job[1]}" in only]
        if len(jobs) != len(only):
            parser.error(f"--only lists {len(only)} sentences, {len(jobs)} of them are in the book")
    recorded, started = 0, time.time()
    for done, (name, sentence_id, parts) in enumerate(jobs, 1):
        text, unmatched = spoken_text(parts, lambda text: voice_kana(text, args.speaker))
        digest = hashlib.sha1(f"{args.speaker}|{text}".encode()).hexdigest()
        folder = args.dest / name
        manifest_path = folder / "manifest.json"
        manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
        target = folder / f"{sentence_id}.m4a"
        if not (target.exists() and manifest.get(sentence_id) == digest):
            recorded += 1
            if not args.count:
                folder.mkdir(parents=True, exist_ok=True)
                to_m4a(synthesize(text, args.speaker), target)
                manifest[sentence_id] = digest
                manifest_path.write_text(json.dumps(manifest, separators=(",", ":")))
                if unmatched:
                    print(f"{name}:{sentence_id} still differs: {[parts[i] for i in unmatched]}", flush=True)
        if done % 100 == 0 or done == len(jobs):
            print(f"{done}/{len(jobs)} sentences, {(time.time() - started) / 60:.0f} min", flush=True)
    print(f"{recorded} clips {'out of date' if args.count else 'recorded'}", file=sys.stderr)


if __name__ == "__main__":
    main()
