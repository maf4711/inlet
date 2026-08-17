from __future__ import annotations

from pathlib import Path

from inlet.model import Archive
from inlet.timeutil import isoformat


def write_memory(archive: Archive, grok_home: Path, harbor: Path) -> Path:
    memory_root = grok_home / "memory"
    memory_root.mkdir(parents=True, exist_ok=True)
    folder = memory_root / "inlet-imported"
    folder.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Inlet imported memory",
        "",
        f"Harbor: `{harbor}`",
        "",
        "These notes were imported from other AI products. Prefer the markdown files in the harbor when you need the full conversation.",
        "",
        "## Projects",
        "",
    ]
    if not archive.projects:
        lines.append("_No project records in the export._")
        lines.append("")
    for project in archive.projects:
        lines.append(f"### {project.name} ({project.provider})")
        if project.description:
            lines.append(project.description.strip())
        if project.instructions:
            lines.append("")
            lines.append(project.instructions.strip())
        if project.memory:
            lines.append("")
            lines.append(project.memory.strip())
        lines.append("")
    if archive.memories:
        lines += ["## Provider memories", ""]
        for note in archive.memories:
            lines.append(f"### {note.label}")
            lines.append("")
            lines.append(note.text.strip())
            lines.append("")
    lines += ["## Conversation index", ""]
    for conversation in archive.conversations:
        when = isoformat(conversation.updated_at or conversation.created_at) or "—"
        project = f" · {conversation.project_name}" if conversation.project_name else ""
        lines.append(
            f"- **{conversation.title}** ({conversation.provider}{project}) — {when} — {len(conversation.messages)} messages"
        )
        if conversation.preview:
            lines.append(f"  - {conversation.preview}")
    text = "\n".join(lines).rstrip() + "\n"
    (folder / "MEMORY.md").write_text(text, encoding="utf-8")
    global_path = memory_root / "MEMORY.md"
    stamp = "<!-- inlet-import -->"
    pointer = (
        f"{stamp}\n"
        "Imported AI chat histories live in `memory/inlet-imported/MEMORY.md` "
        f"and the harbor at `{harbor}`.\n"
    )
    existing = global_path.read_text(encoding="utf-8") if global_path.exists() else ""
    if stamp not in existing:
        global_path.write_text(
            (existing.rstrip() + "\n\n" if existing.strip() else "") + pointer, encoding="utf-8"
        )
    return folder / "MEMORY.md"
