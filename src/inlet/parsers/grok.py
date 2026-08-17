from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from inlet.extract import as_list, citations_from, normalize_role, stringify
from inlet.model import Archive, Attachment, Conversation, Message, Project
from inlet.timeutil import parse_datetime


def parse(path: Path) -> Archive:
    return parse_payload(json.loads(path.read_text(encoding="utf-8")), source=str(path))


def parse_payload(payload: Any, source: str) -> Archive:
    archive = Archive(sources=[source])
    pairs: list[dict[str, Any]] = []
    _collect_pairs(payload, pairs)
    for raw in pairs:
        item = _conversation(raw, source)
        if item:
            archive.conversations.append(item)
    projects = _find_projects(payload)
    archive.projects.extend(projects)
    return archive


def _collect_pairs(obj: Any, out: list[dict[str, Any]]) -> None:
    if isinstance(obj, dict):
        if "conversation" in obj and "responses" in obj:
            out.append(obj)
            return
        if "conversations" in obj:
            _collect_pairs(obj["conversations"], out)
        for key, value in obj.items():
            if key in {"conversations", "conversation", "responses"}:
                continue
            _collect_pairs(value, out)
    elif isinstance(obj, list):
        for item in obj:
            _collect_pairs(item, out)


def _conversation(raw: dict[str, Any], source: str) -> Conversation | None:
    meta = raw.get("conversation") if isinstance(raw.get("conversation"), dict) else raw
    responses = raw.get("responses")
    if not isinstance(responses, list):
        return None
    messages: list[Message] = []
    for item in responses:
        response = item.get("response") if isinstance(item, dict) and "response" in item else item
        if not isinstance(response, dict):
            continue
        parsed = _message(response)
        if parsed:
            messages.append(parsed)
    if not messages:
        return None
    project_id = meta.get("project_id") or meta.get("projectId") or meta.get("system_prompt_name")
    return Conversation(
        id=str(meta.get("id") or meta.get("conversation_id") or meta.get("title") or "grok"),
        provider="grok",
        title=str(meta.get("title") or "Untitled"),
        created_at=parse_datetime(meta.get("create_time") or meta.get("created_at")),
        updated_at=parse_datetime(
            meta.get("modify_time") or meta.get("updated_at") or meta.get("create_time")
        ),
        messages=messages,
        project_id=str(project_id) if project_id else None,
        model=next((m.model for m in reversed(messages) if m.model), None),
        source_path=source,
        starred=bool(meta.get("starred")),
        metadata={"system_prompt_name": meta.get("system_prompt_name")},
    )


def _message(raw: dict[str, Any]) -> Message | None:
    sender = raw.get("sender") or raw.get("role")
    role = normalize_role(sender)
    text = stringify(raw.get("message") or raw.get("text") or raw.get("content"))
    images = raw.get("generated_image_urls") or []
    files = raw.get("file_attachments") or []
    attachments: list[Attachment] = []
    if isinstance(images, list):
        for url in images:
            attachments.append(Attachment(name=str(url), mime="image/*", path=str(url)))
    if isinstance(files, list):
        for file in files:
            attachments.append(Attachment(name=str(file)))
    if not text and attachments:
        text = ", ".join(item.name for item in attachments)
    if not text:
        return None
    return Message(
        id=str(raw.get("_id") or raw.get("id") or ""),
        role=role,
        text=text,
        created_at=parse_datetime(raw.get("create_time") or raw.get("created_at")),
        model=str(raw["model"]) if raw.get("model") else None,
        attachments=attachments,
        citations=citations_from(
            raw.get("cited_web_search_results") or raw.get("web_search_results") or []
        ),
        thinking=stringify(raw.get("thinking_trace")) or None,
    )


def _find_projects(payload: Any) -> list[Project]:
    rows = []
    if isinstance(payload, dict):
        rows = as_list(payload, "projects")
        nested = payload.get("conversation")
        if not rows and isinstance(payload.get("data"), dict):
            rows = as_list(payload["data"], "projects")
        if isinstance(nested, dict):
            pass
    projects: list[Project] = []
    for raw in rows:
        if not isinstance(raw, dict):
            continue
        projects.append(
            Project(
                id=str(raw.get("id") or raw.get("uuid") or raw.get("name") or "project"),
                provider="grok",
                name=str(raw.get("name") or raw.get("title") or "Untitled project"),
                description=stringify(raw.get("description") or raw.get("personality")),
                instructions=stringify(
                    raw.get("instructions") or raw.get("system_prompt") or raw.get("personality")
                ),
            )
        )
    return projects
