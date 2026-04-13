"""
start.py - Begin a new agent-bridge session inside a project.

Usage:
    python scripts/start.py "topic" --project C:/Users/gabeb/projects/my-app
    python scripts/start.py "topic" --project C:/Users/gabeb/projects/my-app --first codex
    python scripts/start.py "topic" --project C:/Users/gabeb/projects/my-app --max-turns 6

Creates a .bridge/ subfolder inside the target project with:
  - state.json, thread/, logs/
  - Copies of PROTOCOL.md, CLAUDE.md, AGENTS.md from agent-bridge/
Then you run bridge.py to start the discussion.
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import subprocess
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
AGENT_BRIDGE_ROOT = SCRIPT_DIR.parent

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("start")


def main() -> int:
    parser = argparse.ArgumentParser(description="Start a new agent-bridge session")
    parser.add_argument("topic", help="what the two agents will discuss/change")
    parser.add_argument(
        "--project",
        required=True,
        help="absolute path to the target project folder (must exist)",
    )
    parser.add_argument(
        "--first",
        choices=["claude", "codex"],
        default="claude",
        help="which agent speaks first (default: claude)",
    )
    parser.add_argument(
        "--max-turns",
        type=int,
        default=10,
        help="hard cap on discussion turns (default: 10)",
    )
    parser.add_argument(
        "--keep-logs",
        action="store_true",
        help="don't wipe logs/ on reset",
    )
    args = parser.parse_args()

    project_path = Path(args.project).resolve()
    if not project_path.is_dir():
        log.error("Project path does not exist: %s", project_path)
        return 1

    bridge_dir = project_path / ".bridge"
    thread_dir = bridge_dir / "thread"
    logs_dir = bridge_dir / "logs"

    # Wipe prior .bridge/thread/ and .bridge/logs/
    if thread_dir.exists():
        log.info("Clearing old .bridge/thread/ (%d files)", len(list(thread_dir.iterdir())))
        shutil.rmtree(thread_dir)
    thread_dir.mkdir(parents=True, exist_ok=True)

    if logs_dir.exists() and not args.keep_logs:
        log.info("Clearing old .bridge/logs/")
        shutil.rmtree(logs_dir)
    logs_dir.mkdir(parents=True, exist_ok=True)

    # Copy protocol files from agent-bridge/ into .bridge/
    for fname in ("PROTOCOL.md", "CLAUDE.md", "AGENTS.md"):
        src = AGENT_BRIDGE_ROOT / fname
        dst = bridge_dir / fname
        if src.exists():
            shutil.copy2(src, dst)
            log.info("Copied %s -> .bridge/%s", fname, fname)
        else:
            log.warning("Missing %s in agent-bridge root, skipping copy", fname)

    # Init git repo if not already one (Codex uses git diff for reviews)
    git_dir = project_path / ".git"
    if not git_dir.exists():
        try:
            subprocess.run(
                ["git", "init"],
                cwd=str(project_path),
                capture_output=True,
                timeout=10,
            )
            log.info("Initialized git repo in %s", project_path)
        except Exception:
            log.warning("Could not init git repo:\n%s", traceback.format_exc())

    # Add .bridge/ to .gitignore if not already there
    gitignore = project_path / ".gitignore"
    bridge_pattern = ".bridge/"
    try:
        if gitignore.exists():
            content = gitignore.read_text(encoding="utf-8")
            if bridge_pattern not in content:
                with gitignore.open("a", encoding="utf-8") as f:
                    f.write(f"\n# Agent bridge working directory\n{bridge_pattern}\n")
                log.info("Added .bridge/ to .gitignore")
        else:
            gitignore.write_text(
                f"# Agent bridge working directory\n{bridge_pattern}\n",
                encoding="utf-8",
            )
            log.info("Created .gitignore with .bridge/")
    except Exception:
        log.warning("Could not update .gitignore:\n%s", traceback.format_exc())

    now_iso = datetime.now(timezone.utc).isoformat()

    # Write thread/0000-system.md
    system_msg = f"""---
index: 0
speaker: system
timestamp: {now_iso}
replies_to: null
---

# Topic

{args.topic}

# Context

Project path: {project_path}

This is a two-phase conversation between Claude Code and Codex CLI.

**Phase 1 (DISCUSS):** Claude proposes changes, Codex comments. A path
forward must be picked by turn {args.max_turns}.

**Phase 2 (WORK):** Claude implements the agreed plan. Codex reviews.

All code must meet the baseline quality requirements in PROTOCOL.md:
clean code, built to scale, security-first, logging, robust error handling.

First speaker: {args.first}. Read PROTOCOL.md for full rules.
"""
    (thread_dir / "0000-system.md").write_text(system_msg, encoding="utf-8")

    # Write state.json
    state = {
        "topic": args.topic,
        "project_path": str(project_path),
        "turn": 0,
        "next_speaker": args.first,
        "message_count": 1,
        "phase": "discuss",
        "status": "running",
        "max_turns": args.max_turns,
        "started_at": now_iso,
        "last_updated": now_iso,
    }
    state_file = bridge_dir / "state.json"
    with state_file.open("w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
        f.write("\n")

    log.info("Initialized agent-bridge session.")
    log.info("  project:     %s", project_path)
    log.info("  bridge dir:  %s", bridge_dir)
    log.info("  topic:       %s", args.topic)
    log.info("  first:       %s", args.first)
    log.info("  max_turns:   %d", args.max_turns)
    log.info("Now run: python scripts/bridge.py --project %s", project_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
