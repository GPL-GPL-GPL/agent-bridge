"""
show.py - Pretty-print the agent-bridge thread for a project.

Usage:
    python scripts/show.py --project C:/Users/gabeb/projects/my-app
    python scripts/show.py --project C:/Users/gabeb/projects/my-app --tail 2
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

SEP = "-" * 72


def main() -> int:
    parser = argparse.ArgumentParser(description="Show the agent-bridge thread")
    parser.add_argument("--project", required=True, help="path to the project")
    parser.add_argument("--tail", type=int, default=0, help="only show last N messages")
    args = parser.parse_args()

    project_path = Path(args.project).resolve()
    bridge_dir = project_path / ".bridge"
    state_file = bridge_dir / "state.json"
    thread_dir = bridge_dir / "thread"

    if not state_file.exists():
        print(f"No .bridge/state.json in {project_path}. Run start.py first.")
        return 1

    with state_file.open("r", encoding="utf-8") as f:
        state = json.load(f)

    print(SEP)
    print(f"Project:      {state.get('project_path', project_path)}")
    print(f"Topic:        {state.get('topic', '(none)')}")
    print(f"Phase:        {state.get('phase')}")
    print(f"Status:       {state.get('status')}")
    print(f"Turn:         {state.get('turn')} / {state.get('max_turns')}")
    print(f"Next speaker: {state.get('next_speaker')}")
    print(f"Started:      {state.get('started_at')}")
    print(f"Updated:      {state.get('last_updated')}")
    print(SEP)

    if not thread_dir.exists():
        print("No .bridge/thread/ folder.")
        return 1

    files = sorted(p for p in thread_dir.iterdir() if p.suffix == ".md")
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
