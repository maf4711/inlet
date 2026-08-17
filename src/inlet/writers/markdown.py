from __future__ import annotations

from inlet.ids import slug
from inlet.model import Conversation, Project
from inlet.timeutil import isoformat


def conversation_markdown(conversation: Conversation) -> str:
    created = isoformat(conversation.created_at) or "—"
    updated = isoformat(conversation.updated_at) or "—"
    lines = [
        "---",
        f"provider: {conversation.provider}",
        f"id: {conversation.id}",
        f"title: {conversation.title}",
        f"created: {created}",
        f"updated: {updated}",
        f"project: {conversation.project_name or conversation.project_id or ''}",
        f"messages: {len(conversation.messages)}",
        "---",
        "",
        f"# {conversation.title}",
        "",
        f"_{conversation.provider} · {created} · {len(conversation.messages)} messages_",
        "",
    ]
    for message in conversation.messages:
        heading = message.role.capitalize()
        if message.model:
            heading += f" ({message.model})"
        lines.append(f"## {heading}")
        if message.created_at:
            lines.append(f"*{isoformat(message.created_at)}*")
            lines.append("")
        if message.thinking:
            lines.append("<details><summary>thinking</summary>")
            lines.append("")
            lines.append(message.thinking)
            lines.append("")
            lines.append("</details>")
            lines.append("")
        lines.append(message.text.strip() or "_(empty)_")
        lines.append("")
        for attachment in message.attachments:
            extra = f" — {attachment.text}" if attachment.text else ""
            lines.append(f"- attachment: `{attachment.name}`{extra}")
        for citation in message.citations:
            label = citation.title or citation.url or "source"
            if citation.url:
                lines.append(f"- source: [{label}]({citation.url})")
            else:
                lines.append(f"- source: {label}")
        if message.attachments or message.citations:
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def project_markdown(project: Project) -> str:
    lines = [
        f"# {project.name}",
        "",
        f"_{project.provider} project_",
        "",
    ]
    if project.description:
        lines += [project.description.strip(), ""]
    if project.instructions:
        lines += ["## Instructions", "", project.instructions.strip(), ""]
    if project.memory:
        lines += ["## Memory", "", project.memory.strip(), ""]
    if project.docs:
        lines += ["## Documents", ""]
        for doc in project.docs:
            lines.append(f"### {doc.name}")
            lines.append("")
            lines.append((doc.text or "").strip() or "_(no extracted text)_")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def conversation_filename(conversation: Conversation) -> str:
    return f"{slug(conversation.title, conversation.id[:12])}-{slug(conversation.id)[:8]}.md"
