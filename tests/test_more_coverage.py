from __future__ import annotations

import json
import zipfile
from pathlib import Path

from inlet.cli import main
from inlet.detect import detect_path
from inlet.extract import citations_from, extract_parts, normalize_role, stringify
from inlet.parsers.chatgpt import parse as parse_chatgpt
from inlet.parsers.gemini import parse_html_bytes
from inlet.parsers.gemini import parse_payload as parse_gemini_payload
from inlet.parsers.grok_build import parse as parse_grok_build
from inlet.parsers.perplexity import parse_payload as parse_pplx
from inlet.timeutil import parse_datetime
from inlet.writers.grok_sessions import write_sessions


def test_extract_helpers() -> None:
    assert stringify(None) == ""
    assert stringify(3) == "3"
    assert "a" in stringify(["a", "b"])
    assert "hello" in stringify({"text": "hello"})
    text, atts = extract_parts(
        ["hi", None, {"content_type": "image_asset_pointer", "asset_pointer": "x"}]
    )
    assert text == "hi"
    assert atts
    assert normalize_role("HUMAN") == "user"
    assert normalize_role({"role": "tool"}) == "tool"
    assert citations_from(["https://x.test"])[0].url == "https://x.test"
    assert parse_datetime("1713350400") is not None
    assert parse_datetime({"$numberLong": "1000"}) is not None


def test_gemini_variants_and_html() -> None:
    payload = [
        {
            "titleUrl": "https://gemini.google.com/app/abc",
            "time": "2026-01-01T00:00:00Z",
            "userInteractions": [
                {
                    "userInteraction": {
                        "request": '[{"text":"hello"}]',
                        "response": '[{"text":"world"}]',
                    }
                }
            ],
        }
    ]
    archive = parse_gemini_payload(payload, source="mem")
    assert archive.conversations[0].id == "abc"
    assert archive.conversations[0].messages[0].text
    html = b'<a href="https://gemini.google.com/app/c/zz">x</a>'
    html_archive = parse_html_bytes(html, source="h.html")
    assert html_archive.sources


def test_perplexity_steps() -> None:
    archive = parse_pplx(
        {
            "threads": [
                {
                    "slug": "s1",
                    "query": "What is Inlet?",
                    "steps": [
                        {"answer": "An importer.", "sources": [{"url": "https://x", "title": "x"}]}
                    ],
                }
            ]
        },
        source="p",
    )
    assert archive.conversations[0].messages[0].role == "user"
    assert "importer" in archive.conversations[0].messages[1].text.lower()


def test_grok_build_from_updates(tmp_path: Path) -> None:
    folder = tmp_path / "s"
    folder.mkdir()
    (folder / "summary.json").write_text(
        json.dumps(
            {
                "info": {"id": "u1"},
                "generated_title": "via updates",
                "created_at": "2026-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    lines = [
        json.dumps(
            {
                "params": {
                    "update": {
                        "sessionUpdate": "user_message_chunk",
                        "content": {"type": "text", "text": "hi"},
                        "_meta": {"eventId": "e1"},
                    }
                }
            }
        ),
        json.dumps(
            {
                "params": {
                    "update": {
                        "sessionUpdate": "agent_message_chunk",
                        "content": {"type": "text", "text": "yo"},
                        "_meta": {"eventId": "e2"},
                    }
                }
            }
        ),
    ]
    (folder / "updates.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    archive = parse_grok_build(folder)
    assert [m.text for m in archive.conversations[0].messages] == ["hi", "yo"]


def test_session_modes_and_trim(fixtures: Path, tmp_path: Path) -> None:
    archive = parse_chatgpt(fixtures / "chatgpt.json")
    written = write_sessions(archive, grok_home=tmp_path / "g", cwd=tmp_path / "c", mode="none")
    assert written == []
    written = write_sessions(
        archive, grok_home=tmp_path / "g2", cwd=tmp_path / "c2", mode="projects"
    )
    assert len(written) == 1
    huge = parse_chatgpt(fixtures / "chatgpt.json")
    huge.conversations[0].messages[0].text = "x" * 5000
    written = write_sessions(
        huge, grok_home=tmp_path / "g3", cwd=tmp_path / "c3", mode="all", max_chars=20
    )
    assert written


def test_detect_zip_variants(tmp_path: Path, fixtures: Path) -> None:
    z = tmp_path / "g.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr(
            "ttl/30d/export_data/u/prod-grok-backend.json", (fixtures / "grok.json").read_text()
        )
    assert detect_path(z)[0].provider == "grok"
    z2 = tmp_path / "m.zip"
    with zipfile.ZipFile(z2, "w") as zf:
        zf.writestr(
            "Takeout/My Activity/Gemini Apps/MyActivity.json",
            (fixtures / "gemini.json").read_text(),
        )
    assert detect_path(z2)[0].provider == "gemini"
    d = tmp_path / "empty"
    d.mkdir()
    assert detect_path(d) == []
    missing = detect_path(tmp_path / "nope.json")
    assert missing == []


def test_cli_empty_and_list_missing(tmp_path: Path) -> None:
    empty = tmp_path / "empty.json"
    empty.write_text("[]", encoding="utf-8")
    assert main(["import", str(empty), "--harbor", str(tmp_path / "h")]) == 1
    assert main(["list", "--harbor", str(tmp_path / "nope")]) == 1
    assert main(["serve", "--harbor", str(tmp_path / "nope"), "--no-open"]) == 1
    assert main(["preview", str(empty), "--json"]) == 0
