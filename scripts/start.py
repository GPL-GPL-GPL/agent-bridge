"""
start.py - Begin a new agent-bridge conversation.

Usage:
    python scripts/start.py "topic string here" [--first claude|codex] [--max-turns N]

This wipes any prior thread/ and logs/ content, resets state.json, and
writes thread/0000-system.md with the topic. Then you run bridge.py to
actually start the conversation.
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
BRIDGE_ROOT = SCRIPT_DIR.parent
STATE_FILE = BRIDGE_ROOT / "state.json"
THREAD_DIR = BRIDGE_ROOT / "thread"
LOGS_DIR = BRIDGE_ROOT / "logs"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("start")


def main() -> int:
    parser = argparse.ArgumentParser(description="Start a new agent-bridge conversation")
    parser.add_argument("topic", help="what the two agents will talk about")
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
        help="hard cap on total turns (default: 10)",
    )
    parser.add_argument(
        "--keep-logs",
        action="store_true",
        help="don't wipe logs/ on reset",
    )
    args = parser.parse_args()

    # Wipe thread/
    if THREAD_DIR.exists():
        log.info("Clearing old thread/ (%d files)", len(list(THREAD_DIR.iterdir())))
        shutil.rmtree(THREAD_DIR)
    THREAD_DIR.mkdir(parents=True)

    # Wipe logs/ unless kept
    if LOGS_DIR.exists() and not args.keep_logs:
        log.info("Clearing old logs/")
        shutil.rmtree(LOGS_DIR)
    LOGS_DIR.mkdir(exist_ok=True)

    now_iso = datetime.now(timezone.utc).isoformat()

    # Write thread/0000-system.md
    system_msg = f"""---
index: 0
speaker: system
timestamp: {now_iso}
replies_to: null
---

# Conversation topic

{args.topic}

This thread is a turn-taking conversation between Claude Code and Codex
CLI. Each agent reads this file (and every subsequent thread file) when
invoked, writes exactly one reply, then exits. A human-run orchestrator
flips turns. Max turns: {args.max_turns}. First speaker: {args.first}.
"""
    (THREAD_DIR / "0000-system.md").write_text(system_msg, encoding="utf-8")

    # Reset state.json
    state = {
        "topic": args.topic,
        "turn": 0,
        "next_speaker": args.first,
        "message_count": 1,
        "status": "running",
        "max_turns": args.max_turns,
        "started_at": now_iso,
        "last_updated": now_iso,
    }
    with STATE_FILE.open("w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
        f.write("\n")

    log.info("Initialized conversation.")
    log.info("  topic:       %s", args.topic)
    log.info("  first:       %s", args.first)
    log.info("  max_turns:   %d", args.max_turns)
    log.info("Now run: python scripts/bridge.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
