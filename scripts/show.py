"""
show.py - Pretty-print the current agent-bridge thread.

Usage:
    python scripts/show.py            # print full thread
    python scripts/show.py --tail 2   # print only the last 2 messages
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

# Force UTF-8 stdout on Windows so em-dashes and other non-ASCII render correctly.
if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

SCRIPT_DIR = Path(__file__).resolve().parent
BRIDGE_ROOT = SCRIPT_DIR.parent
STATE_FILE = BRIDGE_ROOT / "state.json"
THREAD_DIR = BRIDGE_ROOT / "thread"

SEP = "-" * 72


def main() -> int:
    parser = argparse.ArgumentParser(description="Show the agent-bridge thread")
    parser.add_argument("--tail", type=int, default=0, help="only show last N messages")
    args = parser.parse_args()

    if STATE_FILE.exists():
        with STATE_FILE.open("r", encoding="utf-8") as f:
            state = json.load(f)
        print(SEP)
        print(f"Topic:        {state.get('topic', '(none)')}")
        print(f"Status:       {state.get('status')}")
        print(f"Turn:         {state.get('turn')} / {state.get('max_turns')}")
        print(f"Next speaker: {state.get('next_speaker')}")
        print(f"Started:      {state.get('started_at')}")
        print(f"Updated:      {state.get('last_updated')}")
        print(SEP)
    else:
        print("No state.json found. Run scripts/start.py first.")
        return 1

    if not THREAD_DIR.exists():
        print("No thread/ folder. Run scripts/start.py first.")
        return 1

    files = sorted(p for p in THREAD_DIR.iterdir() if p.suffix == ".md")
    if args.tail > 0:
        files = files[-args.tail:]

    if not files:
        print("(thread is empty)")
        return 0

    for p in files:
        print()
        print(SEP)
        print(f"# {p.name}")
        print(SEP)
        print(p.read_text(encoding="utf-8"))

    return 0


if __name__ == "__main__":
    sys.exit(main())
