# Orrery

**A live solar-system view of your AI coding agents.** Every project is a planet, Codex, Claude and Gemini sessions are moons, sub-agents orbit as drones, and light flows from you (the sun) to whatever an agent is working on right now.

[![Orrery demo](docs/screenshot.jpg)](docs/demo.mp4)

▶ [Watch the demo video (66 s)](docs/demo.mp4) · [Türkçe](README.tr.md)

Orrery reads the session logs that coding agents already write on your machine. There is nothing to install in your projects, and nothing leaves your computer.

## Quick start
Requires Python 3.9+ (standard library only, no `pip install`).

```
python server.py            # opens http://localhost:4747
```

On Windows you can double-click `start.bat` instead. The map stays live as long as the console window is open. If `server.py` changes, restart it; if only the page changed, a refresh is enough.

## What you see
- **The sun (you) and the planets:** every project is a planet. Recently active projects sit closer to the sun.
- **Light beams:** particles and light flow from the sun only to projects an agent is working on right now. Orange is Claude, blue is Codex, purple is Gemini. Drag a planet and the beam scatters like a cloud, then forms again.
- **Token disk:** the particles orbiting a planet are the tokens spent on that project.
- **Moons and ships:** moons are sessions, the ship is the agent running right now.
- **The sun reacts:** it gets more active the more agents are working, and sends out a shockwave in the agent's color on every new event.
- **Bottom bar:** activity over the last 24 hours, today's tokens and the latest events.
- **Project panel:** git status (branch, uncommitted changes, unpushed commits), open PRs and CI, sessions (click to copy the session ID), sub-agents, recently changed files, most edited folders, timeline, plus "Open folder" and "Open in VS Code".

## Features
- **Needs your answer:** when Codex stops to ask you something, the planet flashes with yellow rings, the list says "waiting for you" and you get a notification (a Windows notification too if "Notify" is on).
- **Stuck detection:** a running task is flagged with a dashed red ring if there have been no log entries for 8 minutes, no file changes for 25 minutes, or 8+ failing commands.
- **Sub-agents:** Codex `thread_spawn` sub-agents and Claude Code sub-agents orbit their parent project with their names and roles.
- **File-change attribution:** project folders are watched, and edits Codex did not make are shown separately as "Claude or you". This is how work done through claude.ai chats shows up.
- **Day replay:** "Replay" plays back the last 24 hours. Use the slider to jump to any time.
- **Weekly report:** active time, requests, finished tasks, edits, commits and tokens per project for the last 7 days. Can be copied as Markdown.
- **GitHub:** if the `gh` CLI is installed and signed in, open PRs and the latest CI result appear in the panel.
- **Give Codex a task:** a prompt typed into the panel starts `codex exec --full-auto` in that project's folder. Requires the Codex CLI (`npm i -g @openai/codex`, then `codex login`). Output is written to `~/.orrery/tasks`.
- **Gemini:** Antigravity conversations (IDE and CLI) and Gemini CLI sessions show up as a third agent in purple, with sub-agents. Antigravity does not store token counts in a readable form, so Gemini tokens only appear for Gemini CLI. File changes made during a Gemini session in that project folder are attributed to Gemini.
- **claude.ai work:** claude.ai chats leave no files on your computer, so Orrery has two ways to show them:
  - **Browser script (automatic):** install [Tampermonkey](https://www.tampermonkey.net/), then open http://localhost:4747/orrery.user.js (or click "Browser script for claude.ai" in the left panel). While Claude is writing in a claude.ai chat, the script tells Orrery. It sends only the chat title, its address and whether Claude is writing, and only to your own computer. Chats appear under "Open on claude.ai" in the left panel; link one to a project once and it lights that planet up from then on. Chats whose title matches one in `claude_chats.json` are linked automatically.
  - **Manual:** in a project's panel, press "I'm working with Claude". The planet stays live with Claude until you press it again (at most 3 hours).
- **Deep space:** real James Webb Space Telescope images (Carina Nebula's Cosmic Cliffs, the Southern Ring Nebula, Stephan's Quintet and the SMACS 0723 deep field) sit far behind the system with parallax; hover one for its name. A black hole bends everything behind it with gravitational lensing, and the projects you hide from the map orbit it (click it to open the hidden list). Comets fall through the system with tails pointing away from the sun, asteroids are lit, tumbling rocks, and shooting stars cross the background now and then. Illustrated deep-sky objects add variety: spiral and elliptical galaxies, globular clusters, supernova remnants, a pulsar and binary stars (their tooltips say they are illustrations, so they don't get mixed up with the real images).
- **Planet types:** gas giants, rocky, earth-like, ice, lava and desert worlds; some giants carry Saturn-like rings with the planet's shadow on them. Each project keeps its type.
- **Feel:** new events hit their planet (it squashes, sparks fly, its atmosphere flares), the screen shakes softly on big moments, dragged planets stretch with their speed, flow particles spark when they arrive, and active planets light up cities on their night side. Shake and stretch turn off when your system asks for reduced motion.
- **Choose planets:** pick which projects appear on the map from the left panel.
- **Languages:** English, Turkish, German, Spanish and French. Switch from the selector in the left panel; the choice is remembered. On first launch the browser language is used.

## Keyboard
`/` search · `1`-`9` open a project from the list · `Esc` close · drag planets anywhere you like.

## Data sources
| Source | Path |
| --- | --- |
| Codex | `~/.codex/sessions/**/rollout-*.jsonl(.zst)` |
| Claude Code | `~/.claude/projects/*/*.jsonl` and `*/subagents/*.jsonl` |
| Gemini (Antigravity IDE and CLI) | `~/.gemini/antigravity/conversation_summaries.db` and `~/.gemini/antigravity-cli/conversation_summaries.db` (read-only) |
| Gemini CLI | `~/.gemini/tmp/*/chats/session-*.json(l)` |
| claude.ai chats | not stored locally: the browser script, the manual button, or `claude_chats.json` |

Logs are only read: nothing is modified and nothing is sent anywhere. New lines are read incrementally every few seconds. The server binds to `127.0.0.1` only, and actions that open folders or start tasks require a custom header, so other websites cannot trigger them.

## Configuration
Personal settings are read from `~/.orrery/` first, then from the program folder. Start from the `*.example.json` files:

- `projects.json`: maps folder names to project names. Add an entry if a project is grouped wrongly.
- `chat_links.json`: claude.ai chats you linked to projects from the left panel (created automatically).
- `claude_chats.json`: which project each claude.ai chat belongs to. Use `paths` to give chat-only projects a folder.
- `zst_cache.json`: summaries of old sessions that Codex has compressed (created automatically).

These files are in `.gitignore`. Rendering uses WebGL (`fx.js`, with three.js in `vendor/`). If it stutters, switch to light mode from the bottom bar; slow machines switch automatically.

## Run in the background (Windows)
- `otomatik_baslat_ac.bat`: starts Orrery now and on every login, without a window. Open the map at http://localhost:4747.
- `otomatik_baslat_kapat.bat`: turns autostart off.
- `durdur.bat`: stops the background Orrery.
- `start.bat`: if Orrery is already running, it only opens the browser.

## Credits
Space images: NASA, ESA, CSA, STScI (see `assets/space/CREDITS.md`).

## Demo video sounds
All CC0: sound effects from [wyzowl/sfx-kit](https://github.com/wyzowl/sfx-kit), music "Galaxies on Fire" by John Bartmann.

## License
MIT
