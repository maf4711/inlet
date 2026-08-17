from __future__ import annotations

import json
import re
from html import unescape
from pathlib import Path
from typing import Any

from inlet.extract import first_line, gemini_conversation_id, stringify
from inlet.model import Archive, Conversation, Message
from inlet.timeutil import parse_datetime

_HTML_BLOCK = re.compile(
    r'<div class="outer-cell[^"]*"[^>]*>(.*?)</div>\s*</div>\s*</div>',
    re.I | re.S,
)
_HREF = re.compile(r'href="([^"]+)"', re.I)
_TIME = re.compile(r"<time[^>]*>([^<]+)</time>|<br>(\d{4}-\d{2}-\d{2}[^<]*)", re.I)
_REQUEST = re.compile(r"(?:Request|Prompt)[:\s]+(.+?)(?:Response[:\s]+|$)", re.I | re.S)
_RESPONSE = re.compile(r"Response[:\s]+(.+)$", re.I | re.S)


def parse(path: Path) -> Archive:
    if path.suffix.lower() in {".html", ".htm"}:
        return parse_html_bytes(path.read_bytes(), source=str(path))
    return parse_payload(json.loads(path.read_text(encoding="utf-8")), source=str(path))


def parse_html_bytes(raw: bytes, source: str) -> Archive:
    text = raw.decode("utf-8", errors="ignore")
    # Very small fallback: pull titleUrl-like links and nearby text.
    events: list[dict[str, Any]] = []
    for match in re.finditer(r"https://gemini\.google\.com/app/[^\"'\s<]+", text):
        events.append({"titleUrl": unescape(match.group(0)), "title": "Used Gemini Apps"})
    if events:
        return parse_payload(events, source=source)
    return Archive(sources=[source])


def parse_payload(payload: Any, source: str) -> Archive:
    rows = (
        payload
        if isinstance(payload, list)
        else payload.get("conversations")
        if isinstance(payload, dict)
        else []
    )
    if not isinstance(rows, list):
        return Archive(sources=[source])
    grouped: dict[str, list[dict[str, Any]]] = {}
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        cid = gemini_conversation_id(str(row.get("titleUrl") or "")) or f"gemini-{index}"
        grouped.setdefault(cid, []).append(row)
    archive = Archive(sources=[source])
    for cid, events in grouped.items():
        events.sort(key=lambda item: str(item.get("time") or ""))
        messages: list[Message] = []
        stamp = None
        for event_index, event in enumerate(events):
            stamp = parse_datetime(event.get("time")) or stamp
            pair = _event_messages(event, event_index)
            messages.extend(pair)
        if not messages:
            continue
        title = first_line(
            next((m.text for m in messages if m.role == "user"), "") or "Gemini chat"
        )
        archive.conversations.append(
            Conversation(
                id=cid,
                provider="gemini",
                title=title,
                created_at=messages[0].created_at,
                updated_at=messages[-1].created_at or stamp,
                messages=messages,
                source_path=source,
            )
        )
    return archive


def _event_messages(event: dict[str, Any], index: int) -> list[Message]:
    created = parse_datetime(event.get("time"))
    out: list[Message] = []
    details = event.get("details")
    if isinstance(details, list):
        for detail_index, detail in enumerate(details):
            if not isinstance(detail, dict):
                continue
            name = str(detail.get("name") or "")
            value = stringify(detail.get("value"))
            if not value:
                continue
            role = "user" if name.lower() in {"request", "prompt", "query"} else "assistant"
            out.append(
                Message(
                    id=f"{index}-{detail_index}",
                    role=role,  # type: ignore[arg-type]
                    text=value,
                    created_at=created,
                )
            )
        if out:
            return out
    interactions = event.get("userInteractions")
    if isinstance(interactions, list):
        for inter_index, item in enumerate(interactions):
            blob = item.get("userInteraction") if isinstance(item, dict) else item
            if not isinstance(blob, dict):
                continue
            request = _parse_embedded(blob.get("request"))
            response = _parse_embedded(blob.get("response"))
            if request:
                out.append(
                    Message(
                        id=f"{index}-{inter_index}-u", role="user", text=request, created_at=created
                    )
                )
            if response:
                out.append(
                    Message(
                        id=f"{index}-{inter_index}-a",
                        role="assistant",
                        text=response,
                        created_at=created,
                    )
                )
        if out:
            return out
    # already-normalized conversations
    if isinstance(event.get("messages"), list):
        for msg_index, msg in enumerate(event["messages"]):
            if not isinstance(msg, dict):
                continue
            text = stringify(msg.get("text") or msg.get("content"))
            if not text:
                continue
            role = (
                "user"
                if str(msg.get("role") or "").lower() in {"user", "human", "request"}
                else "assistant"
            )
            out.append(Message(id=f"{index}-{msg_index}", role=role, text=text, created_at=created))  # type: ignore[arg-type]
    return out


def _parse_embedded(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return stringify(value)
    if isinstance(value, dict):
        return stringify(value)
    text = str(value).strip()
    if text.startswith("[") or text.startswith("{"):
        try:
            return stringify(json.loads(text))
        except json.JSONDecodeError:
            return text
    return text
