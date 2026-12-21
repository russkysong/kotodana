from __future__ import annotations

import argparse
import json
from pathlib import Path

from glossary_context import default_queue_path, default_reviews_path, review_queue


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--queue", type=Path)
    parser.add_argument("--output", type=Path)
    arguments = parser.parse_args()
    queue_path = arguments.queue or default_queue_path(arguments.root)
    queue = json.loads(queue_path.read_text(encoding="utf-8"))
    reviews = review_queue(queue)
    output_path = arguments.output or default_reviews_path(arguments.root)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(reviews, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    changed = sum(
        1
        for item, review in zip(queue, reviews)
        if review["lemma_meanings"] != item["candidates"] or review["overrides"]
    )
    print(
        json.dumps(
            {
                "reviews": len(reviews),
                "changed": changed,
                "output": str(output_path),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
