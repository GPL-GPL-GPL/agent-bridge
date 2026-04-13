"""
start.py - Begin a new agent-bridge session inside a project.

Usage:
    python scripts/start.py "topic" --project C:/Users/gabeb/projects/my-app
    python scripts/start.py "topic" --project C:/Users/gabeb/projects/my-app --first codex
    python scripts/start.py "topic" --project C:/Users/gabeb/projects/my-app --max-turns 6
    python scripts/start.py "topic" --project C:/Users/gabeb/projects/my-app --mode adversarial
    python scripts/start.py "topic" --project C:/Users/gabeb/projects/my-app --traits architecture_skeptic,security_paranoid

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

VALID_MODES = ["pair", "adversarial", "relay", "swarm"]
VALID_TRAITS = [
    "architecture_skeptic",
    "security_paranoid",
    "ux_critic",
    "code_quality_hawk",
    "testing_zealot",
    "performance_hawk",
]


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
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default="pair",
        help="collaboration mode (default: pair)",
    )
    parser.add_argument(
        "--traits",
        default="",
        help="comma-separated trait IDs to inject (e.g. architecture_skeptic,security_paranoid)",
    )
    args = parser.parse_args()

    project_path = Path(args.project).resolve()
    if not project_path.is_dir():
        log.error("Project path does not exist: %s", project_path)
        return 1

    # Parse and validate traits
    traits = []
    if args.traits.strip():
        for t in args.traits.split(","):
            t = t.strip()
            if t in VALID_TRAITS:
                traits.append(t)
            else:
                log.warning("Unknown trait '%s', skipping. Valid: %s", t, VALID_TRAITS)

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
    copy_files = ["PROTOCOL.md", "CLAUDE.md", "AGENTS.md"]
    if args.mode == "swarm":
        copy_files.append("SWARM.md")
    for fname in copy_files:
        src = AGENT_BRIDGE_ROOT / fname
        dst = bridge_dir / fname
        if src.exists():
            shutil.copy2(src, dst)
            log.info("Copied %s -> .bridge/%s", fname, fname)
        else:
            log.warning("Missing %s in agent-bridge root, skipping copy", fname)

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

    # Create per-project venv if it doesn't exist
    venv_dir = project_path / ".venv"
    if not venv_dir.is_dir():
        log.info("Creating per-project venv at %s", venv_dir)
        try:
            subprocess.run(
                [sys.executable, "-m", "venv", str(venv_dir)],
                capture_output=True, timeout=60,
            )
            log.info("Venv created.")
            # Add .venv/ to .gitignore
            if gitignore.exists():
                gi_content = gitignore.read_text(encoding="utf-8")
                if ".venv/" not in gi_content:
                    with gitignore.open("a", encoding="utf-8") as f:
                        f.write(".venv/\n")
            log.info("Added .venv/ to .gitignore")
        except Exception:
            log.warning("Could not create venv (non-fatal):\n%s", traceback.format_exc())

    now_iso = datetime.now(timezone.utc).isoformat()

    # Build mode description
    mode_desc = {
        "pair": "Claude proposes, Codex comments, they converge, Claude implements, Codex reviews.",
        "adversarial": "Both agents actively challenge every decision. Higher friction, deeper analysis.",
        "relay": "Claude designs architecture, Codex implements, Claude reviews.",
        "swarm": "Specialized agent passes: architect, frontend, backend, QA.",
    }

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

**Collaboration Mode: {args.mode.upper()}** -- {mode_desc.get(args.mode, '')}

**Phase 1 (DISCUSS):** Claude proposes changes, Codex comments. A path
forward must be picked by turn {args.max_turns}. Take your time -- thorough
discussion produces better outcomes than quick agreement.

**Phase 2 (WORK):** Claude implements the agreed plan. Codex reviews.

All code must meet the baseline quality requirements in PROTOCOL.md:
clean code, built to scale, security-first, logging, robust error handling.

Every generated app must include verbose debug logging and global error
handlers. No silent failures. Install all dependencies before importing.

If you encounter any external service that requires login, API keys, or
manual setup, note it as a blocker and continue building everything else.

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
        "mode": args.mode,
        "traits": traits,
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
    log.info("  mode:        %s", args.mode)
    log.info("  traits:      %s", traits or "(none)")
    log.info("Now run: python scripts/bridge.py --project %s", project_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
