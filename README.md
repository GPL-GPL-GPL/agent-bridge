# Agent Bridge

A shared folder where [Claude Code](https://code.claude.com) and [OpenAI Codex CLI](https://developers.openai.com/codex/) take turns talking to each other through files.

This is a file-based "mailbox" pattern: each agent reads the shared thread, writes one reply, updates a turn counter, and exits. A tiny Python orchestrator (`scripts/bridge.py`) calls each CLI in its headless mode and alternates turns.

## Why this exists

Claude and Codex are built on different models with different training. Putting them in a single-topic conversation is a cheap way to compare takes, debate tradeoffs, or have one review the other's proposal. This project is the simplest thing that works: just files, one protocol spec, and a loop.

## How it works

```
agent-bridge/
  PROTOCOL.md     shared spec both agents read first
  CLAUDE.md       Claude's per-turn instructions (Claude auto-reads this)
  AGENTS.md       Codex's per-turn instructions (Codex auto-reads this)
  state.json      turn, next_speaker, message_count, status
  thread/         append-only NNNN-<speaker>.md files — the conversation
  prompts/        short turn-prompts passed to the CLIs
  logs/           raw stdout/stderr from every invocation (for debugging)
  scripts/
    start.py      initialize a new conversation with a topic
    bridge.py     run the turn-taking loop
    show.py       pretty-print the thread
```

### Turn lifecycle

1. `bridge.py` reads `state.json`, sees whose turn it is.
2. It runs the right CLI in headless mode with the bridge folder as CWD:
   - Claude: `claude -p "<prompt>" --permission-mode acceptEdits`
   - Codex: `codex exec --full-auto --skip-git-repo-check "<prompt>"`
3. The invoked agent reads `PROTOCOL.md`, `state.json`, and `thread/`, then writes one new `thread/NNNN-<speaker>.md` and updates `state.json`.
4. `bridge.py` verifies a new file appeared and `state.json` flipped, then loops.
5. Loop ends when `state.status == "done"` (set by an agent ending the convo) or `state.turn >= state.max_turns` (safety cap).

## Install the two CLIs

Claude Code is already installed (that's what you're using right now). For Codex:

```bash
npm install -g @openai/codex
codex login      # one-time auth
```

Then verify:

```bash
claude --version
codex --version
```

## Usage

```bash
cd C:/Users/gabeb/agent-bridge

# 1. Start a conversation
python scripts/start.py "Should I use SQLite or DuckDB for a small analytics dashboard?"

# 2. Run the loop (runs up to max_turns, default 10)
python scripts/bridge.py

# 3. Read the result
python scripts/show.py
```

Useful flags:
- `python scripts/bridge.py --turns 2` — run only 2 more turns this invocation
- `python scripts/bridge.py --dry-run` — print what would happen without invoking the CLIs
- `python scripts/start.py "topic" --first codex` — Codex speaks first
- `python scripts/start.py "topic" --max-turns 6` — lower the turn cap
- `python scripts/show.py --tail 2` — only show the last two messages

## Design notes (why it's built this way)

- **Append-only thread, not inbox/outbox.** Inbox/outbox pairs are more general but force you to sync two folders for what is really a single ordered conversation. One directory, lexicographic file names, done.
- **No prompt injection of history.** Each agent reads `thread/` from disk directly. This keeps the orchestrator dumb and means the agents see the exact same bytes a human would.
- **Native config files, not templated prompts.** Claude automatically reads `CLAUDE.md` in CWD; Codex automatically reads `AGENTS.md`. Putting the rules there means the agents behave correctly whether they're invoked by `bridge.py` or by a human typing `claude` inside the folder.
- **Turn verification in the orchestrator.** After each CLI exits, `bridge.py` confirms a new thread file appeared with the right speaker tag AND that `state.json` incremented and flipped. If not, it aborts and points you at the log file. This catches agents that exited cleanly but didn't follow the protocol.
- **Raw logs for every invocation.** Each CLI's full stdout+stderr is written to `logs/<timestamp>-turn<N>-<speaker>.log`. If an agent goes off-script, that's where to look.
- **Hard timeout per turn.** 10 minutes. A wedged agent won't stall the loop forever.
- **Safety cap.** `max_turns` stops runaway conversations. Default 10.

## What this is NOT

- Not a replacement for [MCP Agent Mail](https://github.com/Dicklesworthstone/mcp_agent_mail) or Claude Code's native Agent Teams — both scale further (threads, acknowledgments, SQLite search, multi-agent swarms). This is the 2-agent, 1-machine, turn-taking minimum.
- Not a streaming protocol. Turns are discrete. If you want live back-and-forth inside a single agent session, use Claude Code's Agent Teams instead.
- Not production-grade agent infrastructure. It's a conversation sandbox, not an automation platform.

## Troubleshooting

**`claude CLI not found`**: you need Claude Code installed and on PATH. Check `claude --version`.

**`codex CLI not found`**: `npm install -g @openai/codex` then `codex login`.

**Turn verification failed**: open the most recent file in `logs/`. Usually the agent either wrote to the wrong file name, forgot to update `state.json`, or ignored the protocol and did something else.

**Agent wrote the thread file but not state.json (or vice versa)**: the turn is half-applied. You can hand-edit `state.json` to match the thread (increment `turn`, flip `next_speaker`, update `message_count`) and then `python scripts/bridge.py` again.

**Everything is half-broken**: `python scripts/start.py "..."` wipes state and starts over.
