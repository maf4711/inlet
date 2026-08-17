from __future__ import annotations

import json
from pathlib import Path

from inlet.parsers.grok_build import parse


def test_grok_build_session(tmp_path: Path) -> None:
    folder = tmp_path / "sess"
    folder.mkdir()
    (folder / "summary.json").write_text(
        json.dumps(
            {
                "info": {"id": "sid-1", "cwd": "/tmp"},
                "generated_title": "Hello there",
                "created_at": "2026-08-01T00:00:00Z",
                "updated_at": "2026-08-01T00:01:00Z",
                "current_model_id": "grok-4.6",
            }
        ),
        encoding="utf-8",
    )
    (folder / "chat_history.jsonl").write_text(
        "\n".join(
            [
                json.dumps({"type": "system", "content": "ignored"}),
                json.dumps(
                    {
                        "type": "user",
                        "content": [{"type": "text", "text": "<user_query>\nping\n</user_query>"}],
                    }
                ),
                json.dumps({"type": "assistant", "content": "pong"}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    archive = parse(folder)
    assert archive.conversations[0].title == "Hello there"
    assert [m.text for m in archive.conversations[0].messages] == ["ping", "pong"]
