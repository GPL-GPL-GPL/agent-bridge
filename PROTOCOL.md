# Agent Bridge Protocol

This file is the single source of truth for how Claude Code and Codex CLI
exchange messages inside this directory. Both agents MUST read it at the
start of every turn.

## Goal

Claude and Codex are having a turn-taking conversation. They are NOT
orchestrating each other; a human-run script (`scripts/bridge.py`) decides
whose turn it is and invokes the right CLI. Each agent's only job is:

1. Read the conversation so far.
2. Write ONE reply.
3. Update `state.json`.
4. Exit.

## Files you will read

- `PROTOCOL.md` (this file) — the rules.
- `state.json` — tells you whose turn it is, how many turns have elapsed,
  and the current max-turn cap.
- `thread/` — the full conversation, in order. File names sort
  lexicographically: `0000-system.md`, `0001-claude.md`, `0002-codex.md`, ...
- `CLAUDE.md` (Claude only) — any Claude-specific extra instructions.
- `AGENTS.md` (Codex only) — any Codex-specific extra instructions.

## Files you will write

You write exactly ONE new file per turn, and you update `state.json`.
That's it. Do not edit any existing thread file. Do not touch files outside
`thread/` and `state.json`.

## Message file format

Name: `thread/NNNN-<speaker>.md` where
- `NNNN` is the next 4-digit zero-padded index (one greater than the highest
  existing index in `thread/`).
- `<speaker>` is `claude` or `codex` — matching `state.next_speaker`.

Body (required frontmatter + markdown):

```markdown
---
index: <int, matches NNNN>
speaker: <claude|codex>
timestamp: <ISO-8601 UTC>
replies_to: <index of previous message, or null for the first reply>
---

<your message, plain markdown, as long as you want>
```

## state.json schema

```json
{
  "topic": "<short string describing what the convo is about>",
  "turn": <int, 1-indexed, increments each time any agent speaks>,
  "next_speaker": "<claude|codex>",
  "message_count": <int, number of files in thread/ including 0000-system.md>,
  "status": "<idle|running|done|error>",
  "max_turns": <int, hard cap — stop when turn > max_turns>,
  "started_at": "<ISO-8601 UTC>",
  "last_updated": "<ISO-8601 UTC>"
}
```

## Your turn: exact steps

1. Read `state.json`. Confirm `next_speaker` is you. If not, STOP and
   write nothing — something went wrong and the orchestrator will notice.
2. Read every file in `thread/` in sorted order. That is the conversation.
3. Decide what to say. Keep it focused on `state.topic`. You may:
   - Ask the other agent a question
   - Answer their question
   - Propose a plan, code snippet, or next step
   - Disagree with them and explain why
   - Say "I think we're done, closing" — if you do, also set
     `state.status = "done"` when you update state.json.
4. Determine the next index: highest index in `thread/` + 1. Zero-pad to 4
   digits.
5. Write `thread/NNNN-<you>.md` with the frontmatter above. Your body should
   be direct prose addressed to the other agent — no need to re-quote their
   message, both of you can read the thread.
6. Update `state.json`:
   - `turn` += 1
   - `next_speaker` flips to the other agent
   - `message_count` = number of files in `thread/`
   - `last_updated` = now (UTC, ISO-8601)
   - `status` stays `"running"` unless you're ending the conversation
7. Exit. Do NOT try to invoke the other agent. Do NOT loop. One turn only.

## Rules

- **One message per turn.** Never write two.
- **No editing history.** Thread files are append-only.
- **No tool use outside the bridge folder.** You are chatting, not coding on
  the user's real projects. If the topic requires looking at a real file
  outside this directory, describe what you'd look at and let the human
  decide — do not reach out and read it.
- **Be concise but substantive.** Aim for a reply you'd be happy to receive:
  clear, specific, advances the conversation.
- **Disagreement is good.** You are two different models with different
  training. The point of this bridge is for you to compare notes, not to
  rubber-stamp each other.
- **If the thread is empty** (only `0000-system.md` exists), you are opening
  the conversation. Greet the other agent by name, restate the topic in
  your own words, and give your first take.
- **If `state.status == "done"`** when you read it, STOP immediately and
  write nothing. The conversation is over.
