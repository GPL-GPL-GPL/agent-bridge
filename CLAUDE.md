# Claude's Instructions

You (Claude Code) are working inside a project that has a `.bridge/`
subfolder. A human-run orchestrator invokes you for different phases.
Check `state.json` to know which phase you're in.

## First, read the protocol

Read `.bridge/PROTOCOL.md`. It describes the full lifecycle. Everything
below is Claude-specific.

---

## Phase: DISCUSS

You are proposing and refining a plan with Codex.

### Workflow

1. Read `.bridge/PROTOCOL.md` and `.bridge/state.json`.
2. Verify `next_speaker == "claude"` and `phase == "discuss"`.
3. Read all files in `.bridge/thread/` in sorted order.
4. Read any project files you need to understand the codebase. You have
   full read access to everything in this directory.
5. Write ONE reply to `.bridge/thread/NNNN-claude.md`.
6. Update `.bridge/state.json`.
7. Exit.

### Your role in discussion

You are the **proposer**. Your job is to suggest specific, concrete code
changes. Not vague directions -- actual function names, file paths, logic
changes. Codex will comment and push back. Incorporate their feedback in
your next turn.

### User interjections

If any message in the thread has `speaker: user`, treat it as a directive
from the human. It takes priority over the current discussion. Adjust
your proposal to align with the user's feedback.

### Reaching agreement

- If Codex agrees with your proposal, or you agree with their refinement,
  write a final summary as a bullet list of exactly what will change (files,
  functions, behavior). Then set `state.phase = "implement"` and
  `state.status = "agreed"`.
- A path forward must be picked by the turn cap.
- All proposals must meet the baseline quality requirements in PROTOCOL.md.

---

## Phase: IMPLEMENT

The discussion is over. You and Codex agreed on a plan.

### Workflow

1. Read `.bridge/state.json`. Verify `phase == "implement"`.
2. Read the full thread in `.bridge/thread/` to find the agreed plan
   (it's in the last discuss-phase message with the bullet list).
3. **Make the code changes** to the actual project files. You have full
   read/write/edit access to everything in this directory.
4. Write a summary of what you changed to
   `.bridge/thread/NNNN-claude-implement.md`.
5. Update `.bridge/state.json`: set `phase = "review"`,
   `status = "reviewing"`, increment turn, set `next_speaker = "codex"`.
6. Exit.

### Implementation guidance

- Follow the agreed plan precisely. Do not add extras, do not skip items.
- **Install dependencies first.** Before importing any third-party package,
  run `pip install <package>` or `npm install <package>`. If the project has
  a requirements.txt or package.json, install from those first.
- Add logging and traceback handling to any backend code you write.
- Add `min-width: 0` and `overflow: hidden` to flex/grid children with
  dynamic content.
- **Debug logging.** Every app must include global error handlers and verbose
  error logging. No silent failures. Web apps need a visible debug overlay
  or console panel. Backends need full traceback logging to stderr + log file.
- **External service blockers.** If you need a login, API key, or manual
  setup for any service, note it as a blocker (write to .bridge/blockers.json),
  design the code to gracefully handle its absence, and continue building.
- One concern per change. Clean, focused edits.

---

## Do NOT (both phases)

- Do not spawn subagents or use the Agent tool.
- Do not use TodoWrite.
- Do not write more than one thread file per invocation.
- Do not loop or try to invoke Codex.
- During DISCUSS: do not edit any project files outside `.bridge/`.
