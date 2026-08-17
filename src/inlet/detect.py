from __future__ import annotations

import json
import zipfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from inlet.model import DetectedSource

KNOWN_FILES = {
    "conversations.json": "export",
    "projects.json": "claude",
    "memories.json": "claude",
    "users.json": "claude",
    "prod-grok-backend.json": "grok",
    "myactivity.json": "gemini",
    "chat.html": "chatgpt",
}


def detect_paths(paths: Iterable[str | Path]) -> list[DetectedSource]:
    found: list[DetectedSource] = []
    for raw in paths:
        found.extend(detect_path(Path(raw).expanduser()))
    return _dedupe(found)


def detect_path(path: Path) -> list[DetectedSource]:
    if not path.exists():
        return []
    if path.is_dir():
        return _detect_dir(path)
    if path.suffix.lower() == ".zip":
        return _detect_zip(path)
    if path.suffix.lower() in {".json", ".html", ".htm"}:
        hit = _detect_file(path)
        return [hit] if hit else []
    return []


def _detect_dir(path: Path) -> list[DetectedSource]:
    hits: list[DetectedSource] = []
    if (path / "summary.json").exists() and (path / "updates.jsonl").exists():
        hits.append(
            DetectedSource(
                provider="grok-build",
                kind="dir",
                path=str(path),
                hint="Grok Build session directory",
                confidence=0.95,
            )
        )
    for child in path.rglob("*"):
        if not child.is_file():
            continue
        if child.suffix.lower() not in {".json", ".html", ".htm", ".zip"}:
            if child.name.lower() in KNOWN_FILES:
                hit = _detect_file(child)
                if hit:
                    hits.append(hit)
            continue
        if child.suffix.lower() == ".zip":
            hits.extend(_detect_zip(child))
            continue
        hit = _detect_file(child)
        if hit:
            hits.append(hit)
        if len(hits) > 80:
            break
    return _dedupe(hits)


def _detect_zip(path: Path) -> list[DetectedSource]:
    try:
        with zipfile.ZipFile(path) as archive:
            names = [info.filename for info in archive.infolist() if not info.is_dir()]
    except (OSError, zipfile.BadZipFile):
        return []
    lower = [name.lower() for name in names]
    if any(name.endswith("prod-grok-backend.json") for name in lower):
        return [DetectedSource("grok", "zip", str(path), "xAI Grok data export ZIP", 0.98)]
    if any("my activity/gemini" in name or name.endswith("myactivity.json") for name in lower):
        return [DetectedSource("gemini", "zip", str(path), "Google Takeout Gemini ZIP", 0.96)]
    if any(name.endswith("projects.json") or name.endswith("memories.json") for name in lower):
        return [DetectedSource("claude", "zip", str(path), "Claude Privacy export ZIP", 0.97)]
    if any(name.endswith("conversations.json") for name in lower):
        # Peek conversations.json to distinguish ChatGPT vs Claude
        target = next(name for name in names if name.lower().endswith("conversations.json"))
        try:
            with zipfile.ZipFile(path) as archive:
                payload = json.loads(archive.read(target))
            provider = _sniff_payload(payload) or "chatgpt"
        except (OSError, zipfile.BadZipFile, json.JSONDecodeError, UnicodeDecodeError):
            provider = "chatgpt"
        hint = "Claude export ZIP" if provider == "claude" else "ChatGPT data export ZIP"
        return [DetectedSource(provider, "zip", str(path), hint, 0.93)]
    if any("gemini" in name for name in lower):
        return [DetectedSource("gemini", "zip", str(path), "Gemini-related ZIP", 0.7)]
    return [DetectedSource("unknown", "zip", str(path), "ZIP archive (unknown layout)", 0.2)]


def _detect_file(path: Path) -> DetectedSource | None:
    name = path.name.lower()
    if name == "prod-grok-backend.json":
        return DetectedSource("grok", "json", str(path), "xAI backend export", 0.99)
    if name == "myactivity.json":
        return DetectedSource("gemini", "json", str(path), "Gemini My Activity", 0.95)
    if name == "projects.json":
        return DetectedSource("claude", "json", str(path), "Claude projects.json", 0.9)
    if name == "memories.json":
        return DetectedSource("claude", "json", str(path), "Claude memories.json", 0.9)
    if path.suffix.lower() in {".html", ".htm"}:
        try:
            head = path.read_text(encoding="utf-8", errors="ignore")[:4000].lower()
        except OSError:
            return None
        if "gemini" in head or "my activity" in head:
            return DetectedSource("gemini", "html", str(path), "Gemini activity HTML", 0.6)
        return None
    if path.suffix.lower() != ".json":
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    provider = _sniff_payload(payload)
    if not provider:
        return None
    return DetectedSource(provider, "json", str(path), f"{provider} JSON export", 0.88)


def _sniff_payload(payload: Any) -> str | None:
    if isinstance(payload, dict):
        if "chat_messages" in payload or (
            isinstance(payload.get("conversations"), list)
            and payload.get("conversations")
            and isinstance(payload["conversations"][0], dict)
            and "chat_messages" in payload["conversations"][0]
        ):
            return "claude"
        if "projects" in payload and "memories" in payload:
            return "claude"
        if "prod-grok-backend" in payload or any(key.startswith("prod-") for key in payload):
            return "grok"
        if _has_grok_pair(payload):
            return "grok"
        if isinstance(payload.get("conversations"), list) and payload["conversations"]:
            first = payload["conversations"][0]
            if isinstance(first, dict) and "mapping" in first:
                return "chatgpt"
            if isinstance(first, dict) and ("conversation" in first or "responses" in first):
                return "grok"
        if isinstance(payload.get("threads"), list):
            return "perplexity"
        if "mapping" in payload and "title" in payload:
            return "chatgpt"
    if isinstance(payload, list) and payload:
        first = payload[0]
        if not isinstance(first, dict):
            return None
        if "mapping" in first and ("title" in first or "create_time" in first):
            return "chatgpt"
        if "chat_messages" in first:
            return "claude"
        if "titleUrl" in first or ("header" in first and "Gemini" in str(first.get("header", ""))):
            return "gemini"
        if "conversation" in first and "responses" in first:
            return "grok"
        if {"id", "messages"} <= set(first) or "createdTime" in first or "steps" in first:
            return "perplexity"
        if "slug" in first and ("steps" in first or "answer" in first):
            return "perplexity"
    return None


def _has_grok_pair(payload: dict[str, Any]) -> bool:
    if "conversation" in payload and "responses" in payload:
        return True
    for value in payload.values():
        if isinstance(value, dict) and _has_grok_pair(value):
            return True
        if isinstance(value, list):
            for item in value:
                if isinstance(item, dict) and (
                    ("conversation" in item and "responses" in item) or _has_grok_pair(item)
                ):
                    return True
    return False


def _dedupe(items: list[DetectedSource]) -> list[DetectedSource]:
    seen: set[tuple[str, str]] = set()
    out: list[DetectedSource] = []
    for item in items:
        key = (item.provider, item.path)
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out
