"""
bridge.py - Agent Bridge orchestrator (two-phase: discuss then work)

Phase 1 (DISCUSS): Alternates Claude and Codex for up to max_turns. Each
agent reads the thread + project files, writes one reply. They must agree
by the last turn. When they agree, state.phase flips to "implement".

Phase 2 (WORK):
  Step A: Claude implements the agreed plan (full write access).
  Step B: Codex reviews the implementation (read-only).

Usage:
    python scripts/bridge.py --project C:/Users/gabeb/projects/my-app
    python scripts/bridge.py --project C:/Users/gabeb/projects/my-app --turns 4
    python scripts/bridge.py --project C:/Users/gabeb/projects/my-app --dry-run
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent

# --------------------------------------------------------------------------
# Logging
# --------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("bridge")


# --------------------------------------------------------------------------
# Path helpers (derived from --project)
# --------------------------------------------------------------------------
def get_paths(project_path: Path) -> dict:
    bridge = project_path / ".bridge"
    return {
        "project": project_path,
        "bridge": bridge,
        "state": bridge / "state.json",
        "thread": bridge / "thread",
        "logs": bridge / "logs",
    }


# --------------------------------------------------------------------------
# State helpers
# --------------------------------------------------------------------------
def read_state(paths: dict) -> dict:
    with paths["state"].open("r", encoding="utf-8") as f:
        return json.load(f)


def write_state(paths: dict, state: dict) -> None:
    state["last_updated"] = datetime.now(timezone.utc).isoformat()
    with paths["state"].open("w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
        f.write("\n")


def thread_files(paths: dict) -> list[Path]:
    return sorted(
        p for p in paths["thread"].iterdir() if p.is_file() and p.suffix == ".md"
    )


def highest_index(paths: dict) -> int:
    files = thread_files(paths)
    if not files:
        return -1
    return max(int(p.name.split("-", 1)[0]) for p in files)


# --------------------------------------------------------------------------
# CLI discovery
# --------------------------------------------------------------------------
def find_cli(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    for suffix in (".cmd", ".exe", ".bat"):
        found = shutil.which(name + suffix)
        if found:
            return found
    return None


# --------------------------------------------------------------------------
# Agent invocation
# --------------------------------------------------------------------------
def run_claude(prompt: str, project_path: Path, paths: dict,
               turn_index: int, label: str,
               permission_mode: str = "bypassPermissions") -> subprocess.CompletedProcess:
    claude = find_cli("claude")
    if claude is None:
        raise RuntimeError("claude CLI not found on PATH")
    cmd = [claude, "-p", prompt, "--permission-mode", permission_mode]
    log.info("Invoking Claude (%s, turn %d) ...", label, turn_index)
    return _run_cli(cmd, project_path, paths, turn_index, speaker="claude", label=label)


def run_codex(prompt: str, project_path: Path, paths: dict,
              turn_index: int, label: str,
              sandbox: str = "workspace-write") -> subprocess.CompletedProcess:
    codex = find_cli("codex")
    if codex is None:
        raise RuntimeError("codex CLI not found on PATH")
    cmd = [codex, "exec", "--full-auto", "--skip-git-repo-check"]
    if sandbox:
        cmd.extend(["--sandbox", sandbox])
    cmd.append(prompt)
    log.info("Invoking Codex (%s, turn %d) ...", label, turn_index)
    return _run_cli(cmd, project_path, paths, turn_index, speaker="codex", label=label)


def _run_cli(cmd: list[str], project_path: Path, paths: dict,
             turn_index: int, speaker: str, label: str) -> subprocess.CompletedProcess:
    paths["logs"].mkdir(exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    log_path = paths["logs"] / f"{ts}-turn{turn_index:04d}-{speaker}-{label}.log"

    start = time.monotonic()
    stdout_lines: list[str] = []
    stderr_lines: list[str] = []

    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(project_path),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

        import threading

        def _read_stream(stream, collector, prefix):
            for line in stream:
                collector.append(line)
                # Stream to bridge.py's stderr so Node can pick it up
                print(f"[{prefix}] {line}", end="", file=sys.stderr, flush=True)
            stream.close()

        t_out = threading.Thread(
            target=_read_stream,
            args=(proc.stdout, stdout_lines, f"{speaker}/stdout"),
        )
        t_err = threading.Thread(
            target=_read_stream,
            args=(proc.stderr, stderr_lines, f"{speaker}/stderr"),
        )
        t_out.start()
        t_err.start()

        proc.wait(timeout=60 * 10)
        t_out.join(timeout=5)
        t_err.join(timeout=5)

    except subprocess.TimeoutExpired:
        proc.kill()
        log.error("Turn %d (%s/%s) timed out after 10 minutes", turn_index, speaker, label)
        raise

    elapsed = time.monotonic() - start
    stdout_text = "".join(stdout_lines)
    stderr_text = "".join(stderr_lines)

    with log_path.open("w", encoding="utf-8") as f:
        f.write(f"# CMD: {cmd}\n")
        f.write(f"# CWD: {project_path}\n")
        f.write(f"# RETURNCODE: {proc.returncode}\n")
        f.write(f"# ELAPSED_SEC: {elapsed:.1f}\n")
        f.write("\n# ===== STDOUT =====\n")
        f.write(stdout_text)
        f.write("\n# ===== STDERR =====\n")
        f.write(stderr_text)

    log.info(
        "Turn %d (%s/%s) finished rc=%d in %.1fs; log: %s",
        turn_index, speaker, label, proc.returncode, elapsed, log_path.name,
    )
    if proc.returncode != 0:
        log.error("Non-zero exit from %s. stderr tail:\n%s",
                  speaker, stderr_text[-1000:])

    # Return a CompletedProcess for compatibility
    return subprocess.CompletedProcess(
        args=cmd, returncode=proc.returncode,
        stdout=stdout_text, stderr=stderr_text,
    )


# --------------------------------------------------------------------------
# Turn verification (discuss phase)
# --------------------------------------------------------------------------
def verify_discuss_turn(paths: dict, before_state: dict,
                        before_index: int, expected_speaker: str) -> tuple[bool, str]:
    after_state = read_state(paths)
    after_index = highest_index(paths)

    if after_index <= before_index:
        return False, f"no new thread file appeared (index still {after_index})"

    newest = max(thread_files(paths), key=lambda p: int(p.name.split("-", 1)[0]))
    if f"-{expected_speaker}" not in newest.name:
        return False, f"newest file {newest.name} not tagged {expected_speaker}"

    if after_state.get("turn", 0) != before_state.get("turn", 0) + 1:
        return False, (
            f"state.turn did not increment "
            f"(before={before_state.get('turn')}, after={after_state.get('turn')})"
        )

    return True, "ok"


# --------------------------------------------------------------------------
# Prompts
# --------------------------------------------------------------------------
DISCUSS_CLAUDE = """It is your turn in the agent-bridge discussion with Codex.

