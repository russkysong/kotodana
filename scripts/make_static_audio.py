"""Record a book's read-aloud once, sentence by sentence, for the online site.

    python scripts/make_static_audio.py wagahai [--dest site/audio] [--speaker 13]

Needs the VOICEVOX engine running (http://127.0.0.1:50021). Uses the same
settings as the offline reader's single narrator (青山龍星 ノーマル): pauses,
intonation and no rising questions, so online and offline sound the same.

Writes <dest>/<page>/<sentence id>.m4a plus manifest.json ({id: sha1 of text}).
Already-recorded sentences whose text has not changed are skipped, so the
script can be stopped and run again.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

from bs4 import BeautifulSoup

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


def synthesize(text: str, speaker: int) -> bytes:
    query_url = f"{ENGINE}/audio_query?" + urllib.parse.urlencode({"text": text, "speaker": speaker})
    query = json.load(urllib.request.urlopen(urllib.request.Request(query_url, method="POST"), timeout=120))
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
    args = parser.parse_args()

    pages = sorted((root / "output").glob(f"{args.work}-[0-9]*-reader.html"))
    jobs = [(page, sentence_id, text) for page in pages for sentence_id, text in sentences(page)]
    total, done, started = len(jobs), 0, time.time()
    for page in pages:
        folder = args.dest / page.name.removesuffix("-reader.html")
        folder.mkdir(parents=True, exist_ok=True)
        manifest_path = folder / "manifest.json"
        manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
        for sentence_id, text in sentences(page):
            digest = hashlib.sha1(f"{args.speaker}|{text}".encode()).hexdigest()
            target = folder / f"{sentence_id}.m4a"
            if not (target.exists() and manifest.get(sentence_id) == digest):
                to_m4a(synthesize(text, args.speaker), target)
                manifest[sentence_id] = digest
                manifest_path.write_text(json.dumps(manifest, separators=(",", ":")))
            done += 1
            if done % 100 == 0 or done == total:
                elapsed = time.time() - started
                print(f"{done}/{total} sentences, {elapsed / 60:.0f} min", flush=True)
    print("done", file=sys.stderr)


if __name__ == "__main__":
    main()
