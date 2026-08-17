from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from inlet.extract import as_list, citations_from, first_line, normalize_role, stringify
from inlet.model import Archive, Conversation, Message
from inlet.timeutil import parse_datetime


def parse(path: Path) -> Archive:
    return parse_payload(json.loads(path.read_text(encoding="utf-8")), source=str(path))


def parse_payload(payload: Any, source: str) -> Archive:
    archive = Archive(sources=[source])
    rows = (
        payload
        if isinstance(payload, list)
        else as_list(payload, "threads", "conversations", "items")
    )
    if isinstance(payload, dict) and "messages" in payload and not rows:
        rows = [payload]
    for raw in rows:
        if not isinstance(raw, dict):
            continue
        item = _thread(raw, source)
        if item:
            archive.conversations.append(item)
    return archive


def _thread(raw: dict[str, Any], source: str) -> Conversation | None:
    messages = _messages(raw)
    if not messages:
        return None
    title = str(raw.get("title") or raw.get("name") or raw.get("slug") or "").strip()
    if not title:
        title = first_line(
            next((m.text for m in messages if m.role == "user"), "") or "Perplexity thread"
        )
    cid = str(raw.get("id") or raw.get("slug") or raw.get("uuid") or title)
    return Conversation(
        id=cid,
        provider="perplexity",
        title=title,
        created_at=parse_datetime(
            raw.get("createdTime") or raw.get("created_at") or raw.get("created")
        ),
        updated_at=parse_datetime(
            raw.get("lastModifiedTime") or raw.get("updated_at") or raw.get("createdTime")
        ),
        messages=messages,
        project_id=str(raw["collection_id"]) if raw.get("collection_id") else None,
        project_name=str(raw["collection"]) if raw.get("collection") else None,
        source_path=source,
        archived=bool(raw.get("isArchived") or raw.get("archived")),
    )


def _messages(raw: dict[str, Any]) -> list[Message]:
    out: list[Message] = []
    if isinstance(raw.get("messages"), list):
        for index, item in enumerate(raw["messages"]):
            if not isinstance(item, dict):
                continue
            text = stringify(item.get("text") or item.get("content") or item.get("message"))
            if not text:
                continue
            out.append(
                Message(
                    id=str(item.get("id") or index),
                    role=normalize_role(item.get("role") or item.get("sender")),
                    text=text,
                    created_at=parse_datetime(item.get("created_at") or item.get("createdTime")),
                    citations=citations_from(item.get("sources") or item.get("citations") or []),
                )
            )
        if out:
            return out
    if isinstance(raw.get("steps"), list):
        query = stringify(raw.get("query") or raw.get("title"))
        if query:
            out.append(Message(id="q", role="user", text=query))
        for index, step in enumerate(raw["steps"]):
            if not isinstance(step, dict):
                continue
            text = stringify(
                step.get("answer")
                or step.get("output")
                or step.get("content")
                or step.get("text")
                or step.get("final_output")
            )
            if not text:
                continue
            role = normalize_role(step.get("role") or "assistant")
            out.append(
                Message(
                    id=str(step.get("id") or f"step-{index}"),
                    role=role,
                    text=text,
                    citations=citations_from(step.get("sources") or step.get("web_results") or []),
                )
            )
        if out:
            return out
    query = stringify(raw.get("query") or raw.get("prompt"))
    answer = stringify(raw.get("answer") or raw.get("output") or raw.get("text"))
    if query:
        out.append(Message(id="q", role="user", text=query))
    if answer:
        out.append(
            Message(
                id="a",
                role="assistant",
                text=answer,
                citations=citations_from(raw.get("sources") or []),
            )
        )
    return out
