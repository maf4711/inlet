from __future__ import annotations

from pathlib import Path
from typing import Any

from inlet.extract import as_list, citations_from, extract_parts, normalize_role, stringify
from inlet.model import Archive, Conversation, Message
from inlet.timeutil import parse_datetime


def parse(path: Path) -> Archive:
    return parse_payload(path.read_text(encoding="utf-8"), source=str(path))


def parse_payload(payload: Any, source: str) -> Archive:
    if isinstance(payload, str):
        import json

        payload = json.loads(payload)
    conversations = []
    if isinstance(payload, list):
        conversations = payload
    elif isinstance(payload, dict):
        conversations = [payload] if "mapping" in payload else as_list(payload, "conversations")
    archive = Archive(sources=[source])
    for raw in conversations:
        if not isinstance(raw, dict) or "mapping" not in raw:
            continue
        item = _conversation(raw, source)
        if item:
            archive.conversations.append(item)
    return archive


def _conversation(raw: dict[str, Any], source: str) -> Conversation | None:
    mapping = raw.get("mapping") or {}
    if not isinstance(mapping, dict):
        return None
    messages = _walk(mapping, raw.get("current_node"))
    if not messages:
        return None
    project_id = (
        raw.get("conversation_template_id") or raw.get("gizmo_id") or raw.get("default_model_slug")
    )
    if project_id is not None:
        project_id = str(project_id)
    model = None
    for message in reversed(messages):
        if message.model:
            model = message.model
            break
    title = str(raw.get("title") or "").strip() or "Untitled"
    return Conversation(
        id=str(raw.get("id") or raw.get("conversation_id") or title),
        provider="chatgpt",
        title=title,
        created_at=parse_datetime(raw.get("create_time")),
        updated_at=parse_datetime(raw.get("update_time") or raw.get("create_time")),
        messages=messages,
        project_id=project_id,
        model=model,
        source_path=source,
        archived=bool(raw.get("is_archived")),
        metadata={
            "gizmo_id": raw.get("gizmo_id"),
            "conversation_template_id": raw.get("conversation_template_id"),
            "default_model_slug": raw.get("default_model_slug"),
        },
    )


def _walk(mapping: dict[str, Any], current: Any) -> list[Message]:
    nodes: list[dict[str, Any]] = []
    seen: set[str] = set()
    cursor = str(current) if current else None
    if not cursor:
        # pick a leaf: node with no children that has a message
        for key, node in mapping.items():
            if not isinstance(node, dict):
                continue
            children = node.get("children") or []
            if not children and node.get("message"):
                cursor = str(node.get("id") or key)
                break
    while cursor and cursor not in seen:
        seen.add(cursor)
        node = mapping.get(cursor)
        if not isinstance(node, dict):
            break
        nodes.append(node)
        parent = node.get("parent")
        cursor = str(parent) if parent else None
    nodes.reverse()
    messages: list[Message] = []
    for node in nodes:
        message = node.get("message")
        if not isinstance(message, dict):
            continue
        parsed = _message(message)
        if parsed:
            messages.append(parsed)
    if messages:
        return messages
    # fallback: chronological
    dated: list[Message] = []
    for node in mapping.values():
        if not isinstance(node, dict) or not isinstance(node.get("message"), dict):
            continue
        parsed = _message(node["message"])
        if parsed:
            dated.append(parsed)
    dated.sort(key=lambda item: item.created_at or parse_datetime(0) or item.id)
    return dated


def _message(raw: dict[str, Any]) -> Message | None:
    author = raw.get("author") or {}
    role = normalize_role(author)
    content = raw.get("content") or {}
    parts = content.get("parts") if isinstance(content, dict) else None
    text, attachments = extract_parts(parts if parts is not None else content)
    if not text and not attachments:
        return None
    if role == "system" and not text.strip():
        return None
    metadata = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}
    model = None
    if isinstance(metadata, dict):
        model = metadata.get("model_slug") or metadata.get("default_model_slug")
    return Message(
        id=str(raw.get("id") or ""),
        role=role,
        text=text or stringify(attachments),
        created_at=parse_datetime(raw.get("create_time")),
        model=str(model) if model else None,
        attachments=attachments,
        citations=citations_from(metadata.get("citations") if isinstance(metadata, dict) else []),
    )
