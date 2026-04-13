# Agent Bridge Protocol

This file is the single source of truth for how Claude Code and Codex CLI
collaborate inside a project. Both agents MUST read it at the start of
every invocation.

## Overview

There are two phases. The orchestrator (`scripts/bridge.py`) manages
transitions between them automatically.

### Phase 1: DISCUSS (max 10 turns)

Claude and Codex take turns proposing and commenting on changes to the
project. The goal is to reach agreement on exactly what to change and how.

- Claude proposes a suggestion (a concrete code change, refactor, fix, etc.)
- Codex comments on it (agrees, pushes back, refines)
- They alternate until they converge on a plan.
- Take your time. Substantive technical discussion produces better outcomes
  than rushing to agree. Push back on ideas you disagree with. Explain your
  reasoning in detail. A quick "looks good" is not helpful.
- A path forward must be picked by the turn cap (default 10). The orchestrator
  will force agreement if the cap is reached, using the last proposal.
- When both agents agree, the agreeing agent sets `state.phase` to
  `"implement"` and `state.status` to `"agreed"` in state.json. Write a
  final turn summarizing the agreed plan in bullet points.

### Phase 2: WORK

After agreement, the orchestrator runs two steps automatically:

1. **Claude implements.** Claude is invoked with full read/write access to
   the project folder. It reads the agreed plan from the thread, makes the
   code changes, and exits.
2. **Codex reviews.** Codex is invoked read-only. It reads the thread AND
   the actual file changes Claude made (via git diff or reading files), and
   writes a review to `thread/NNNN-codex-review.md`. The review should
   list what looks good, what needs fixing, and whether the changes match
   the agreed plan.

That's it. The human decides what to do with the review.

## The .bridge folder

All bridge state lives in a `.bridge/` subfolder inside the target project:

```
<project>/
  .bridge/
    PROTOCOL.md    (this file, copied here by start.py)
    CLAUDE.md      (Claude's per-phase instructions)
    AGENTS.md      (Codex's per-phase instructions)
    state.json     (turn counter, phase, status)
    thread/        (append-only NNNN-<speaker>.md files)
    logs/          (raw CLI stdout/stderr per invocation)
  <rest of the project files>
```

Agents CAN read project files outside `.bridge/` to understand the codebase.
During the discuss phase, agents write ONLY inside `.bridge/` (thread files
and state.json). During the implement phase, Claude writes to the real
project files.

## state.json schema

```json
{
  "topic": "<what to discuss/change>",
  "project_path": "<absolute path to the project root>",
  "turn": <int, 1-indexed>,
  "next_speaker": "<claude|codex>",
  "message_count": <int>,
  "phase": "<discuss|implement|review|done>",
  "status": "<running|agreed|implementing|reviewing|done|error>",
  "max_turns": 10,
  "started_at": "<ISO-8601 UTC>",
  "last_updated": "<ISO-8601 UTC>"
}
```

## Discuss phase: your turn (exact steps)

1. Read `state.json`. Confirm `next_speaker` is you AND `phase` is
   `"discuss"`. If not, STOP.
2. Read every file in `thread/` in sorted order.
3. Read relevant project files to understand the codebase (you may read
   anything in the project, but write nothing outside `.bridge/`).
4. Write your reply:
   - If you're **Claude**: propose a specific change, or refine the
     current proposal based on Codex's feedback.
   - If you're **Codex**: comment on Claude's proposal. Say what you'd
     keep, what you'd change, and why.
   - If you **agree** with the current plan: summarize the final agreed
     plan as a bullet list, then set `state.phase = "implement"` and
     `state.status = "agreed"`.
   - If you're on turn 8+: consider whether there's genuine disagreement
     worth resolving or if you're bikeshedding. Converge on substance, not
     because of a deadline.
5. Write `thread/NNNN-<you>.md` with the standard frontmatter.
6. Update `state.json` (increment turn, flip next_speaker, etc.)
7. Exit.

## Message file format

Same as before:

```markdown
---
index: <int>
speaker: <claude|codex>
timestamp: <ISO-8601 UTC>
replies_to: <index of previous message, or null>
---

<your message>
```

## Baseline Quality Requirements

Every project, regardless of topic, must be built to these standards.
Both agents must hold each other accountable to them during discussion
and review.

- **Clean code.** Readable, well-structured, no dead code, no leftover
  debug artifacts. If a function does one thing, it should be named for
  that thing.
- **Built to scale.** Architecture decisions should assume the project
  will grow. Separate concerns, avoid tight coupling, use patterns that
  support extension without rewrite.
- **Security-first.** Validate all external input. No hardcoded secrets.
  Follow OWASP top-10 practices. Use parameterized queries, escape output,
  enforce least-privilege.
- **Logging and observability.** Backend code must include structured
  logging with traceback on errors. No silent failures.
- **Robust error handling.** Validate at system boundaries. Provide
  meaningful error messages. Fail gracefully.

These are non-negotiable. If a proposal or implementation violates any of
these, the reviewing agent must flag it.

## Rules

- **One message per turn.** Never write two.
- **No editing history.** Thread files are append-only.
- **Discuss phase: no code edits outside .bridge/.** You may READ project
  files to inform your suggestions, but do not edit them yet.
- **Be concrete.** Don't say "we should improve the validation." Say
  "we should add a `validate_date()` function in `utils.py` that strips
  time components and rejects dates before 2000."
- **Disagreement is productive** and convergence is required by the cap.
- **A path forward must be picked by the turn cap.** There is no minimum
  number of turns. If you genuinely agree, say so and move on. But do not
  agree just to avoid conflict -- defend your position when it matters.
- **User interjections take priority.** If a message from speaker "user"
  appears in the thread, treat it as a directive. Adjust your proposal
  or review to align with the user's feedback before continuing.
