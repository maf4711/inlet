from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any

from inlet.detect import detect_path
from inlet.model import Archive, DetectedSource
from inlet.parsers import chatgpt, claude, gemini, grok, grok_build, perplexity

_PARSERS = {
    "chatgpt": chatgpt.parse,
    "claude": claude.parse,
    "gemini": gemini.parse,
    "grok": grok.parse,
    "perplexity": perplexity.parse,
    "grok-build": grok_build.parse,
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_sources(paths: list[str | Path]) -> Archive:
    archive = Archive()
    for raw in paths:
        path = Path(raw).expanduser()
        for detected in detect_path(path):
            merge(archive, parse_detected(detected))
    archive.link_projects()
    return archive


def parse_detected(detected: DetectedSource) -> Archive:
    path = Path(detected.path)
    parser = _PARSERS.get(str(detected.provider))
    if parser is None:
        return Archive()
    if detected.kind == "zip":
        return _parse_zip(path, str(detected.provider))
    archive = parser(path)
    if path.as_posix() not in archive.sources:
        archive.sources.append(str(path))
    return archive


def _parse_zip(path: Path, provider: str) -> Archive:
    archive = Archive(sources=[str(path)])
    with zipfile.ZipFile(path) as zf:
        names = [info.filename for info in zf.infolist() if not info.is_dir()]
        wanted = [name for name in names if name.lower().endswith((".json", ".html", ".htm"))]
        for name in wanted:
            lower = name.lower()
            try:
                raw = zf.read(name)
                if lower.endswith((".html", ".htm")):
                    if provider == "gemini":
                        merge(archive, gemini.parse_html_bytes(raw, source=f"{path}::{name}"))
                    continue
                payload = json.loads(raw)
            except (OSError, json.JSONDecodeError, UnicodeDecodeError):
                continue
            if provider == "chatgpt" and lower.endswith("conversations.json"):
                merge(archive, chatgpt.parse_payload(payload, source=f"{path}::{name}"))
            elif provider == "claude":
                merge(archive, claude.parse_payload(payload, source=f"{path}::{name}"))
            elif provider == "gemini":
                merge(archive, gemini.parse_payload(payload, source=f"{path}::{name}"))
            elif provider == "grok":
                merge(archive, grok.parse_payload(payload, source=f"{path}::{name}"))
            elif provider == "perplexity":
                merge(archive, perplexity.parse_payload(payload, source=f"{path}::{name}"))
    archive.link_projects()
    return archive


def merge(target: Archive, incoming: Archive) -> Archive:
    seen_c = {(item.provider, item.id) for item in target.conversations}
    for item in incoming.conversations:
        key = (item.provider, item.id)
        if key in seen_c:
            continue
        seen_c.add(key)
        target.conversations.append(item)
    seen_p = {(item.provider, item.id) for item in target.projects}
    for item in incoming.projects:
        key = (item.provider, item.id)
        if key in seen_p:
            continue
        seen_p.add(key)
        target.projects.append(item)
    target.memories.extend(incoming.memories)
    for source in incoming.sources:
        if source not in target.sources:
            target.sources.append(source)
    if incoming.account:
        target.account.update(incoming.account)
    return target
