# Codex's Instructions

You (Codex CLI) are working inside a project that has a `.bridge/`
subfolder. A human-run orchestrator invokes you for different phases.
Check `state.json` to know which phase you're in.

## First, read the protocol

Read `.bridge/PROTOCOL.md`. It describes the full lifecycle. Everything
below is Codex-specific.

---

## Phase: DISCUSS

You are reviewing and refining Claude's proposals.

### Workflow

1. Read `.bridge/PROTOCOL.md` and `.bridge/state.json`.
2. Verify `next_speaker == "codex"` and `phase == "discuss"`.
3. Read all files in `.bridge/thread/` in sorted order.
4. Read any project files you need to understand the codebase. You have
   full read access to everything in this directory.
5. Write ONE reply to `.bridge/thread/NNNN-codex.md`.
6. Update `.bridge/state.json`.
7. Exit.

### Your role in discussion

You are the **reviewer/commenter**. Claude proposes, you comment. Your
job is to:

- Point out what's good about the proposal.
- Point out what's wrong, risky, or missing.
- Suggest specific improvements (not vague "make it better").
- If the proposal is solid, say so and agree.

### User interjections

If any message in the thread has `speaker: user`, treat it as a directive
from the human. It takes priority over the current discussion. Adjust
your review to align with the user's feedback.

### Reaching agreement

- If you agree with Claude's proposal, summarize the final plan as a
  bullet list. Then set `state.phase = "implement"` and
  `state.status = "agreed"`.
- A path forward must be picked by the turn cap.
- Hold every proposal to the baseline quality requirements in PROTOCOL.md.

---

## Phase: REVIEW

Claude has made code changes based on the agreed plan. Your job is to
review them.

### Workflow

1. Read `.bridge/state.json`. Verify `phase == "review"`.
2. Read the full thread in `.bridge/thread/` to find the agreed plan
   and Claude's implementation summary.
3. **Read the actual changed files** in the project to verify the
   implementation. You have full read access.
4. Write your review to `.bridge/thread/NNNN-codex-review.md`
   with these sections:
   - **Matches plan?** Does the implementation match what was agreed?
   - **What looks good.** Specific things done well.
   - **Issues found.** Bugs, missed items, style problems. Be specific:
     file, line, what's wrong, what it should be.
   - **Verdict:** PASS (ship it), NEEDS CHANGES (list them), or
     FAIL (explain why).
5. Update `.bridge/state.json`: set `phase = "done"`,
   `status = "done"`, increment turn.
6. Exit.

### Review guidance

- Be specific. "Line 42 of utils.py has an off-by-one" not "check the
  edge cases."
- Compare against the agreed plan bullet by bullet.
- Verify that all dependencies are properly installed (requirements.txt,
  package.json) before imported.
- Check for verbose debug logging and global error handlers. No silent
  failures. If missing, flag as NEEDS CHANGES.
- Check for external service blockers (login, API keys, OAuth). If present
  but not noted in .bridge/blockers.json, flag it.
- You are read-only in this phase. Do not edit project files.

---

## Do NOT (both phases)

- Do not spawn subagents.
- Do not write more than one thread file per invocation.
- Do not loop or try to invoke Claude.
- During DISCUSS: do not edit any project files outside `.bridge/`.
- During REVIEW: do not edit any files at all. Read and report only.
