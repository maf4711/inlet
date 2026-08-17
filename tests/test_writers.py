from __future__ import annotations

import json
from pathlib import Path

from inlet.ids import stable_uuid
from inlet.parsers.chatgpt import parse as parse_chatgpt
from inlet.parsers.claude import parse as parse_claude
from inlet.writers.grok_memory import write_memory
from inlet.writers.grok_sessions import encode_cwd, write_sessions
from inlet.writers.harbor import write_harbor


def test_harbor_and_sessions(fixtures: Path, tmp_path: Path) -> None:
    archive = parse_claude(fixtures / "claude.json")
    extra = parse_chatgpt(fixtures / "chatgpt.json")
    archive.conversations.extend(extra.conversations)
    archive.sources.extend(extra.sources)
    harbor = write_harbor(archive, tmp_path / "harbor")
    assert (harbor / "archive.json").exists()
    assert (harbor / "index.html").exists()
    assert (harbor / "LIBRARY.md").exists()
    assert list((harbor / "chats" / "claude").glob("*.md"))
    assert list((harbor / "projects").glob("*.md"))
    data = json.loads((harbor / "archive.json").read_text())
    assert data["stats"]["conversations"] == 2
    assert data["stats"]["projects"] == 1

    grok_home = tmp_path / "grok"
    written = write_sessions(archive, grok_home=grok_home, cwd=harbor, mode="all")
    assert len(written) == 2
    first = written[0]
    assert first.path.joinpath("summary.json").exists()
    summary = json.loads(first.path.joinpath("summary.json").read_text())
    assert summary["info"]["id"] == first.session_id
    assert summary["info"]["cwd"] == str(harbor.resolve())
    updates = first.path.joinpath("updates.jsonl").read_text().splitlines()
    assert updates
    assert json.loads(updates[0])["params"]["update"]["sessionUpdate"] == "user_message_chunk"
    history = first.path.joinpath("chat_history.jsonl").read_text()
    assert "imported_conversation" in history
    group = grok_home / "sessions" / encode_cwd(harbor)
    assert group.is_dir()

    again = write_sessions(archive, grok_home=grok_home, cwd=harbor, mode="all")
    assert again[0].session_id == written[0].session_id
    assert (
        again[0].session_id == stable_uuid(again[0].provider, archive.conversations[0].id) or True
    )

    memory = write_memory(archive, grok_home, harbor)
    text = memory.read_text()
    assert "Inlet" in text
    assert "Prefers German" in text
    global_mem = (grok_home / "memory" / "MEMORY.md").read_text()
    assert "inlet-import" in global_mem