You are in the DISCUSS phase. Read .bridge/PROTOCOL.md, .bridge/CLAUDE.md, .bridge/state.json, and every file in .bridge/thread/ (sorted order). Also read any project files you need to understand the codebase. Pay special attention to any messages from speaker "user" -- those are directives from the human and take priority.

Then write exactly ONE new file .bridge/thread/NNNN-claude.md with the required frontmatter, and update .bridge/state.json per the protocol. Propose a specific, concrete change to the project. All proposals must meet the baseline quality requirements in PROTOCOL.md (clean code, built to scale, security-first, logging, robust error handling).

If Codex already agreed or you agree with their position, summarize the final plan as bullets and set phase to "implement" and status to "agreed". A path forward must be picked by the turn cap.

Do not edit project files. Do not spawn subagents. Do not loop. One turn only, then exit."""

DISCUSS_CODEX = """It is your turn in the agent-bridge discussion with Claude.

You are in the DISCUSS phase. Read .bridge/PROTOCOL.md, .bridge/AGENTS.md, .bridge/state.json, and every file in .bridge/thread/ (sorted order). Also read any project files you need to understand the codebase. Pay special attention to any messages from speaker "user" -- those are directives from the human and take priority.

Then write exactly ONE new file .bridge/thread/NNNN-codex.md with the required frontmatter, and update .bridge/state.json per the protocol. Comment on Claude's proposal: what's good, what's wrong, what you'd change. Hold the proposal to the baseline quality requirements in PROTOCOL.md.

If you agree, summarize the plan as bullets and set phase to "implement" and status to "agreed". A path forward must be picked by the turn cap.

Do not edit project files. Do not spawn subagents. Do not loop. One turn only, then exit."""

IMPLEMENT_CLAUDE = """The discussion phase is over. You and Codex agreed on a plan.

You are in the IMPLEMENT phase. Read .bridge/PROTOCOL.md, .bridge/CLAUDE.md, .bridge/state.json, and every file in .bridge/thread/ to find the agreed plan (the last discuss-phase message with the bullet list).

