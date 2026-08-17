from __future__ import annotations

import json
from pathlib import Path

from inlet.ids import slug
from inlet.model import Archive
from inlet.viewer.build import render_index
from inlet.writers.markdown import conversation_filename, conversation_markdown, project_markdown

README = """# Inlet Harbor

This folder is the local landing place for imported AI chat histories.

- `chats/` — one markdown file per conversation
- `projects/` — Claude / Grok / ChatGPT project briefs
- `archive.json` — the full structured archive
- `index.html` — offline viewer (`inlet serve`)

Open this directory in Grok Build to resume imported sessions:

```
cd ~/.inlet/harbor
grok
```

Then `/resume` and pick a conversation.
"""


def default_harbor() -> Path:
    return Path.home() / ".inlet" / "harbor"


def write_harbor(archive: Archive, root: Path | None = None) -> Path:
    harbor = root or default_harbor()
    chats = harbor / "chats"
    projects = harbor / "projects"
    chats.mkdir(parents=True, exist_ok=True)
    projects.mkdir(parents=True, exist_ok=True)
    archive.link_projects()
    public = archive.to_public()
    (harbor / "archive.json").write_text(
        json.dumps(public, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (harbor / "README.md").write_text(README, encoding="utf-8")
    for conversation in archive.conversations:
        folder = chats / conversation.provider
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / conversation_filename(conversation)
        path.write_text(conversation_markdown(conversation), encoding="utf-8")
    for project in archive.projects:
        name = f"{project.provider}-{slug(project.name)}-{slug(project.id)[:8]}.md"
        (projects / name).write_text(project_markdown(project), encoding="utf-8")
    index_lines = [
        "# Imported conversations",
        "",
        f"{len(archive.conversations)} conversations · {len(archive.projects)} projects",
        "",
    ]
    for conversation in sorted(
        archive.conversations,
        key=lambda item: item.updated_at or item.created_at or item.title,
        reverse=True,
    ):
        rel = f"chats/{conversation.provider}/{conversation_filename(conversation)}"
        stamp = conversation.updated_at or conversation.created_at
        when = stamp.date().isoformat() if stamp else "—"
        index_lines.append(
            f"- [{conversation.title}]({rel}) — {conversation.provider} · {when} · {len(conversation.messages)} msgs"
        )
    (harbor / "LIBRARY.md").write_text("\n".join(index_lines) + "\n", encoding="utf-8")
    (harbor / "index.html").write_text(render_index(), encoding="utf-8")
    return harbor
