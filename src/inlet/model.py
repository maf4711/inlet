from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Literal

Provider = Literal["chatgpt", "claude", "grok", "perplexity", "gemini", "grok-build"]
Role = Literal["user", "assistant", "system", "tool"]


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.isoformat() + "Z"
    return value.isoformat()


@dataclass
class Attachment:
    name: str
    mime: str | None = None
    text: str | None = None
    path: str | None = None


@dataclass
class Citation:
    title: str | None = None
    url: str | None = None
    snippet: str | None = None


@dataclass
class Message:
    id: str
    role: Role
    text: str
    created_at: datetime | None = None
    model: str | None = None
    attachments: list[Attachment] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    thinking: str | None = None
    tool_name: str | None = None

    def to_public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "role": self.role,
            "text": self.text,
            "created_at": _iso(self.created_at),
            "model": self.model,
            "attachments": [asdict(item) for item in self.attachments],
            "citations": [asdict(item) for item in self.citations],
            "thinking": self.thinking,
            "tool_name": self.tool_name,
        }


@dataclass
class Conversation:
    id: str
    provider: Provider
    title: str
    created_at: datetime | None
    updated_at: datetime | None
    messages: list[Message]
    project_id: str | None = None
    project_name: str | None = None
    model: str | None = None
    source_path: str = ""
    starred: bool = False
    archived: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def preview(self) -> str:
        for message in self.messages:
            text = message.text.strip()
            if text:
                return text[:180]
        return ""

    def to_public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "provider": self.provider,
            "title": self.title,
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
            "project_id": self.project_id,
            "project_name": self.project_name,
            "model": self.model,
            "source_path": self.source_path,
            "starred": self.starred,
            "archived": self.archived,
            "message_count": len(self.messages),
            "preview": self.preview,
            "messages": [message.to_public() for message in self.messages],
            "metadata": self.metadata,
        }


@dataclass
class Project:
    id: str
    provider: Provider
    name: str
    description: str = ""
    instructions: str = ""
    docs: list[Attachment] = field(default_factory=list)
    memory: str | None = None

    def to_public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "provider": self.provider,
            "name": self.name,
            "description": self.description,
            "instructions": self.instructions,
            "docs": [asdict(item) for item in self.docs],
            "memory": self.memory,
        }


@dataclass
class MemoryNote:
    label: str
    text: str
    provider: Provider | str
    project_id: str | None = None

    def to_public(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Archive:
    conversations: list[Conversation] = field(default_factory=list)
    projects: list[Project] = field(default_factory=list)
    memories: list[MemoryNote] = field(default_factory=list)
    account: dict[str, Any] = field(default_factory=dict)
    sources: list[str] = field(default_factory=list)

    def link_projects(self) -> None:
        names = {project.id: project.name for project in self.projects}
        for conversation in self.conversations:
            if conversation.project_id and not conversation.project_name:
                conversation.project_name = names.get(conversation.project_id)

    def to_public(self) -> dict[str, Any]:
        self.link_projects()
        return {
            "version": 1,
            "generated_by": "inlet",
            "sources": self.sources,
            "account": self.account,
            "stats": {
                "conversations": len(self.conversations),
                "messages": sum(len(item.messages) for item in self.conversations),
                "projects": len(self.projects),
                "memories": len(self.memories),
                "providers": sorted({item.provider for item in self.conversations}),
            },
            "projects": [item.to_public() for item in self.projects],
            "memories": [item.to_public() for item in self.memories],
            "conversations": [item.to_public() for item in self.conversations],
        }


@dataclass
class DetectedSource:
    provider: Provider | str
    kind: str
    path: str
    hint: str
    confidence: float
