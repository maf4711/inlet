# Inlet — design

Date: 2026-08-17

## Goal

Carry official chat exports from ChatGPT, Claude, Grok, Perplexity, and Gemini
into Grok Build: searchable library, project files, memory, and resume-able
sessions.

## Approach

Local-only CLI. Parse official export ZIP/JSON (plus common community
Perplexity dumps). Normalize to one archive. Write:

1. `~/.inlet/harbor/` — markdown library + `archive.json` + viewer
2. Grok sessions under that harbor cwd (`summary.json` + `updates.jsonl` + `chat_history.jsonl`)
3. `~/.grok/memory/` notes so Grok can recall imported context

No live scraping. No cloud upload. Re-import is idempotent (stable IDs).

## Files

- `src/inlet/model.py` — archive types
- `src/inlet/detect.py` — provider sniff
- `src/inlet/parsers/*` — one parser per provider
- `src/inlet/writers/*` — harbor, grok sessions, memory, viewer
- `src/inlet/cli.py` — detect / preview / import / list / serve / doctor
- `tests/` — fixtures + parser/writer proofs

## Tests

`uv run pytest`

## Verify

`uv run pytest && uv run ruff check src tests && uv run inlet --help`

## Out of scope

Browser extensions, grok.com cloud inject, paid sync, scraping logged-in sites.
