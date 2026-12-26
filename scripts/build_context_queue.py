from __future__ import annotations

import argparse
import json
from pathlib import Path

from glossary_context import build_queue, default_queue_path, load_reader_html


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path)
    arguments = parser.parse_args()
    jlpt = json.loads((arguments.root / "data" / "common_words_ko.json").read_text(encoding="utf-8"))
    jlpt_entries = jlpt.get("entries") if isinstance(jlpt, dict) else None
    queue = build_queue(load_reader_html(arguments.root), jlpt_entries)
    output_path = arguments.output or default_queue_path(arguments.root)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(queue, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    sample_count = sum(len(item["samples"]) for item in queue)
    print(
        json.dumps(
            {
                "identities": len(queue),
                "samples": sample_count,
                "output": str(output_path),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
