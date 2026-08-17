from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from inlet.extract import as_list, citations_from, stringify
from inlet.model import Archive, Attachment, Conversation, MemoryNote, Message, Project
from inlet.timeutil import parse_datetime


def parse(path: Path) -> Archive:
    return parse_payload(json.loads(path.read_text(encoding="utf-8")), source=str(path))


def parse_payload(payload: Any, source: str) -> Archive:
    archive = Archive(sources=[source])
    if isinstance(payload, list):
        if payload and isinstance(payload[0], dict) and "chat_messages" in payload[0]:
            for raw in payload:
                item = _conversation(raw, source)
                if item:
                    archive.conversations.append(item)
        elif (
            payload
            and isinstance(payload[0], dict)
            and ("conversations_memory" in payload[0] or "project_memories" in payload[0])
        ):
            archive.memories.extend(_memories(payload))
        elif payload and isinstance(payload[0], dict) and "email_address" in payload[0]:
            archive.account = payload[0]
        elif payload and isinstance(payload[0], dict) and "prompt_template" in payload[0]:
            archive.projects.extend(_projects(payload))
        return archive
    if not isinstance(payload, dict):
        return archive
    for raw in as_list(payload, "conversations"):
        item = _conversation(raw, source)
        if item:
            archive.conversations.append(item)
    if "chat_messages" in payload:
        item = _conversation(payload, source)
        if item:
            archive.conversations.append(item)
    archive.projects.extend(_projects(as_list(payload, "projects")))
    if "uuid" in payload and "prompt_template" in payload:
        archive.projects.extend(_projects([payload]))
    memories_raw = payload.get("memories")
    if memories_raw is not None:
        archive.memories.extend(
            _memories(memories_raw if isinstance(memories_raw, list) else [memories_raw])
        )
    users = as_list(payload, "users")
    if users and isinstance(users[0], dict):
        archive.account = users[0]
    return archive


def _conversation(raw: dict[str, Any], source: str) -> Conversation | None:
    messages_raw = raw.get("chat_messages")
    if not isinstance(messages_raw, list):
        return None
    messages: list[Message] = []
    for item in messages_raw:
        if not isinstance(item, dict):
            continue
        parsed = _message(item)
        if parsed:
            messages.append(parsed)
    if not messages:
        return None
    project_id = raw.get("project_uuid") or raw.get("project_id")
    if isinstance(raw.get("project"), dict):
        project_id = raw["project"].get("uuid") or project_id
        project_name = raw["project"].get("name")
    else:
        project_name = raw.get("project_name")
    return Conversation(
        id=str(raw.get("uuid") or raw.get("id") or raw.get("name") or "untitled"),
        provider="claude",
        title=str(raw.get("name") or raw.get("title") or "Untitled"),
        created_at=parse_datetime(raw.get("created_at")),
        updated_at=parse_datetime(raw.get("updated_at") or raw.get("created_at")),
        messages=messages,
        project_id=str(project_id) if project_id else None,
        project_name=str(project_name) if project_name else None,
        source_path=source,
        metadata={"summary": raw.get("summary")},
    )


def _message(raw: dict[str, Any]) -> Message | None:
    role = "user" if str(raw.get("sender") or "").lower() in {"human", "user"} else "assistant"
    if str(raw.get("sender") or "").lower() in {"tool", "function"}:
        role = "tool"
    text = stringify(raw.get("text"))
    thinking = None
    citations = []
    attachments: list[Attachment] = []
    content = raw.get("content")
    if isinstance(content, list):
        texts: list[str] = []
        for block in content:
            if not isinstance(block, dict):
                texts.append(stringify(block))
                continue
            kind = str(block.get("type") or "")
            if kind == "thinking":
                thinking = stringify(block.get("thinking"))
            elif kind == "token_budget":
                continue
            elif kind == "tool_use":
                name = stringify(block.get("name"))
                texts.append(f"[tool:{name}] {stringify(block.get('input'))}")
            elif kind == "tool_result":
                citations.extend(citations_from(block.get("content")))
                texts.append(stringify(block.get("content")))
            else:
                texts.append(stringify(block.get("text") or block))
                citations.extend(citations_from(block.get("citations")))
        if texts:
            text = "\n".join(part for part in texts if part)
    for bucket in (raw.get("attachments") or [], raw.get("files") or []):
        if not isinstance(bucket, list):
            continue
        for file in bucket:
            if not isinstance(file, dict):
                continue
            attachments.append(
                Attachment(
                    name=str(file.get("file_name") or file.get("name") or "attachment"),
                    mime=str(file.get("file_type") or "") or None,
                    text=stringify(file.get("extracted_content")) or None,
                )
            )
    if not text and attachments:
        text = "\n".join(item.text or item.name for item in attachments)
    if not text:
        return None
    return Message(
        id=str(raw.get("uuid") or raw.get("id") or ""),
        role=role,  # type: ignore[arg-type]
        text=text,
        created_at=parse_datetime(raw.get("created_at")),
        attachments=attachments,
        citations=citations,
        thinking=thinking,
    )


def _projects(rows: list[Any]) -> list[Project]:
    projects: list[Project] = []
    for raw in rows:
        if not isinstance(raw, dict):
            continue
        docs = []
        for file in raw.get("docs") or raw.get("documents") or []:
            if not isinstance(file, dict):
                continue
            docs.append(
                Attachment(
                    name=str(file.get("file_name") or file.get("name") or "doc"),
                    text=stringify(file.get("extracted_content") or file.get("content")) or None,
                )
            )
        projects.append(
            Project(
                id=str(raw.get("uuid") or raw.get("id") or raw.get("name") or "project"),
                provider="claude",
                name=str(raw.get("name") or "Untitled project"),
                description=stringify(raw.get("description")),
                instructions=stringify(raw.get("prompt_template") or raw.get("instructions")),
                docs=docs,
            )
        )
    return projects


def _memories(rows: list[Any]) -> list[MemoryNote]:
    notes: list[MemoryNote] = []
    for raw in rows:
        if not isinstance(raw, dict):
            continue
        text = stringify(raw.get("conversations_memory"))
        if text:
            notes.append(MemoryNote(label="claude-memory", text=text, provider="claude"))
        project_memories = raw.get("project_memories")
        if isinstance(project_memories, dict):
            for project_id, value in project_memories.items():
                notes.append(
                    MemoryNote(
                        label=f"claude-project-{project_id}",
                        text=stringify(value),
                        provider="claude",
                        project_id=str(project_id),
                    )
                )
    return notes
