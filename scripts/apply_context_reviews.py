from __future__ import annotations

import argparse
import json
from pathlib import Path

from glossary_context import apply_reviews, default_context_path, default_reviews_path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--reviews", type=Path)
    parser.add_argument("--output", type=Path)
    arguments = parser.parse_args()
    jlpt = json.loads(
        (arguments.root / "data" / "common_words_ko.json").read_text(encoding="utf-8")
    )
    reviews_path = arguments.reviews or default_reviews_path(arguments.root)
    reviews = json.loads(reviews_path.read_text(encoding="utf-8"))
    payload = apply_reviews(jlpt, reviews)
    output_path = arguments.output or default_context_path(arguments.root)
    # Words the books on disk don't use keep their reviewed senses for other texts.
    if output_path.is_file():
        kept = json.loads(output_path.read_text(encoding="utf-8"))
        for section in ("entries", "occurrence_overrides"):
            payload[section] = {**kept.get(section, {}), **payload[section]}
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "entries": len(payload["entries"]),
                "occurrence_overrides": len(payload["occurrence_overrides"]),
                "output": str(output_path),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
