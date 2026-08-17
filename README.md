# Inlet

```
  INLET
  all rivers → grok harbor
```

Carry **ChatGPT, Claude, Grok, Perplexity, and Gemini** chat histories — including
projects, memories, attachments, and citations — into **Grok Build**.

Official exports only. Everything stays on your machine.

## What you get

1. A local **harbor** (`~/.inlet/harbor`) with markdown chats, project files, `archive.json`
2. **Grok sessions** you can `/resume` (`cd ~/.inlet/harbor && grok`)
3. **Grok memory** notes so later sessions can find the imported context
4. A **customs-house viewer** (`inlet serve`) — full-text search, provider stamps, projects

No cloud. No scraping. Re-import is idempotent.

## Install

```bash
# from this repo
uv tool install .

# or one-shot
uvx --from . inlet --help
```

After a GitHub release:

```bash
uv tool install git+https://github.com/maf4711/inlet
```

## Export, then import

| Source | How to export |
| --- | --- |
| **ChatGPT** | Settings → Data controls → Export data → ZIP (`conversations.json`) |
| **Claude** | Settings → Privacy → Export data → ZIP (`conversations.json`, `projects.json`, `memories.json`) |
| **Grok** | grok.com Settings → Download your data, or [accounts.x.ai/data](https://accounts.x.ai/data) (`prod-grok-backend.json`) |
| **Gemini** | [takeout.google.com](https://takeout.google.com) → My Activity → Gemini Apps → **JSON** |
| **Perplexity** | Account data request if available, or a thread JSON (`messages` / `steps` + sources) |

```bash
inlet detect ~/Downloads/chatgpt-export.zip
inlet preview ~/Downloads/chatgpt-export.zip ~/Downloads/claude-export.zip
inlet import  ~/Downloads/*.zip
inlet serve
```

Then:

```bash
cd ~/.inlet/harbor
grok
# /resume  → imported chats, titled [chatgpt] … / [claude] …
```

## Commands

| Command | What it does |
| --- | --- |
| `inlet detect PATH…` | Identify export files |
| `inlet preview PATH…` | Parse, print a manifest (`--json` for full dump) |
| `inlet import PATH…` | Write harbor + Grok sessions + memory |
| `inlet list` | Show the harbor log |
| `inlet serve` | Local viewer (Safari on macOS) |
| `inlet doctor` | Check `~/.grok` and the harbor |
| `inlet guides` | Export recipes |

### Import flags

```text
--harbor DIR          default ~/.inlet/harbor
--grok-home DIR       default ~/.grok
--cwd DIR             Grok session workspace (default: harbor)
--sessions recent     recent | all | projects | none
--recent 100          how many sessions in recent mode
--no-memory           skip ~/.grok/memory
--dry-run
```

## Privacy

Inlet never uploads your chats. It reads the files you pass it and writes only
to the harbor and, if you import, your local Grok home.

Gemini Takeout is an activity log: responses can be truncated or missing.
That is Google's export, not Inlet.

## Develop

```bash
make dev
make test
make lint
```

MIT.
