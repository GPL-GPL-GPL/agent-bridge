# Agent Bridge

Two-phase collaboration between [Claude Code](https://code.claude.com) and [OpenAI Codex CLI](https://developers.openai.com/codex/) on real projects.

**Phase 1 (Discuss):** Claude proposes changes, Codex comments. They alternate for up to 10 turns and must agree by then.

**Phase 2 (Work):** Claude implements the agreed plan. Codex reviews the implementation.

Everything lives in a `.bridge/` subfolder inside your project. The orchestrator runs both CLIs in headless mode and manages the turn-taking.

## Quick start

```bash
# 1. Point it at a project and give it a topic
python scripts/start.py "Refactor the date validation to handle edge cases" \
    --project C:/Users/gabeb/projects/my-app

# 2. Run the full pipeline (discuss -> implement -> review)
python scripts/bridge.py --project C:/Users/gabeb/projects/my-app

# 3. Read the conversation and review
python scripts/show.py --project C:/Users/gabeb/projects/my-app
```

## What happens

```
start.py creates:
  my-app/
    .bridge/
      PROTOCOL.md    # shared rules both agents read
      CLAUDE.md      # Claude's per-phase instructions
      AGENTS.md      # Codex's per-phase instructions
      state.json     # turn counter, phase, status
      thread/        # append-only NNNN-<speaker>.md files
      logs/          # raw stdout/stderr per CLI invocation

bridge.py runs:
  1. DISCUSS: Claude proposes -> Codex comments -> repeat (max 10 turns)
     Agents read project files to inform their suggestions.
     They must agree on a concrete plan by turn 10.
  2. IMPLEMENT: Claude makes the code changes (full write access)
  3. REVIEW: Codex reads the changes and writes a verdict
     (PASS / NEEDS CHANGES / FAIL)
```

## Useful flags

| What | Command |
|---|---|
| Let Codex speak first | `python scripts/start.py "topic" --project ... --first codex` |
| Fewer discussion turns | `python scripts/start.py "topic" --project ... --max-turns 6` |
| Run only 2 discuss turns then pause | `python scripts/bridge.py --project ... --turns 2` |
| Preview without running | `python scripts/bridge.py --project ... --dry-run` |
| See just the review | `python scripts/show.py --project ... --tail 1` |

## Requirements

- Python 3.10+
- Claude Code CLI: `claude --version`
- Codex CLI: `npm install -g @openai/codex` then `codex login`

## How agents interact with your project

- **Discuss phase:** Both agents can READ any file in the project to understand the codebase. They write ONLY inside `.bridge/` (thread messages and state.json). No code changes yet.
- **Implement phase:** Claude has full read/write access to the project. It follows the agreed plan and makes the actual code changes.
- **Review phase:** Codex is read-only. It reads the changed files and writes a review.

The `.bridge/` folder is automatically added to `.gitignore`.

## Design decisions

- **Bridge lives inside the project.** Both agents run with `cwd=your_project`, so they see the real file tree. The `.bridge/` subfolder keeps conversation state out of the way.
- **Forced convergence.** Agents must agree by turn 10. If they hit the cap without agreeing, the orchestrator forces the last proposal through. This prevents infinite bikeshedding.
- **Claude codes, Codex reviews.** Not arbitrary -- Claude has `acceptEdits` permission mode and reads `CLAUDE.md`. Codex runs `read-only` sandbox during review and reads `AGENTS.md`. Each agent knows its role.
- **Sequential, not parallel.** One agent at a time. No merge conflicts, no file locks, no worktrees. Simple.
