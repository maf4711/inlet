from __future__ import annotations

import argparse
import json
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from inlet import __version__
from inlet.detect import detect_paths
from inlet.parsers import parse_sources
from inlet.writers.grok_memory import write_memory
from inlet.writers.grok_sessions import write_sessions
from inlet.writers.harbor import default_harbor, write_harbor

console = Console()

GUIDES = {
    "chatgpt": "ChatGPT → Settings → Data controls → Export data. Unzip and point Inlet at conversations.json or the ZIP.",
    "claude": "Claude → Settings → Privacy → Export data. ZIP contains conversations.json, projects.json, memories.json.",
    "grok": "grok.com → Settings → Download your data, or accounts.x.ai/data. Look for prod-grok-backend.json.",
    "gemini": "takeout.google.com → Deselect all → My Activity → Gemini Apps → format JSON.",
    "perplexity": "Settings data request if available, or a thread JSON export (messages / steps / sources).",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="inlet",
        description="Import ChatGPT, Claude, Grok, Perplexity, and Gemini histories into Grok.",
    )
    parser.add_argument("--version", action="version", version=f"inlet {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_detect = sub.add_parser("detect", help="Identify export files")
    p_detect.add_argument("paths", nargs="+")

    p_preview = sub.add_parser("preview", help="Parse and summarize without writing")
    p_preview.add_argument("paths", nargs="+")
    p_preview.add_argument("--json", action="store_true")

    p_import = sub.add_parser("import", help="Write harbor + Grok sessions + memory")
    p_import.add_argument("paths", nargs="+")
    p_import.add_argument("--harbor", type=Path, default=None)
    p_import.add_argument("--grok-home", type=Path, default=None)
    p_import.add_argument("--cwd", type=Path, default=None)
    p_import.add_argument(
        "--sessions",
        choices=("recent", "all", "projects", "none"),
        default="recent",
    )
    p_import.add_argument("--recent", type=int, default=100)
    p_import.add_argument("--no-memory", action="store_true")
    p_import.add_argument("--dry-run", action="store_true")

    p_list = sub.add_parser("list", help="List the local harbor archive")
    p_list.add_argument("--harbor", type=Path, default=None)

    p_serve = sub.add_parser("serve", help="Open the local harbor viewer")
    p_serve.add_argument("--harbor", type=Path, default=None)
    p_serve.add_argument("--port", type=int, default=8765)
    p_serve.add_argument("--no-open", action="store_true")

    sub.add_parser("doctor", help="Check local setup")
    sub.add_parser("guides", help="How to export from each provider")

    args = parser.parse_args(argv)
    if args.cmd == "detect":
        return cmd_detect(args.paths)
    if args.cmd == "preview":
        return cmd_preview(args.paths, as_json=args.json)
    if args.cmd == "import":
        return cmd_import(args)
    if args.cmd == "list":
        return cmd_list(args.harbor)
    if args.cmd == "serve":
        return cmd_serve(args.harbor, args.port, open_browser=not args.no_open)
    if args.cmd == "doctor":
        return cmd_doctor()
    if args.cmd == "guides":
        return cmd_guides()
    return 1


def banner() -> None:
    text = Text()
    text.append("IN", style="bold white")
    text.append("LET", style="bold dark_orange")
    text.append("\nall rivers → grok harbor", style="italic khaki1")
    console.print(Panel(text, border_style="dark_orange", padding=(0, 2)))


def cmd_detect(paths: list[str]) -> int:
    banner()
    hits = detect_paths(paths)
    table = Table(title="detected cargo", border_style="green")
    table.add_column("provider")
    table.add_column("kind")
    table.add_column("confidence")
    table.add_column("path")
    table.add_column("hint")
    if not hits:
        console.print("Nothing I recognize. See `inlet guides`.", style="red")
        return 1
    for hit in hits:
        table.add_row(str(hit.provider), hit.kind, f"{hit.confidence:.2f}", hit.path, hit.hint)
    console.print(table)
    return 0


def cmd_preview(paths: list[str], as_json: bool = False) -> int:
    archive = parse_sources(paths)
    if as_json:
        console.print_json(data=archive.to_public())
        return 0
    banner()
    _print_archive(archive)
    return 0 if archive.conversations else 1


def cmd_import(args: argparse.Namespace) -> int:
    banner()
    archive = parse_sources(args.paths)
    if not archive.conversations and not archive.projects:
        console.print("No conversations found.", style="red")
        return 1
    _print_archive(archive)
    harbor = (args.harbor or default_harbor()).expanduser()
    grok_home = (args.grok_home or Path.home() / ".grok").expanduser()
    cwd = (args.cwd or harbor).expanduser()
    if args.dry_run:
        console.print(
            f"[khaki1]dry-run[/] would write harbor {harbor}, cwd {cwd}, sessions={args.sessions}"
        )
        return 0
    harbor = write_harbor(archive, harbor)
    written = write_sessions(
        archive,
        grok_home=grok_home,
        cwd=cwd,
        mode=args.sessions,
        recent=args.recent,
    )
    memory_path = None
    if not args.no_memory:
        memory_path = write_memory(archive, grok_home, harbor)
    console.print()
    console.print(f"[bold]harbor[/]   {harbor}")
    console.print(f"[bold]sessions[/] {len(written)} → {grok_home / 'sessions'}")
    if memory_path:
        console.print(f"[bold]memory[/]   {memory_path}")
    console.print()
    console.print("Resume in Grok:", style="khaki1")
    console.print(f"  cd {cwd}")
    console.print("  grok")
    console.print("  /resume")
    console.print()
    console.print("Or browse the log:", style="khaki1")
    console.print("  inlet serve")
    return 0


def cmd_list(harbor: Path | None) -> int:
    path = (harbor or default_harbor()).expanduser() / "archive.json"
    if not path.exists():
        console.print(f"No archive at {path}. Run inlet import first.", style="red")
        return 1
    data = json.loads(path.read_text(encoding="utf-8"))
    table = Table(title="harbor log", border_style="green")
    table.add_column("provider")
    table.add_column("title")
    table.add_column("project")
    table.add_column("msgs", justify="right")
    table.add_column("updated")
    for item in data.get("conversations", []):
        table.add_row(
            item.get("provider", ""),
            (item.get("title") or "")[:60],
            item.get("project_name") or "",
            str(item.get("message_count") or 0),
            (item.get("updated_at") or item.get("created_at") or "")[:10],
        )
    console.print(table)
    return 0


def cmd_serve(harbor: Path | None, port: int, open_browser: bool) -> int:
    root = (harbor or default_harbor()).expanduser()
    if not (root / "index.html").exists():
        console.print(f"No viewer at {root}. Import first.", style="red")
        return 1

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(root), **kwargs)

        def log_message(self, format: str, *args) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    console.print(Panel(f"harbor open at {url}\n{root}", border_style="dark_orange"))
    if open_browser:
        _open_safari(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        console.print("\nclosed.")
    finally:
        server.server_close()
    return 0


def cmd_doctor() -> int:
    banner()
    harbor = default_harbor()
    grok_home = Path.home() / ".grok"
    checks = [
        ("python", sys.version.split()[0]),
        ("harbor", str(harbor) + (" ✓" if harbor.exists() else " (will be created)")),
        ("grok home", str(grok_home) + (" ✓" if grok_home.exists() else " missing")),
        (
            "sessions",
            str(grok_home / "sessions")
            + (" ✓" if (grok_home / "sessions").exists() else " missing"),
        ),
        ("archive", "yes" if (harbor / "archive.json").exists() else "none yet"),
    ]
    table = Table(border_style="green")
    table.add_column("check")
    table.add_column("value")
    for name, value in checks:
        table.add_row(name, value)
    console.print(table)
    return 0


def cmd_guides() -> int:
    banner()
    for name, text in GUIDES.items():
        console.print(f"[bold dark_orange]{name}[/]")
        console.print(f"  {text}\n")
    return 0


def _print_archive(archive) -> None:
    stats = archive.to_public()["stats"]
    table = Table(title="manifest", border_style="green")
    table.add_column("field")
    table.add_column("value")
    table.add_row("conversations", str(stats["conversations"]))
    table.add_row("messages", str(stats["messages"]))
    table.add_row("projects", str(stats["projects"]))
    table.add_row("memories", str(stats["memories"]))
    table.add_row("providers", ", ".join(stats["providers"]) or "—")
    console.print(table)
    if archive.projects:
        ptable = Table(title="projects", border_style="khaki1")
        ptable.add_column("provider")
        ptable.add_column("name")
        ptable.add_column("docs", justify="right")
        for project in archive.projects:
            ptable.add_row(project.provider, project.name, str(len(project.docs)))
        console.print(ptable)


def _open_safari(url: str) -> None:
    import shutil
    import subprocess

    if sys.platform == "darwin" and shutil.which("open"):
        subprocess.run(["open", "-a", "Safari", url], check=False)
        return
    import webbrowser

    webbrowser.open(url)


if __name__ == "__main__":
    raise SystemExit(main())
