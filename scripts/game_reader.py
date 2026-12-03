"""Write a built book page, and list the names that stay out of its notebook."""
from __future__ import annotations

from pathlib import Path

from character_names import load_character_names


def hidden_surfaces_for_work(work_id: str, path: Path | None = None) -> list[str]:
    names_path = path or Path(__file__).with_name("character_names.json")
    return list(load_character_names(names_path, work_id))


def write_game_html(root: Path, output_file: str, html_text: str) -> Path:
    output_dir = root / "output"
    output_dir.mkdir(exist_ok=True)
    output_path = output_dir / output_file
    output_path.write_text(html_text, encoding="utf-8")
    return output_path
