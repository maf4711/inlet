from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from inlet.extract import stringify
from inlet.model import Archive, Conversation, Message
from inlet.timeutil import parse_datetime


def parse(path: Path) -> Archive:
    archive = Archive(sources=[str(path)])
    if path.is_file() and path.name == "summary.json":
        session = path.parent
        item = _session(session)
        if item:
            archive.conversations.append(item)
        return archive
    if path.is_dir() and (path / "summary.json").exists():
        item = _session(path)
        if item:
            archive.conversations.append(item)
        return archive
    if path.is_dir():
        for summary in path.rglob("summary.json"):
            item = _session(summary.parent)
            if item:
                archive.conversations.append(item)
    return archive


def _session(folder: Path) -> Conversation | None:
    try:
        summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    info = summary.get("info") if isinstance(summary.get("info"), dict) else {}
    sid = str(info.get("id") or folder.name)
    title = str(summary.get("generated_title") or summary.get("session_summary") or sid)
    messages = _from_chat_history(folder / "chat_history.jsonl")
    if not messages:
        messages = _from_updates(folder / "updates.jsonl")
    if not messages:
        return None
    return Conversation(
        id=sid,
        provider="grok-build",
        title=title,
        created_at=parse_datetime(summary.get("created_at")),
        updated_at=parse_datetime(summary.get("updated_at") or summary.get("last_active_at")),
        messages=messages,
        model=str(summary.get("current_model_id") or "") or None,
        source_path=str(folder),
        metadata={"cwd": info.get("cwd"), "agent_name": summary.get("agent_name")},
    )


def _from_chat_history(path: Path) -> list[Message]:
    if not path.exists():
        return []
    messages: list[Message] = []
    for index, line in enumerate(path.read_text(encoding="utf-8").splitlines()):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind = str(raw.get("type") or "")
        if kind not in {"user", "assistant"}:
            continue
        text = _content_text(raw.get("content"))
        if kind == "user":
            text = _unwrap_user_query(text)
        if not text.strip():
            continue
        messages.append(Message(id=str(index), role=kind, text=text))  # type: ignore[arg-type]
    return messages


def _from_updates(path: Path) -> list[Message]:
    if not path.exists():
        return []
    buckets: dict[str, list[str]] = {}
    order: list[str] = []
    roles: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError:
            continue
        update = (raw.get("params") or {}).get("update") or {}
        kind = update.get("sessionUpdate")
        if kind not in {"user_message_chunk", "agent_message_chunk"}:
            continue
        content = update.get("content") or {}
        text = content.get("text") if isinstance(content, dict) else ""
        if not text:
            continue
        event = ((raw.get("params") or {}).get("update") or {}).get("_meta") or {}
        key = str(event.get("eventId") or raw.get("_meta", {}).get("eventId") or len(order))
        if key not in buckets:
            buckets[key] = []
            order.append(key)
            roles[key] = "user" if kind == "user_message_chunk" else "assistant"
        buckets[key].append(str(text))
    messages = []
    for key in order:
        text = "".join(buckets[key]).strip()
        if text:
            messages.append(Message(id=key, role=roles[key], text=text))  # type: ignore[arg-type]
    return messages


def _content_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                parts.append(str(item.get("text") or ""))
            else:
                parts.append(stringify(item))
        return "\n".join(part for part in parts if part)
    if isinstance(content, dict):
        return stringify(content.get("text") or content)
    return stringify(content)


def _unwrap_user_query(text: str) -> str:
    start = text.find("<user_query>")
    end = text.find("</user_query>")
    if start != -1 and end != -1 and end > start:
        return text[start + len("<user_query>") : end].strip()
    return text
