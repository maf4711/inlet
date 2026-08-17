from __future__ import annotations

from pathlib import Path


def render_index() -> str:
    return (Path(__file__).with_name("app.html")).read_text(encoding="utf-8")