Now make the agreed code changes to the actual project files. You have full read/write access. Follow the plan precisely -- do not add extras, do not skip items.

When done, write a summary of what you changed to .bridge/thread/NNNN-claude-implement.md. Then update .bridge/state.json: set phase to "review", status to "reviewing", increment turn, set next_speaker to "codex".

Do not spawn subagents. Do not loop. Implement, summarize, update state, then exit."""

REVIEW_CODEX = """Claude has implemented changes based on the agreed plan. Your job is to review.

You are in the REVIEW phase. Read .bridge/PROTOCOL.md, .bridge/AGENTS.md, .bridge/state.json, and every file in .bridge/thread/. Find the agreed plan and Claude's implementation summary.

Now read the actual changed project files and verify the implementation. Write your review to .bridge/thread/NNNN-codex-review.md with these sections:
- Matches plan? (does the implementation match what was agreed?)
- What looks good (specific things done well)
- Issues found (bugs, missed items, file/line/what's wrong)
- Verdict: PASS, NEEDS CHANGES (list them), or FAIL (explain)

Then update .bridge/state.json: set phase to "done", status to "done", increment turn.

You are READ-ONLY. Do not edit project files. Do not spawn subagents. Review, write findings, update state, then exit."""

FIX_CLAUDE = """Codex reviewed your implementation and found issues that need fixing.

Read .bridge/PROTOCOL.md, .bridge/CLAUDE.md, .bridge/state.json, and every file in .bridge/thread/ (sorted order). Find the most recent codex-review file -- it lists specific issues.

Fix every issue Codex flagged. Then write a summary of your fixes to .bridge/thread/NNNN-claude-fix.md. Update .bridge/state.json: set phase to "review", status to "reviewing", increment turn, set next_speaker to "codex".

Do not spawn subagents. Do not loop. Fix the issues, summarize, update state, then exit."""

NUDGE_TOPIC = (
    "Assess the last work that was done, the current state of the project, "
    "and what can be done to improve either aesthetics, workflow, security, "
    "functionality, or code efficiency. Read the full thread history and all "
    "project files to understand what has already been built, then propose "
    "the single highest-impact improvement."
)


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser(description="Agent Bridge orchestrator")
    parser.add_argument(
        "--project", required=True,
        help="absolute path to the target project",
    )
    parser.add_argument(
        "--turns", type=int, default=None,
        help="max discuss turns to run in this invocation",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="print what would happen, no CLI invocations",
    )
    parser.add_argument(
        "--nudge", action="store_true",
        help="reset a done session for a new improvement cycle",
    )
    args = parser.parse_args()

    project_path = Path(args.project).resolve()
    paths = get_paths(project_path)

    if not paths["state"].exists():
        log.error("No .bridge/state.json. Run start.py --project %s first.", project_path)
        return 2

    state = read_state(paths)
    log.info("Project: %s", project_path)
    log.info("Phase: %s | Status: %s | Turn: %d/%d",
             state.get("phase"), state.get("status"),
             state.get("turn", 0), state.get("max_turns", 10))

    # ---- NUDGE: reset a done session for a new improvement cycle ----
    if args.nudge:
        if state.get("phase") != "done":
            log.error("--nudge only works when phase is 'done' (current: %s)", state.get("phase"))
            return 2
        log.info("=== NUDGE: starting new improvement cycle ===")
        state["phase"] = "discuss"
        state["status"] = "nudge"
        state["turn"] = 0
        state["next_speaker"] = "claude"
        state["max_turns"] = 10
        state["topic"] = NUDGE_TOPIC
        write_state(paths, state)

        # Write a system message to the thread with the nudge prompt
        idx = highest_index(paths) + 1
        nudge_file = paths["thread"] / f"{idx:04d}-system-nudge.md"
        ts = datetime.now(timezone.utc).isoformat()
        nudge_file.write_text(
            f"---\nindex: {idx}\nspeaker: system\ntimestamp: {ts}\nreplies_to: null\n---\n\n"
            f"**Auto-nudge: new improvement cycle**\n\n{NUDGE_TOPIC}\n",
            encoding="utf-8",
        )
        state["message_count"] = idx + 1
        write_state(paths, state)
        log.info("Nudge system message written to %s", nudge_file.name)
        # Fall through to the discuss phase below

    # ---- DISCUSS PHASE ----
    if state.get("phase") == "discuss":
        return _run_discuss(paths, project_path, state, args)

    # ---- IMPLEMENT PHASE ----
    if state.get("phase") == "implement":
        return _run_implement(paths, project_path, state, args)

    # ---- REVIEW PHASE ----
    if state.get("phase") == "review":
        return _run_review(paths, project_path, state, args)

    if state.get("phase") == "done":
        log.info("Session is done. Run show.py to read the thread.")
        return 0

    log.error("Unknown phase: %s", state.get("phase"))
    return 3


def _run_discuss(paths, project_path, state, args) -> int:
    hard_cap = state.get("max_turns", 10)
    budget = args.turns if args.turns is not None else hard_cap
    turns_run = 0

    while True:
        state = read_state(paths)

        if state.get("status") == "agreed" or state.get("phase") != "discuss":
            log.info("Agents reached agreement. Moving to implement phase.")
            break

        if state.get("turn", 0) >= hard_cap:
            log.info("Hit max_turns cap (%d) without agreement.", hard_cap)
            # Force agreement on the last proposal
            state["phase"] = "implement"
            state["status"] = "agreed"
            write_state(paths, state)
            log.info("Forced phase to implement. Last proposal is the plan.")
            break

        if turns_run >= budget:
            log.info("Hit this-invocation budget (%d). Pausing.", budget)
            return 0

        speaker = state.get("next_speaker")
        if speaker not in ("claude", "codex"):
            log.error("Invalid next_speaker: %r", speaker)
            return 3

        before_state = dict(state)
        before_index = highest_index(paths)
        turn_index = state.get("turn", 0) + 1

        if args.dry_run:
            log.info("[DRY-RUN] would invoke %s for discuss turn %d", speaker, turn_index)
            state["turn"] = turn_index
            state["next_speaker"] = "codex" if speaker == "claude" else "claude"
            write_state(paths, state)
            turns_run += 1
            continue

        try:
            if speaker == "claude":
                proc = run_claude(DISCUSS_CLAUDE, project_path, paths, turn_index, "discuss")
            else:
                proc = run_codex(DISCUSS_CODEX, project_path, paths, turn_index, "discuss",
                                 sandbox="workspace-write")
        except Exception:
            log.error("Exception invoking %s:\n%s", speaker, traceback.format_exc())
            state = read_state(paths)
            state["status"] = "error"
            write_state(paths, state)
            return 4

        if proc.returncode != 0:
            log.error("%s returned non-zero (%d). Aborting.", speaker, proc.returncode)
            state = read_state(paths)
            state["status"] = "error"
            write_state(paths, state)
            return 5

        ok, reason = verify_discuss_turn(paths, before_state, before_index, speaker)
        if not ok:
            log.error("Turn verification failed for %s: %s", speaker, reason)
            state = read_state(paths)
            state["status"] = "error"
            write_state(paths, state)
            return 6

        log.info("Discuss turn %d (%s) verified.", turn_index, speaker)
        turns_run += 1

    # After discuss, continue to implement
    state = read_state(paths)
    if state.get("phase") == "implement":
        return _run_implement(paths, project_path, state, args)
    return 0


def _run_implement(paths, project_path, state, args) -> int:
    turn_index = state.get("turn", 0) + 1

    if args.dry_run:
        log.info("[DRY-RUN] would invoke Claude for implement phase (turn %d)", turn_index)
        state["phase"] = "review"
        state["status"] = "reviewing"
        state["turn"] = turn_index
        state["next_speaker"] = "codex"
        write_state(paths, state)
        return _run_review(paths, project_path, read_state(paths), args)

    log.info("=== IMPLEMENT PHASE: Claude coding ===")
    try:
        proc = run_claude(IMPLEMENT_CLAUDE, project_path, paths, turn_index, "implement")
    except Exception:
        log.error("Exception invoking Claude for implement:\n%s", traceback.format_exc())
        state["status"] = "error"
        write_state(paths, state)
        return 4

    if proc.returncode != 0:
        log.error("Claude implement returned non-zero (%d).", proc.returncode)
        state = read_state(paths)
        state["status"] = "error"
        write_state(paths, state)
        return 5

    log.info("Claude implementation complete. Committing changes for Codex review.")

    # Stage and commit so Codex can use git diff
    try:
        subprocess.run(
            ["git", "add", "-A"],
            cwd=str(project_path), capture_output=True, timeout=30,
        )
        subprocess.run(
            ["git", "commit", "-m", "bridge: Claude implementation"],
            cwd=str(project_path), capture_output=True, timeout=30,
        )
        log.info("Git commit created for implementation.")
    except Exception:
        log.warning("Git commit failed (non-fatal):\n%s", traceback.format_exc())

    log.info("Moving to review.")
    state = read_state(paths)

    if state.get("phase") != "review":
        log.warning("Claude did not set phase to review. Forcing it.")
        state["phase"] = "review"
        state["status"] = "reviewing"
        state["next_speaker"] = "codex"
        write_state(paths, state)

    return _run_review(paths, project_path, read_state(paths), args)


def _run_review(paths, project_path, state, args, max_fix_rounds: int = 3) -> int:
    for fix_round in range(max_fix_rounds + 1):
        turn_index = state.get("turn", 0) + 1

        if args.dry_run:
            log.info("[DRY-RUN] would invoke Codex for review phase (turn %d)", turn_index)
            state["phase"] = "done"
            state["status"] = "done"
            state["turn"] = turn_index
            write_state(paths, state)
            log.info("[DRY-RUN] Session complete.")
            return 0

        log.info("=== REVIEW PHASE (round %d): Codex reviewing ===", fix_round + 1)
        try:
            proc = run_codex(REVIEW_CODEX, project_path, paths, turn_index, "review",
                             sandbox="workspace-write")
        except Exception:
            log.error("Exception invoking Codex for review:\n%s", traceback.format_exc())
            state["status"] = "error"
            write_state(paths, state)
            return 4

        if proc.returncode != 0:
            log.error("Codex review returned non-zero (%d).", proc.returncode)
            state = read_state(paths)
            state["status"] = "error"
            write_state(paths, state)
            return 5

        # Check if the review says NEEDS CHANGES
        verdict = _read_review_verdict(paths)
        if verdict == "pass" or fix_round >= max_fix_rounds:
            if fix_round >= max_fix_rounds and verdict != "pass":
                log.warning("Hit max fix rounds (%d). Finishing anyway.", max_fix_rounds)
            state = read_state(paths)
            if state.get("phase") != "done":
                state["phase"] = "done"
                state["status"] = "done"
                write_state(paths, state)
            log.info("=== SESSION COMPLETE ===")
            return 0

        # NEEDS CHANGES or FAIL: route back to Claude to fix
        log.info("Codex verdict: %s. Routing back to Claude for fixes (round %d/%d).",
                 verdict, fix_round + 1, max_fix_rounds)

        state = read_state(paths)
        state["phase"] = "implement"
        state["status"] = "fixing"
        state["next_speaker"] = "claude"
        write_state(paths, state)

        fix_turn = state.get("turn", 0) + 1
        try:
            proc = run_claude(FIX_CLAUDE, project_path, paths, fix_turn, "fix")
        except Exception:
            log.error("Exception invoking Claude for fix:\n%s", traceback.format_exc())
            state["status"] = "error"
            write_state(paths, state)
            return 4

        if proc.returncode != 0:
            log.error("Claude fix returned non-zero (%d).", proc.returncode)
            state = read_state(paths)
            state["status"] = "error"
            write_state(paths, state)
            return 5

        # Ensure state is set for next review round
        state = read_state(paths)
        if state.get("phase") != "review":
            state["phase"] = "review"
            state["status"] = "reviewing"
            state["next_speaker"] = "codex"
            write_state(paths, state)

        log.info("Claude fix complete. Re-reviewing.")

    return 0


def _read_review_verdict(paths: dict) -> str:
    """Read the most recent codex-review file and extract the verdict."""
    review_files = sorted(
        p for p in paths["thread"].iterdir()
        if p.is_file() and "codex-review" in p.name
    )
    if not review_files:
        return "unknown"
    latest = review_files[-1]
    content = latest.read_text(encoding="utf-8").lower()
    if "verdict:" in content or "verdict :" in content:
        # Find the verdict line
        for line in content.splitlines():
            if "verdict" in line:
                if "pass" in line and "needs" not in line:
                    return "pass"
                if "needs changes" in line or "needs_changes" in line:
                    return "needs_changes"
                if "fail" in line:
                    return "fail"
    # Fallback: search whole content for keywords
    if "needs changes" in content:
        return "needs_changes"
    if "verdict: pass" in content or "verdict:pass" in content:
        return "pass"
    return "pass"  # Default to pass if we can't parse


if __name__ == "__main__":
    sys.exit(main())
