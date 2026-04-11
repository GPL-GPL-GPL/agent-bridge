"""
bridge.py - Agent Bridge orchestrator

Runs a turn-taking conversation between Claude Code and Codex CLI by
invoking each in headless mode, letting them read/write files in the
agent-bridge directory, and flipping turns until max_turns is reached or
one side sets state.status to "done".

Usage:
    python scripts/bridge.py                 # run until done or max_turns
    python scripts/bridge.py --turns 4       # run at most 4 more turns
    python scripts/bridge.py --dry-run       # print what would happen, no invocation

The orchestrator is deliberately dumb:
  - It does not inject conversation history into the prompt. Each agent
    reads the thread directly from disk.
  - It does not judge message quality. It only verifies that a new thread
    file appeared and state.json was flipped correctly.
  - It logs every raw invocation to logs/ so you can debug quirks.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
BRIDGE_ROOT = SCRIPT_DIR.parent
STATE_FILE = BRIDGE_ROOT / "state.json"
THREAD_DIR = BRIDGE_ROOT / "thread"
LOGS_DIR = BRIDGE_ROOT / "logs"
PROMPTS_DIR = BRIDGE_ROOT / "prompts"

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
# State helpers
# --------------------------------------------------------------------------
def read_state() -> dict:
    with STATE_FILE.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_state(state: dict) -> None:
    state["last_updated"] = datetime.now(timezone.utc).isoformat()
    with STATE_FILE.open("w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
        f.write("\n")


def thread_files() -> list[Path]:
    return sorted(p for p in THREAD_DIR.iterdir() if p.is_file() and p.suffix == ".md")


def highest_index() -> int:
    files = thread_files()
    if not files:
        return -1
    # Filenames are NNNN-<speaker>.md — extract the int prefix.
    return max(int(p.name.split("-", 1)[0]) for p in files)


# --------------------------------------------------------------------------
# CLI discovery
# --------------------------------------------------------------------------
def find_cli(name: str) -> str | None:
    """Return full path to the given CLI, or None if not installed."""
    # shutil.which handles .cmd/.exe on Windows automatically.
    found = shutil.which(name)
    if found:
        return found
    # Fallback for Windows where .cmd may not be resolved without the suffix.
    for suffix in (".cmd", ".exe", ".bat"):
        found = shutil.which(name + suffix)
        if found:
            return found
    return None


# --------------------------------------------------------------------------
# Agent invocation
# --------------------------------------------------------------------------
def run_claude_turn(prompt: str, turn_index: int) -> subprocess.CompletedProcess:
    """Invoke Claude Code headless for one turn inside the bridge dir."""
    claude = find_cli("claude")
    if claude is None:
        raise RuntimeError(
            "claude CLI not found on PATH. Install Claude Code first: "
            "https://code.claude.com/docs/en/setup"
        )
    cmd = [
        claude,
        "-p",
        prompt,
        "--permission-mode",
        "acceptEdits",
    ]
    log.info("Invoking Claude (turn %d): %s", turn_index, " ".join(cmd[:3]) + " ...")
    return _run_cli(cmd, turn_index, speaker="claude")


def run_codex_turn(prompt: str, turn_index: int) -> subprocess.CompletedProcess:
    """Invoke Codex CLI headless for one turn inside the bridge dir."""
    codex = find_cli("codex")
    if codex is None:
        raise RuntimeError(
            "codex CLI not found on PATH. Install Codex CLI first: "
            "npm install -g @openai/codex  (or see "
            "https://developers.openai.com/codex/)"
        )
    cmd = [
        codex,
        "exec",
        "--full-auto",
        "--skip-git-repo-check",
        prompt,
    ]
    log.info("Invoking Codex (turn %d): %s", turn_index, " ".join(cmd[:3]) + " ...")
    return _run_cli(cmd, turn_index, speaker="codex")


def _run_cli(cmd: list[str], turn_index: int, speaker: str) -> subprocess.CompletedProcess:
    """Run a CLI command with the bridge root as CWD and log raw output."""
    LOGS_DIR.mkdir(exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    log_path = LOGS_DIR / f"{ts}-turn{turn_index:04d}-{speaker}.log"

    start = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(BRIDGE_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60 * 10,  # 10 min hard cap per turn
        )
    except subprocess.TimeoutExpired:
        log.error("Turn %d (%s) timed out after 10 minutes", turn_index, speaker)
        raise
    elapsed = time.monotonic() - start

    # Dump raw stdout+stderr for postmortem.
    with log_path.open("w", encoding="utf-8") as f:
        f.write(f"# CMD: {cmd}\n")
        f.write(f"# CWD: {BRIDGE_ROOT}\n")
        f.write(f"# RETURNCODE: {proc.returncode}\n")
        f.write(f"# ELAPSED_SEC: {elapsed:.1f}\n")
        f.write("\n# ===== STDOUT =====\n")
        f.write(proc.stdout or "")
        f.write("\n# ===== STDERR =====\n")
        f.write(proc.stderr or "")

    log.info(
        "Turn %d (%s) finished rc=%d in %.1fs; log: %s",
        turn_index,
        speaker,
        proc.returncode,
        elapsed,
        log_path.name,
    )
    if proc.returncode != 0:
        log.error("Non-zero exit from %s. stderr tail:\n%s",
                  speaker, (proc.stderr or "")[-1000:])
    return proc


# --------------------------------------------------------------------------
# Turn verification
# --------------------------------------------------------------------------
def verify_turn(before_state: dict, before_index: int, expected_speaker: str) -> tuple[bool, str]:
    """Confirm that after an agent turn:
      - a new file appeared in thread/ with a higher index and the right speaker
      - state.json flipped next_speaker and incremented turn
    Returns (ok, reason).
    """
    after_state = read_state()
    after_index = highest_index()

    if after_index <= before_index:
        return False, f"no new thread file appeared (index still {after_index})"

    newest = max(thread_files(), key=lambda p: int(p.name.split("-", 1)[0]))
    if f"-{expected_speaker}." not in newest.name:
        return False, f"newest file {newest.name} not tagged {expected_speaker}"

    if after_state.get("turn", 0) != before_state.get("turn", 0) + 1:
        return False, (
            f"state.turn did not increment by 1 "
            f"(before={before_state.get('turn')}, after={after_state.get('turn')})"
        )

    if after_state.get("next_speaker") == expected_speaker:
        return False, f"state.next_speaker is still {expected_speaker}, should have flipped"

    return True, "ok"


# --------------------------------------------------------------------------
# Main loop
# --------------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser(description="Agent Bridge orchestrator")
    parser.add_argument(
        "--turns",
        type=int,
        default=None,
        help="max turns to run in this invocation (default: use state.max_turns)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print what would happen, do not invoke any CLI",
    )
    args = parser.parse_args()

    log.info("Bridge root: %s", BRIDGE_ROOT)

    try:
        state = read_state()
    except FileNotFoundError:
        log.error("state.json missing. Run scripts/start.py <topic> to initialize.")
        return 2

    if state.get("status") == "done":
        log.info("Conversation is already marked done. Nothing to do.")
        return 0

    if state.get("status") == "idle":
        log.error("Conversation is idle. Run scripts/start.py <topic> first.")
        return 2

    claude_tmpl = (PROMPTS_DIR / "claude_turn.md").read_text(encoding="utf-8")
    codex_tmpl = (PROMPTS_DIR / "codex_turn.md").read_text(encoding="utf-8")

    hard_cap = state.get("max_turns", 10)
    budget = args.turns if args.turns is not None else hard_cap
    turns_run_here = 0

    while True:
        state = read_state()
        if state.get("status") == "done":
            log.info("Conversation marked done by agent. Stopping.")
            break
        if state.get("turn", 0) >= hard_cap:
            log.info("Hit max_turns cap (%d). Stopping.", hard_cap)
            state["status"] = "done"
            write_state(state)
            break
        if turns_run_here >= budget:
            log.info("Hit this-invocation budget (%d). Stopping.", budget)
            break

        speaker = state.get("next_speaker")
        if speaker not in ("claude", "codex"):
            log.error("Invalid next_speaker in state.json: %r", speaker)
            state["status"] = "error"
            write_state(state)
            return 3

        before_state = dict(state)
        before_index = highest_index()
        turn_index = state.get("turn", 0) + 1

        if args.dry_run:
            log.info("[DRY-RUN] would invoke %s for turn %d", speaker, turn_index)
            turns_run_here += 1
            # Fake a flip so dry-run doesn't loop forever.
            state["turn"] = turn_index
            state["next_speaker"] = "codex" if speaker == "claude" else "claude"
            state["status"] = "running"
            write_state(state)
            continue

        try:
            if speaker == "claude":
                proc = run_claude_turn(claude_tmpl, turn_index)
            else:
                proc = run_codex_turn(codex_tmpl, turn_index)
        except Exception:
            log.error("Exception while invoking %s:\n%s", speaker, traceback.format_exc())
            state = read_state()
            state["status"] = "error"
            write_state(state)
            return 4

        if proc.returncode != 0:
            log.error("Agent %s returned non-zero (%d). Aborting.", speaker, proc.returncode)
            state = read_state()
            state["status"] = "error"
            write_state(state)
            return 5

        ok, reason = verify_turn(before_state, before_index, speaker)
        if not ok:
            log.error("Turn verification failed for %s: %s", speaker, reason)
            log.error("The agent returned cleanly but did not follow the protocol. "
                      "Check the latest log in %s", LOGS_DIR)
            state = read_state()
            state["status"] = "error"
            write_state(state)
            return 6

        log.info("Turn %d (%s) verified. Flipping.", turn_index, speaker)
        turns_run_here += 1

    final_state = read_state()
    log.info(
        "Done. turns_run_this_invocation=%d total_turn=%d status=%s",
        turns_run_here,
        final_state.get("turn"),
        final_state.get("status"),
    )
    log.info("Run `python scripts/show.py` to read the thread.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
