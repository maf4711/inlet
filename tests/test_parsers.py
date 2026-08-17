from __future__ import annotations

import json
import zipfile
from pathlib import Path

from inlet.detect import detect_path
from inlet.parsers import parse_sources
from inlet.parsers.chatgpt import parse as parse_chatgpt
from inlet.parsers.claude import parse as parse_claude
from inlet.parsers.gemini import parse as parse_gemini
from inlet.parsers.grok import parse as parse_grok
from inlet.parsers.perplexity import parse as parse_perplexity


def test_detect_each_fixture(fixtures: Path) -> None:
    expected = {
        "chatgpt.json": "chatgpt",
        "claude.json": "claude",
        "gemini.json": "gemini",
        "grok.json": "grok",
        "perplexity.json": "perplexity",
    }
    for name, provider in expected.items():
        hits = detect_path(fixtures / name)
        assert hits, name
        assert hits[0].provider == provider


def test_chatgpt_walks_mapping(fixtures: Path) -> None:
    archive = parse_chatgpt(fixtures / "chatgpt.json")
    assert len(archive.conversations) == 1
    conv = archive.conversations[0]
    assert conv.title == "Plan a weekend in Cologne"
    assert conv.project_id == "proj-travel"
    assert [m.role for m in conv.messages] == ["user", "assistant", "user"]
    assert "cathedral" in conv.messages[1].text
    assert conv.messages[2].attachments


def test_claude_projects_and_memory(fixtures: Path) -> None:
    archive = parse_claude(fixtures / "claude.json")
    assert archive.conversations[0].project_id == "p-1"
    assert archive.conversations[0].messages[1].thinking == "Keep it simple."
    assert archive.projects[0].name == "Inlet"
    assert archive.projects[0].docs[0].text
    assert any("German" in note.text for note in archive.memories)
    archive.link_projects()
    assert archive.conversations[0].project_name == "Inlet"


def test_gemini_groups_activity(fixtures: Path) -> None:
    archive = parse_gemini(fixtures / "gemini.json")
    assert len(archive.conversations) == 1
    conv = archive.conversations[0]
    assert conv.id == "gem-1"
    assert len(conv.messages) == 4
    assert conv.messages[0].role == "user"
    assert "Thunderbolt" in conv.messages[1].text


def test_grok_unwraps_pairs(fixtures: Path) -> None:
    archive = parse_grok(fixtures / "grok.json")
    conv = archive.conversations[0]
    assert conv.starred
    assert conv.messages[0].role == "user"
    assert conv.messages[1].citations
    assert archive.projects[0].name == "House Radio"


def test_perplexity_sources(fixtures: Path) -> None:
    archive = parse_perplexity(fixtures / "perplexity.json")
    conv = archive.conversations[0]
    assert conv.project_name == "rides"
    assert conv.messages[1].citations[0].url == "https://www.komoot.com"


def test_zip_chatgpt(fixtures: Path, tmp_path: Path) -> None:
    zpath = tmp_path / "openai.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.write(fixtures / "chatgpt.json", arcname="conversations.json")
    hits = detect_path(zpath)
    assert hits[0].provider == "chatgpt"
    archive = parse_sources([zpath])
    assert archive.conversations[0].id == "conv-cologne"


def test_zip_claude(tmp_path: Path, fixtures: Path) -> None:
    payload = json.loads((fixtures / "claude.json").read_text())
    zpath = tmp_path / "claude.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("conversations.json", json.dumps(payload["conversations"]))
        zf.writestr("projects.json", json.dumps(payload["projects"]))
        zf.writestr("memories.json", json.dumps(payload["memories"]))
    hits = detect_path(zpath)
    assert hits[0].provider == "claude"
    archive = parse_sources([zpath])
    assert archive.projects
    assert archive.memories
    assert archive.conversations
