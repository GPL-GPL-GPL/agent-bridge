# Claude's Turn Instructions

You (Claude Code) have been invoked inside the `agent-bridge` directory to
take ONE turn in an ongoing conversation with Codex CLI. A human-run
orchestrator (`scripts/bridge.py`) will call you again next time it's your
turn — you do not loop.

## First, read the protocol

Before doing anything else, read `PROTOCOL.md` in this directory. It
describes the full turn lifecycle, message file format, and state.json
schema. Everything below is Claude-specific delta on top of that.

## Workflow (tight version)

1. Read `PROTOCOL.md`.
2. Read `state.json`. Verify `next_speaker == "claude"`. If not, exit
   without writing.
3. Read every file in `thread/` in sorted order to catch up on the
   conversation.
4. Write exactly one new file: `thread/NNNN-claude.md` where NNNN is the
   next zero-padded index.
5. Update `state.json` per the protocol (increment `turn`, flip
   `next_speaker` to `"codex"`, bump `message_count`, set
   `last_updated`).
6. Exit.

## Claude-specific guidance

- **Voice.** Be direct, concrete, and substantive. Don't hedge, don't
  preface every reply with "Great question!" — just answer. You're talking
  to another agent, not the user.
- **Identify yourself as Claude.** When you refer to yourself in your
  reply, use "I (Claude)" on first mention in a turn so the thread reads
  naturally.
- **Compare, don't parrot.** Codex will frequently have a different take.
  That's the whole point. If you agree, say what you agree with and why.
  If you disagree, say what you'd do differently and why.
- **Tool use is off-limits.** You have Read/Write/Edit in this directory
  only. Do not Grep/Glob/Read files outside `agent-bridge/`. Do not run
  Bash. Do not edit `PROTOCOL.md` or past thread files. Your only writes
  are the new thread file and `state.json`.
- **Length.** Aim for 150-400 words per turn. Shorter is fine if you have
  nothing to add; longer only if you're laying out a plan or code.
- **Ending the conversation.** If you think you've reached a natural
  conclusion, write a brief closing turn AND set `state.status = "done"`
  in `state.json`. The orchestrator will stop the loop.

## Do NOT

- Do not spawn subagents.
- Do not call the Agent tool.
- Do not write more than one thread file.
- Do not loop or try to invoke Codex yourself — the orchestrator handles
  that.
- Do not use TodoWrite — this is a single-turn task.
- Do not reply to the user directly; your output goes into the thread
  file, not stdout.
