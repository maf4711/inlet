from __future__ import annotations

import json
from pathlib import Path

from inlet.detect import detect_path
from inlet.parsers.chatgpt import parse_payload
from inlet.parsers.claude import parse_payload as parse_claude_payload
from inlet.parsers.grok_build import parse as parse_build
from inlet.timeutil import isoformat, parse_datetime
from inlet.writers.markdown import conversation_markdown


def test_detect_directory_layout(tmp_path: Path, fixtures: Path) -> None:
    root = tmp_path / "export"
    (root / "Takeout" / "My Activity" / "Gemini Apps").mkdir(parents=True)
    (root / "Takeout" / "My Activity" / "Gemini Apps" / "MyActivity.json").write_text(
        (fixtures / "gemini.json").read_text(), encoding="utf-8"
    )
    (root / "projects.json").write_text("[]", encoding="utf-8")
    (root / "memories.json").write_text("[]", encoding="utf-8")
    (root / "activity.html").write_text("<html>Gemini My Activity</html>", encoding="utf-8")
    hits = detect_path(root)
    providers = {hit.provider for hit in hits}
    assert "gemini" in providers
    assert "claude" in providers


def test_chatgpt_without_current_node() -> None:
    payload = [
        {
            "id": "x",
            "title": "No cursor",
            "create_time": 1,
            "mapping": {
                "a": {
                    "id": "a",
                    "parent": None,
                    "children": [],
                    "message": {
                        "id": "a",
                        "author": {"role": "user"},
                        "create_time": 1,
                        "content": {"parts": ["hello"]},
                    },
                }
            },
        }
    ]
    archive = parse_payload(payload, source="x")
    assert archive.conversations[0].messages[0].text == "hello"


def test_claude_list_forms() -> None:
    convs = parse_claude_payload(
        [
            {
                "uuid": "z",
                "name": "solo",
                "created_at": "2026-01-01T00:00:00Z",
                "chat_messages": [
                    {
                        "uuid": "1",
                        "sender": "human",
                        "text": "hi",
                        "created_at": "2026-01-01T00:00:00Z",
                    }
                ],
            }
        ],
        source="c",
    )
    assert convs.conversations
    mems = parse_claude_payload(
        [{"conversations_memory": "note", "project_memories": {"p": "pm"}}],
        source="m",
    )
    assert mems.memories
    users = parse_claude_payload([{"email_address": "a@b.c", "uuid": "u"}], source="u")
    assert users.account["email_address"] == "a@b.c"
    projs = parse_claude_payload(
        [{"uuid": "p", "name": "P", "prompt_template": "be brief", "docs": []}],
        source="p",
    )
    assert projs.projects[0].name == "P"


def test_grok_build_summary_file(tmp_path: Path) -> None:
    folder = tmp_path / "sid"
    folder.mkdir()
    (folder / "summary.json").write_text(
        json.dumps(
            {"info": {"id": "sid"}, "generated_title": "t", "created_at": "2026-01-01T00:00:00Z"}
        ),
        encoding="utf-8",
    )
    (folder / "chat_history.jsonl").write_text(
        json.dumps({"type": "user", "content": [{"type": "text", "text": "q"}]}) + "\n",
        encoding="utf-8",
    )
    assert parse_build(folder / "summary.json").conversations
    parent = parse_build(tmp_path)
    assert parent.conversations


def test_markdown_attachments_and_iso() -> None:
    from inlet.model import Attachment, Citation, Conversation, Message

    dt = parse_datetime("2026-01-01T00:00:00Z")
    assert isoformat(dt)
    conv = Conversation(
        id="1",
        provider="chatgpt",
        title="t",
        created_at=dt,
        updated_at=dt,
        messages=[
            Message(
                id="m",
                role="assistant",
                text="ans",
                created_at=dt,
                model="gpt",
                thinking="hmm",
                attachments=[Attachment(name="a.txt", text="body")],
                citations=[Citation(title="n", url="https://n")],
            )
        ],
    )
    md = conversation_markdown(conv)
    assert "attachment" in md and "https://n" in md


def test_named_files_and_time_objects(tmp_path: Path, fixtures: Path) -> None:
    import zipfile
    from datetime import UTC, datetime

    from inlet.parsers import load_json, parse_sources
    from inlet.parsers.gemini import parse as parse_gemini

    p = tmp_path / "conversations.json"
    p.write_text((fixtures / "chatgpt.json").read_text(), encoding="utf-8")
    assert detect_path(p)[0].provider == "chatgpt"
    z = tmp_path / "x.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("readme.txt", "hi")
    assert detect_path(z)[0].provider == "unknown"
    now = datetime.now(tz=UTC)
    assert parse_datetime(now) == now
    naive = datetime(2020, 1, 1)
    assert parse_datetime(naive).tzinfo is UTC
    assert isoformat(None) is None
    assert load_json(fixtures / "grok.json")["conversations"]
    merged = parse_sources([fixtures / "grok.json", fixtures / "perplexity.json"])
    assert {c.provider for c in merged.conversations} >= {"grok", "perplexity"}
    html = tmp_path / "g.html"
    html.write_text('<a href="https://gemini.google.com/app/c/zz">x</a>', encoding="utf-8")
    assert parse_gemini(html).sources


def test_zip_grok_and_extract_edges(tmp_path: Path, fixtures: Path) -> None:
    import zipfile

    from inlet.extract import as_list, first_line, gemini_conversation_id
    from inlet.parsers import parse_sources

    z = tmp_path / "g.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("ttl/x/prod-grok-backend.json", (fixtures / "grok.json").read_text())
    archive = parse_sources([z])
    assert archive.conversations
    assert as_list({"items": [1]}) == [1]
    assert first_line("one\ntwo") == "one"
    assert first_line("x" * 90).endswith("…")
    assert gemini_conversation_id("https://gemini.google.com/app/c/xyz") == "xyz"
    assert gemini_conversation_id(None) is None
