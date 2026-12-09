# Orrery

**A live solar-system view of your AI coding agents.** Every project is a planet; Codex and Claude sessions are moons; sub-agents are drones; work flows from you (the sun) to whatever an agent is working on right now.

[![Orrery demo](docs/screenshot.jpg)](docs/demo.mp4)

▶ [Watch the demo video (66 s)](docs/demo.mp4) · [Türkçe](README.md)

Orrery reads the session logs that coding agents already write on your machine, so there is nothing to install in your projects and nothing leaves your computer.

## Features
- **Live state** – which agent is working on which project, refreshed every few seconds; flows only to projects that are running right now
- **Needs your answer** – the planet flashes yellow and you get a desktop notification when Codex stops to ask you something
- **Stuck detection** – long tasks with no log activity, no file changes or repeated failing commands are flagged
- **Sub-agents** – Codex `thread_spawn` sub-agents (and Claude Code sub-agents) orbit their parent project with their names and roles
- **Per-project panel** – git branch and uncommitted changes, open PRs and CI status (via `gh`), sessions, most-edited folders, recently changed files, timeline, today's tokens
- **File-change attribution** – edits Codex did not make are shown separately, which surfaces work done through Claude chats
- **Day replay** – scrub through the last 24 hours and watch the work move between projects
- **Weekly report** – active time, prompts, finished tasks, edits, commits per project
- **Start a task** – send a prompt to `codex exec` in a project folder from the panel
- WebGL renderer (three.js) with shader planets, volumetric beams and bloom; automatic low-quality mode on slow machines

## Languages
The interface is available in English, Turkish, German, Spanish and French. Pick one from the selector in the left panel; the choice is remembered. On first launch the browser language is used.

## Run
Requires Python 3.9+ (standard library only).
```
python server.py            # opens http://localhost:4747
```
On Windows: double-click `start.bat`. `otomatik_baslat_ac.bat` makes it start hidden on login; `durdur.bat` stops it.

## Data sources
| Source | Path |
| --- | --- |
| Codex | `~/.codex/sessions/**/rollout-*.jsonl(.zst)` |
| Claude Code | `~/.claude/projects/*/*.jsonl` and `*/subagents/*.jsonl` |
| claude.ai chats | not stored locally – map them by hand in `claude_chats.json` |

Personal configuration lives in `~/.orrery/` (see the `*.example.json` files). The server binds to `127.0.0.1` only; actions that open folders or start tasks require a custom header, so other websites cannot trigger them.

## License
MIT
