from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

from inlet.ids import stable_uuid
from inlet.model import Archive, Conversation
from inlet.timeutil import isoformat

DEFAULT_MAX_CHARS = 180_000


@dataclass
class WrittenSession:
    session_id: str
    path: Path
    title: str
    provider: str


def encode_cwd(cwd: Path) -> str:
    return quote(str(cwd.resolve()), safe="")


def write_sessions(
    archive: Archive,
    *,
    grok_home: Path,
    cwd: Path,
    mode: str = "recent",
    recent: int = 100,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> list[WrittenSession]:
    cwd = cwd.resolve()
    cwd.mkdir(parents=True, exist_ok=True)
    selected = _select(archive.conversations, mode=mode, recent=recent)
    written: list[WrittenSession] = []
    root = grok_home / "sessions" / encode_cwd(cwd)
    root.mkdir(parents=True, exist_ok=True)
    for conversation in selected:
        item = _write_one(
            conversation, root=root, cwd=cwd, grok_home=grok_home, max_chars=max_chars
        )
        written.append(item)
    return written


def _select(conversations: list[Conversation], mode: str, recent: int) -> list[Conversation]:
    items = [item for item in conversations if item.messages]
    items.sort(
        key=lambda item: item.updated_at or item.created_at or datetime.min.replace(tzinfo=UTC),
        reverse=True,
    )
    if mode == "none":
        return []
    if mode == "all":
        return items
    if mode == "projects":
        seen: set[str] = set()
        picked: list[Conversation] = []
        for item in items:
            key = item.project_id or item.id
            if key in seen:
                continue
            seen.add(key)
            picked.append(item)
        return picked
    return items[: max(0, recent)]


def _write_one(
    conversation: Conversation,
    *,
    root: Path,
    cwd: Path,
    grok_home: Path,
    max_chars: int,
) -> WrittenSession:
    session_id = stable_uuid(conversation.provider, conversation.id)
    folder = root / session_id
    folder.mkdir(parents=True, exist_ok=True)
    messages = _trim(conversation, max_chars)
    created = conversation.created_at or datetime.now(tz=UTC)
    updated = conversation.updated_at or created
    title = f"[{conversation.provider}] {conversation.title}"
    summary = {
        "info": {"id": session_id, "cwd": str(cwd)},
        "session_summary": title,
        "created_at": isoformat(created),
        "updated_at": isoformat(updated),
        "num_messages": len(messages) * 2,
        "num_chat_messages": len(messages) + 2,
        "current_model_id": conversation.model or "imported",
        "next_trace_turn": 0,
        "chat_format_version": 1,
        "grok_home": str(grok_home),
        "last_active_at": isoformat(updated),
        "generated_title": title,
        "agent_name": "inlet-import",
        "sandbox_profile": "off",
        "last_turn_summary": conversation.preview,
        "inlet": {
            "provider": conversation.provider,
            "source_id": conversation.id,
            "project": conversation.project_name or conversation.project_id,
        },
    }
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    intro = (
        f'<imported_conversation provider="{conversation.provider}" '
        f'id="{conversation.id}" title="{conversation.title}">\n'
        "This session was imported by Inlet from an official export. "
        "The messages below are the original conversation. Continue from here.\n"
        "</imported_conversation>"
    )
    history_lines = [
        json.dumps(
            {
                "type": "system",
                "content": (
                    "You are Grok, continued from an imported conversation. "
                    "Treat earlier turns as prior context from another AI product."
                ),
            },
            ensure_ascii=False,
        ),
        json.dumps(
            {"type": "user", "content": [{"type": "text", "text": intro}]}, ensure_ascii=False
        ),
    ]
    updates: list[str] = []
    event = 1
    ts = int(created.timestamp())
    updates.append(
        json.dumps(
            {
                "timestamp": ts,
                "method": "session/update",
                "params": {
                    "sessionId": session_id,
                    "update": {
                        "sessionUpdate": "user_message_chunk",
                        "content": {"type": "text", "text": intro},
                        "_meta": {"modelId": "imported", "promptIndex": 0},
                    },
                    "_meta": {"eventId": f"{session_id}-{event}", "agentTimestampMs": ts * 1000},
                },
            },
            ensure_ascii=False,
        )
    )
    event += 1
    for index, message in enumerate(messages):
        when = message.created_at or created
        stamp = int(when.timestamp())
        if message.role == "user":
            history_lines.append(
                json.dumps(
                    {
                        "type": "user",
                        "content": [
                            {"type": "text", "text": f"<user_query>\n{message.text}\n</user_query>"}
                        ],
                    },
                    ensure_ascii=False,
                )
            )
            kind = "user_message_chunk"
        else:
            history_lines.append(
                json.dumps({"type": "assistant", "content": message.text}, ensure_ascii=False)
            )
            kind = "agent_message_chunk"
        updates.append(
            json.dumps(
                {
                    "timestamp": stamp,
                    "method": "session/update",
                    "params": {
                        "sessionId": session_id,
                        "update": {
                            "sessionUpdate": kind,
                            "content": {"type": "text", "text": message.text},
                            "_meta": {
                                "modelId": conversation.model or "imported",
                                "promptIndex": index,
                            },
                        },
                        "_meta": {
                            "eventId": f"{session_id}-{event}",
                            "agentTimestampMs": stamp * 1000,
                        },
                    },
                },
                ensure_ascii=False,
            )
        )
        event += 1
    (folder / "chat_history.jsonl").write_text("\n".join(history_lines) + "\n", encoding="utf-8")
    (folder / "updates.jsonl").write_text("\n".join(updates) + "\n", encoding="utf-8")
    signals = {
        "turnCount": max(1, sum(1 for item in messages if item.role == "user")),
        "userMessageCount": sum(1 for item in messages if item.role == "user"),
        "assistantMessageCount": sum(1 for item in messages if item.role == "assistant"),
        "primaryModelId": conversation.model or "imported",
        "modelsUsed": [conversation.model or "imported"],
        "inletImport": True,
    }
    (folder / "signals.json").write_text(json.dumps(signals, indent=2) + "\n", encoding="utf-8")
    return WrittenSession(
        session_id=session_id, path=folder, title=title, provider=conversation.provider
    )


def _trim(conversation: Conversation, max_chars: int) -> list:
    usable = [
        item
        for item in conversation.messages
        if item.role in {"user", "assistant"} and item.text.strip()
    ]
    total = sum(len(item.text) for item in usable)
    if total <= max_chars:
        return usable
    kept = []
    running = 0
    for item in reversed(usable):
        running += len(item.text)
        kept.append(item)
        if running >= max_chars:
            break
    kept.reverse()
    return kept
