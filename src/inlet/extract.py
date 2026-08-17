from __future__ import annotations

import json
import re
from typing import Any

from inlet.model import Attachment, Citation, Role


def as_list(data: Any, *keys: str) -> list[Any]:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        search = keys or ("conversations", "threads", "items", "data", "chats")
        for key in search:
            value = data.get(key)
            if isinstance(value, list):
                return value
    return []


def stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        parts = [stringify(item) for item in value]
        return "\n".join(part for part in parts if part)
    if isinstance(value, dict):
        for key in ("text", "value", "message", "content", "answer", "output", "body"):
            if key in value:
                text = stringify(value[key])
                if text:
                    return text
        if "parts" in value:
            return stringify(value["parts"])
        try:
            return json.dumps(value, ensure_ascii=False)
        except TypeError:
            return str(value)
    return str(value)


def extract_parts(parts: Any) -> tuple[str, list[Attachment]]:
    if parts is None:
        return "", []
    if isinstance(parts, str):
        return parts, []
    texts: list[str] = []
    attachments: list[Attachment] = []
    if not isinstance(parts, list):
        return stringify(parts), []
    for index, part in enumerate(parts):
        if part is None:
            continue
        if isinstance(part, str):
            texts.append(part)
            continue
        if not isinstance(part, dict):
            texts.append(stringify(part))
            continue
        content_type = str(part.get("content_type") or part.get("type") or "")
        if content_type in {"image_asset_pointer", "image"} or "asset_pointer" in part:
            name = str(part.get("asset_pointer") or part.get("name") or f"image-{index}")
            attachments.append(Attachment(name=name, mime="image/*"))
            continue
        text = stringify(part.get("text") or part.get("value") or part)
        if text:
            texts.append(text)
    return "\n".join(t for t in texts if t).strip(), attachments


def normalize_role(value: Any) -> Role:
    raw = ""
    if isinstance(value, dict):
        raw = str(value.get("role") or value.get("sender") or value.get("author") or "")
    else:
        raw = str(value or "")
    token = raw.strip().lower()
    if token in {"user", "human", "customer", "prompter", "request"}:
        return "user"
    if token in {"system", "developer"}:
        return "system"
    if token in {"tool", "function", "tool_result"}:
        return "tool"
    return "assistant"


def citations_from(value: Any) -> list[Citation]:
    items = value if isinstance(value, list) else []
    out: list[Citation] = []
    for item in items:
        if isinstance(item, str):
            out.append(Citation(url=item, title=item))
            continue
        if not isinstance(item, dict):
            continue
        url = item.get("url") or item.get("link") or item.get("href")
        title = item.get("title") or item.get("name")
        snippet = item.get("snippet") or item.get("preview") or item.get("text")
        if url or title or snippet:
            out.append(
                Citation(
                    title=str(title) if title else None,
                    url=str(url) if url else None,
                    snippet=str(snippet) if snippet else None,
                )
            )
    return out


_GEMINI_ID = re.compile(r"/app/(?:c/)?([A-Za-z0-9_-]+)")


def gemini_conversation_id(url: str | None) -> str | None:
    if not url:
        return None
    match = _GEMINI_ID.search(url)
    return match.group(1) if match else None


def first_line(text: str, limit: int = 72) -> str:
    line = text.strip().splitlines()[0] if text.strip() else ""
    line = re.sub(r"\s+", " ", line)
    if len(line) > limit:
        return line[: limit - 1] + "…"
    return line
