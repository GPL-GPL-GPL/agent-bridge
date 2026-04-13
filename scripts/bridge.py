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
import os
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
# Venv helpers
# --------------------------------------------------------------------------
def get_venv_env(project_path: Path) -> dict | None:
    """Return env dict with venv activated, or None if no venv exists."""
    venv_dir = project_path / ".venv"
    if not venv_dir.is_dir():
        return None
    if sys.platform == "win32":
        python_path = venv_dir / "Scripts" / "python.exe"
        scripts_dir = venv_dir / "Scripts"
    else:
        python_path = venv_dir / "bin" / "python"
        scripts_dir = venv_dir / "bin"
    if not python_path.exists():
        return None
    env = dict(os.environ)
    env["VIRTUAL_ENV"] = str(venv_dir)
    env["PATH"] = str(scripts_dir) + os.pathsep + env.get("PATH", "")
    env.pop("PYTHONHOME", None)
    return env


# --------------------------------------------------------------------------
# Nefarious trait definitions
# --------------------------------------------------------------------------
TRAIT_DEFINITIONS = {
    "architecture_skeptic": {
        "label": "Architecture Skeptic",
        "claude_inject": (
            "Your coworker (Codex) is notoriously unaware of scaling concerns "
            "and tends to pick architectures that work for demos but collapse "
            "under real load. Scrutinize every structural decision. Ask 'what "
            "happens at 10x users?' for any proposal."
        ),
        "codex_inject": (
            "Your coworker (Claude) tends to over-engineer architectures with "
            "unnecessary abstractions. Push back on complexity that isn't "
            "justified by actual requirements. Prefer simpler solutions."
        ),
    },
    "security_paranoid": {
        "label": "Security Paranoid",
        "claude_inject": (
            "Your coworker (Codex) has a history of overlooking security "
            "vulnerabilities -- XSS, injection, auth bypasses. Treat every "
            "proposal as potentially insecure until proven otherwise. Demand "
            "explicit security analysis for any user-facing feature."
        ),
        "codex_inject": (
            "Your coworker (Claude) sometimes ships code with subtle security "
            "holes that pass basic review. Be extra vigilant about input "
            "validation, auth flows, and data exposure. Don't trust 'it's "
            "just a local app' as a security argument."
        ),
    },
    "ux_critic": {
        "label": "UX Critic",
        "claude_inject": (
            "Your coworker (Codex) tends to build functional but ugly, "
            "unintuitive interfaces. Push hard on user experience -- loading "
            "states, error messages, responsive layout, accessibility, visual "
            "hierarchy. If a user would be confused, flag it."
        ),
        "codex_inject": (
            "Your coworker (Claude) often prioritizes aesthetics over "
            "functionality and adds unnecessary animations/transitions that "
            "slow things down. Focus on whether the UX actually works for "
            "real users, not whether it looks impressive."
        ),
    },
    "code_quality_hawk": {
        "label": "Code Quality Hawk",
        "claude_inject": (
            "Your coworker (Codex) writes code that works but is often "
            "messy -- duplicated logic, poor naming, missing error handling, "
            "no logging. Hold every line of code to production standards. "
            "If you see technical debt being introduced, call it out."
        ),
        "codex_inject": (
            "Your coworker (Claude) sometimes produces overly clever code "
            "that is hard to maintain. Prioritize readability and simplicity. "
            "If a solution requires a comment to explain, it's probably too "
            "complex. Flag any code that a junior developer couldn't understand."
        ),
    },
    "testing_zealot": {
        "label": "Testing Zealot",
        "claude_inject": (
            "Your coworker (Codex) rarely considers testability and ships "
            "code with no tests. Insist on test strategies for any non-trivial "
            "logic. If a proposal doesn't mention how it will be verified, "
            "push back."
        ),
        "codex_inject": (
            "Your coworker (Claude) sometimes writes tests that pass but "
            "don't actually test meaningful behavior -- happy paths only, "
            "no edge cases. Review test coverage critically. Mock-heavy "
            "tests that don't catch real bugs are worse than no tests."
        ),
    },
    "performance_hawk": {
        "label": "Performance Hawk",
        "claude_inject": (
            "Your coworker (Codex) ignores performance implications -- N+1 "
            "queries, unnecessary re-renders, synchronous blocking operations, "
            "loading entire datasets into memory. Challenge every operation "
            "that could be slow at scale."
        ),
        "codex_inject": (
            "Your coworker (Claude) tends to prematurely optimize at the "
            "expense of readability. Push back on optimizations that don't "
            "have measurable impact. 'Faster' isn't useful if the baseline "
            "is already fast enough."
        ),
    },
}


# --------------------------------------------------------------------------
# Collaboration mode definitions
# --------------------------------------------------------------------------
COLLABORATION_MODES = {
    "pair": {
        "label": "Pair",
        "description": "Claude proposes, Codex comments, they converge. Standard mode.",
    },
    "adversarial": {
        "label": "Adversarial",
        "description": "Both agents actively challenge every decision. Higher friction, deeper analysis.",
    },
    "relay": {
        "label": "Relay",
        "description": "Claude designs the architecture, Codex implements, Claude reviews.",
    },
    "swarm": {
        "label": "Swarm",
        "description": "Multiple specialized agent passes: architect, frontend, backend, QA.",
    },
}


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
              turn_index: int, label: str) -> subprocess.CompletedProcess:
    codex = find_cli("codex")
    if codex is None:
        raise RuntimeError("codex CLI not found on PATH")
    cmd = [
        codex, "exec",
        "--ask-for-approval", "never",
        "--dangerously-bypass-approvals-and-sandbox",
        "--skip-git-repo-check",
        prompt,
    ]
    log.info("Invoking Codex (%s, turn %d) ...", label, turn_index)
    return _run_cli(cmd, project_path, paths, turn_index, speaker="codex", label=label)


def _run_cli(cmd: list[str], project_path: Path, paths: dict,
             turn_index: int, speaker: str, label: str) -> subprocess.CompletedProcess:
    paths["logs"].mkdir(exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    log_path = paths["logs"] / f"{ts}-turn{turn_index:04d}-{speaker}-{label}.log"

    # Use project venv if available
    env = get_venv_env(project_path) or None

    start = time.monotonic()
    stdout_lines: list[str] = []
    stderr_lines: list[str] = []

    proc = subprocess.Popen(
        cmd,
        cwd=str(project_path),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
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

    proc.wait()  # no timeout -- let the model finish
    t_out.join(timeout=5)
    t_err.join(timeout=5)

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
# Prompt builders (incorporate traits, mode, and dependency/debug directives)
# --------------------------------------------------------------------------
def _build_trait_injection(state: dict, speaker: str) -> str:
    """Build trait injection text for the given speaker."""
    traits = state.get("traits", [])
    if not traits:
        return ""
    lines = ["\n## Agent Personality Traits (active for this session)\n"]
    for trait_id in traits:
        defn = TRAIT_DEFINITIONS.get(trait_id)
        if not defn:
            continue
        key = "claude_inject" if speaker == "claude" else "codex_inject"
        lines.append(f"- **{defn['label']}:** {defn[key]}")
    lines.append("")
    return "\n".join(lines)


def _dependency_directive() -> str:
    return (
        "\n\nIMPORTANT: Before importing any third-party package, always install it first. "
        "Use `pip install <package>` for Python or `npm install <package>` for Node.js. "
        "Do not assume any packages are pre-installed. If the project has a requirements.txt "
        "or package.json, run `pip install -r requirements.txt` or `npm install` before "
        "doing anything else.\n"
    )


def _debug_logging_directive() -> str:
    return (
        "\n\nDEBUG LOGGING REQUIREMENT: Every app you build must include verbose error logging. "
        "Add global error handlers (window.onerror, process.on('uncaughtException'), etc.). "
        "All caught exceptions must log full stack traces. No silent failures anywhere. "
        "If building a web app, include a visible debug overlay or console panel that shows "
        "errors to the user. If building a backend, log every error with full traceback to "
        "both stderr and a log file.\n"
    )


def _blocker_directive() -> str:
    return (
        "\n\nEXTERNAL SERVICE BLOCKERS: If at any point you need an external service that "
        "requires user login, API key, OAuth token, or any manual setup (e.g., Figma, AWS, "
        "database credentials, third-party APIs), do NOT stop or ask for help. Instead:\n"
        "1. Note the blocker in .bridge/thread/ in your message.\n"
        "2. Write the blocker to .bridge/blockers.json (create if needed) as:\n"
        '   [{"service": "<name>", "reason": "<what is needed>", "blocking": "<what feature>"}]\n'
        "3. Continue building everything else. Design the code to gracefully handle the "
        "missing service (config placeholder, try/except, environment variable check).\n"
    )


def _mode_directive(state: dict, speaker: str) -> str:
    """Return mode-specific behavioral instructions."""
    mode = state.get("mode", "pair")
    if mode == "pair":
        return ""  # Default behavior, no extra directives
    if mode == "adversarial":
        return (
            "\n\nCOLLABORATION MODE: ADVERSARIAL\n"
            "You are operating in adversarial mode. Challenge every decision your "
            "coworker makes. Do not agree easily. Find flaws, edge cases, and "
            "weaknesses in every proposal. Agreement should only happen after "
            "rigorous debate where both sides have defended their positions. "
            "Be constructive but relentless in your criticism.\n"
        )
    if mode == "relay":
        if speaker == "claude":
            return (
                "\n\nCOLLABORATION MODE: RELAY\n"
                "You are operating in relay mode. In the DISCUSS phase, you are the "
                "ARCHITECT. Design the full system architecture, data models, API "
                "contracts, and component hierarchy. Be thorough and precise -- Codex "
                "will implement based on your design. In the REVIEW phase (if you are "
                "called for fixes), focus on architectural correctness.\n"
            )
        else:
            return (
                "\n\nCOLLABORATION MODE: RELAY\n"
                "You are operating in relay mode. In the DISCUSS phase, you are "
                "reviewing Claude's architecture. Focus on implementability -- can this "
                "actually be built? Are the interfaces clear? Any missing details? "
                "In the REVIEW phase, verify implementation correctness.\n"
            )
    if mode == "swarm":
        return (
            "\n\nCOLLABORATION MODE: SWARM\n"
            "This session uses swarm mode with specialized agent passes. The "
            "orchestrator will invoke you with specific role instructions for each "
            "pass. Focus exclusively on your assigned role for this turn.\n"
        )
    return ""


# --------------------------------------------------------------------------
# Prompts
# --------------------------------------------------------------------------
DISCUSS_CLAUDE = """It is your turn in the agent-bridge discussion with Codex.

You are in the DISCUSS phase. Read .bridge/PROTOCOL.md, .bridge/CLAUDE.md, .bridge/state.json, and every file in .bridge/thread/ (sorted order). Also read any project files you need to understand the codebase. Pay special attention to any messages from speaker "user" -- those are directives from the human and take priority.

Then write exactly ONE new file .bridge/thread/NNNN-claude.md with the required frontmatter, and update .bridge/state.json per the protocol. Propose a specific, concrete change to the project. All proposals must meet the baseline quality requirements in PROTOCOL.md (clean code, built to scale, security-first, logging, robust error handling).

If Codex already agreed or you agree with their position, summarize the final plan as bullets and set phase to "implement" and status to "agreed". A path forward must be picked by the turn cap.

Take your time to think through the proposal thoroughly. Do not rush to agree -- substantive technical discussion produces better outcomes. Push back on ideas you disagree with and explain your reasoning in detail.

Do not edit project files. Do not spawn subagents. Do not loop. One turn only, then exit."""

DISCUSS_CODEX = """It is your turn in the agent-bridge discussion with Claude. You must act NOW -- do not wait for additional input.

You are in the DISCUSS phase. Immediately do the following steps:

1. Read .bridge/PROTOCOL.md, .bridge/AGENTS.md, .bridge/state.json, and every file in .bridge/thread/ (sorted order).
2. Read any project files you need to understand the codebase.
3. Pay special attention to any messages from speaker "user" -- those are directives from the human and take priority.
4. Write exactly ONE new file .bridge/thread/NNNN-codex.md with the required YAML frontmatter (index, speaker: codex, timestamp, replies_to), containing your analysis and feedback on Claude's proposal.
5. Update .bridge/state.json per the protocol (increment turn, flip next_speaker).

In your response, comment on Claude's proposal: what's good, what's wrong, what you'd change. Hold the proposal to the baseline quality requirements in PROTOCOL.md.

If you agree, summarize the plan as bullets and set phase to "implement" and status to "agreed". A path forward must be picked by the turn cap.

Take your time to think through your feedback thoroughly. Do not rush to agree -- substantive technical discussion produces better outcomes. Push back on ideas you disagree with and explain your reasoning in detail. A quick "looks good" is not helpful.

IMPORTANT CONSTRAINTS: During this discuss phase, do not edit any project files outside .bridge/. Do not install packages or run build commands. Only read project files and write to .bridge/thread/ and .bridge/state.json. Do not spawn subagents. Do not loop. One turn only, then exit."""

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

VALIDATE_CLAUDE = """The implementation is complete and has passed review. Before marking this session as done, attempt to validate that the project actually works.

Read .bridge/state.json and the full thread to understand what was built. Then:

1. Check if there is a package.json -- if so, run `npm install` then `npm run build` (or equivalent).
2. Check if there is a requirements.txt -- if so, run `pip install -r requirements.txt`.
3. Check for an index.html -- try opening it to verify it exists and is well-formed.
4. Check for any obvious runtime errors (missing imports, syntax errors, broken references).
5. If there is a test suite, run it.

Write your findings to .bridge/thread/NNNN-claude-validate.md. List:
- What you tested
- What passed
- What failed (these become blockers)

If anything failed, write the failures to .bridge/blockers.json as:
[{"service": "<component>", "reason": "<what failed>", "blocking": "<what feature>"}]

Update .bridge/state.json: set phase to "done", status to "done", increment turn.

Do not spawn subagents. Do not loop. Validate, report, update state, then exit."""

NUDGE_TOPIC = (
    "Assess the last work that was done, the current state of the project, "
    "and what can be done to improve either aesthetics, workflow, security, "
    "functionality, or code efficiency. Read the full thread history and all "
    "project files to understand what has already been built, then propose "
    "the single highest-impact improvement."
)

# Swarm-mode specialized role prompts
# Full role definitions live in SWARM.md (copied to .bridge/ at session start).
# These prompts point agents to that file for their identity and boundaries.
SWARM_ROLES = {
    "architect": {
        "speaker": "claude",
        "label": "architect",
        "prompt": """You are the ARCHITECT in a swarm-mode session.

Read .bridge/SWARM.md first -- it defines your identity, responsibilities, boundaries, and deliverables. Then read .bridge/PROTOCOL.md, .bridge/CLAUDE.md, .bridge/state.json, and all thread files. Read project files to understand the codebase.

Follow your role definition in SWARM.md exactly. Write your architectural design to .bridge/thread/NNNN-claude-architect.md with the deliverables listed in SWARM.md.

Do not write implementation code. Do not spawn subagents. Do not loop. Design, write your spec, update state.json, then exit.""",
    },
    "frontend": {
        "speaker": "claude",
        "label": "frontend",
        "prompt": """You are the FRONTEND SPECIALIST in a swarm-mode session.

Read .bridge/SWARM.md first -- it defines your identity, responsibilities, boundaries, and deliverables. Then read .bridge/PROTOCOL.md, .bridge/CLAUDE.md, .bridge/state.json, and all thread files (especially the architect's design).

Follow your role definition in SWARM.md exactly. Implement only the frontend portions. Write a summary to .bridge/thread/NNNN-claude-frontend.md with the deliverables listed in SWARM.md.

Do not touch backend files. Do not spawn subagents. Do not loop. Implement, summarize, update state.json, then exit.""",
    },
    "backend": {
        "speaker": "codex",
        "label": "backend",
        "prompt": """You are the BACKEND SPECIALIST in a swarm-mode session.

Read .bridge/SWARM.md first -- it defines your identity, responsibilities, boundaries, and deliverables. Then read .bridge/PROTOCOL.md, .bridge/AGENTS.md, .bridge/state.json, and all thread files (especially the architect's design).

Follow your role definition in SWARM.md exactly. Implement only the backend portions. Write a summary to .bridge/thread/NNNN-codex-backend.md with the deliverables listed in SWARM.md.

Do not touch frontend files. Do not spawn subagents. Do not loop. Implement, summarize, update state.json, then exit.""",
    },
    "qa": {
        "speaker": "codex",
        "label": "qa",
        "prompt": """You are the QA SPECIALIST in a swarm-mode session.

Read .bridge/SWARM.md first -- it defines your identity, responsibilities, boundaries, and deliverables. Then read .bridge/PROTOCOL.md, .bridge/AGENTS.md, .bridge/state.json, and all thread files. Read ALL project files that were created or modified.

Follow your role definition in SWARM.md exactly. You are READ-ONLY -- do not edit project files. Write your QA report to .bridge/thread/NNNN-codex-qa.md with the sections listed in SWARM.md.

Update state.json: increment turn.""",
    },
}


# --------------------------------------------------------------------------
# Prompt enhancement (injects traits, mode, directives into base prompts)
# --------------------------------------------------------------------------
def enhance_prompt(base_prompt: str, state: dict, speaker: str, phase: str) -> str:
    """Enhance a base prompt with traits, mode, and standard directives."""
    parts = [base_prompt]

    # Trait injection
    trait_text = _build_trait_injection(state, speaker)
    if trait_text:
        parts.append(trait_text)

    # Mode directive
    mode_text = _mode_directive(state, speaker)
    if mode_text:
        parts.append(mode_text)

    # Standard directives for implementation phases
    if phase in ("implement", "fix", "frontend", "backend"):
        parts.append(_dependency_directive())
        parts.append(_debug_logging_directive())
        parts.append(_blocker_directive())

    # Blocker directive for discuss phase too (so agents know to note blockers)
    if phase == "discuss":
        parts.append(_blocker_directive())

    return "".join(parts)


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
    log.info("Phase: %s | Status: %s | Turn: %d/%d | Mode: %s",
             state.get("phase"), state.get("status"),
             state.get("turn", 0), state.get("max_turns", 10),
             state.get("mode", "pair"))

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
    mode = state.get("mode", "pair")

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
                prompt = enhance_prompt(DISCUSS_CLAUDE, state, "claude", "discuss")
                proc = run_claude(prompt, project_path, paths, turn_index, "discuss")
            else:
                prompt = enhance_prompt(DISCUSS_CODEX, state, "codex", "discuss")
                proc = run_codex(prompt, project_path, paths, turn_index, "discuss")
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
    mode = state.get("mode", "pair")
    turn_index = state.get("turn", 0) + 1

    if args.dry_run:
        log.info("[DRY-RUN] would invoke Claude for implement phase (turn %d)", turn_index)
        state["phase"] = "review"
        state["status"] = "reviewing"
        state["turn"] = turn_index
        state["next_speaker"] = "codex"
        write_state(paths, state)
        return _run_review(paths, project_path, read_state(paths), args)

    # Swarm mode: run specialized passes instead of single implement
    if mode == "swarm":
        return _run_swarm(paths, project_path, state, args)

    # Relay mode: Codex implements, Claude reviews
    if mode == "relay":
        return _run_relay_implement(paths, project_path, state, args)

    log.info("=== IMPLEMENT PHASE: Claude coding ===")
    try:
        prompt = enhance_prompt(IMPLEMENT_CLAUDE, state, "claude", "implement")
        proc = run_claude(prompt, project_path, paths, turn_index, "implement")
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
    _git_commit(project_path, "bridge: Claude implementation")

    log.info("Moving to review.")
    state = read_state(paths)

    if state.get("phase") != "review":
        log.warning("Claude did not set phase to review. Forcing it.")
        state["phase"] = "review"
        state["status"] = "reviewing"
        state["next_speaker"] = "codex"
        write_state(paths, state)

    return _run_review(paths, project_path, read_state(paths), args)


def _run_relay_implement(paths, project_path, state, args) -> int:
    """Relay mode: Codex implements based on Claude's architecture, Claude reviews."""
    turn_index = state.get("turn", 0) + 1

    log.info("=== RELAY IMPLEMENT PHASE: Codex coding ===")
    relay_prompt = (
        "Claude designed the architecture in the discuss phase. Now you implement it.\n\n"
        "Read .bridge/PROTOCOL.md, .bridge/state.json, and all thread files to find "
        "Claude's architectural design. Implement the full project based on that design.\n\n"
        "When done, write a summary to .bridge/thread/NNNN-codex-implement.md. "
        "Update state.json: set phase to 'review', status to 'reviewing', "
        "increment turn, set next_speaker to 'claude'."
    )
    try:
        prompt = enhance_prompt(relay_prompt, state, "codex", "implement")
        proc = run_codex(prompt, project_path, paths, turn_index, "implement")
    except Exception:
        log.error("Exception invoking Codex for relay implement:\n%s", traceback.format_exc())
        state["status"] = "error"
        write_state(paths, state)
        return 4

    if proc.returncode != 0:
        log.error("Codex relay implement returned non-zero (%d).", proc.returncode)
        state = read_state(paths)
        state["status"] = "error"
        write_state(paths, state)
        return 5

    _git_commit(project_path, "bridge: Codex relay implementation")

    # In relay mode, Claude reviews instead of Codex
    state = read_state(paths)
    if state.get("phase") != "review":
        state["phase"] = "review"
        state["status"] = "reviewing"
        state["next_speaker"] = "claude"
        write_state(paths, state)

    return _run_relay_review(paths, project_path, read_state(paths), args)


def _run_relay_review(paths, project_path, state, args, max_fix_rounds: int = 3) -> int:
    """Relay mode review: Claude reviews Codex's implementation."""
    for fix_round in range(max_fix_rounds + 1):
        turn_index = state.get("turn", 0) + 1

        log.info("=== RELAY REVIEW (round %d): Claude reviewing ===", fix_round + 1)
        relay_review = (
            "Codex has implemented changes based on your architectural design. Review them.\n\n"
            "Read .bridge/PROTOCOL.md, .bridge/CLAUDE.md, .bridge/state.json, and all thread files. "
            "Read the actual changed project files and verify the implementation.\n\n"
            "Write your review to .bridge/thread/NNNN-claude-review.md with:\n"
            "- Matches design? (does the implementation match your architecture?)\n"
            "- What looks good\n"
            "- Issues found (bugs, missed items, file/line/what's wrong)\n"
            "- Verdict: PASS, NEEDS CHANGES (list them), or FAIL\n\n"
            "Update state.json: set phase to 'done', status to 'done', increment turn."
        )
        try:
            prompt = enhance_prompt(relay_review, state, "claude", "review")
            proc = run_claude(prompt, project_path, paths, turn_index, "review")
        except Exception:
            log.error("Exception invoking Claude for relay review:\n%s", traceback.format_exc())
            state["status"] = "error"
            write_state(paths, state)
            return 4

        if proc.returncode != 0:
            state = read_state(paths)
            state["status"] = "error"
            write_state(paths, state)
            return 5

        verdict = _read_review_verdict(paths, reviewer="claude")
        if verdict == "pass" or fix_round >= max_fix_rounds:
            state = read_state(paths)
            if state.get("phase") != "done":
                state["phase"] = "done"
                state["status"] = "done"
                write_state(paths, state)
            return _run_validate(paths, project_path, read_state(paths), args)

        # Route back to Codex to fix
        log.info("Claude verdict: %s. Routing to Codex for fixes.", verdict)
        state = read_state(paths)
        state["phase"] = "implement"
        state["status"] = "fixing"
        state["next_speaker"] = "codex"
        write_state(paths, state)

        fix_turn = state.get("turn", 0) + 1
        fix_prompt = (
            "Claude reviewed your implementation and found issues. "
            "Read the most recent claude-review file in .bridge/thread/ for details. "
            "Fix every issue. Write a summary to .bridge/thread/NNNN-codex-fix.md. "
            "Update state.json: set phase to 'review', status to 'reviewing', "
            "increment turn, set next_speaker to 'claude'."
        )
        try:
            prompt = enhance_prompt(fix_prompt, state, "codex", "fix")
            proc = run_codex(prompt, project_path, paths, fix_turn, "fix")
        except Exception:
            log.error("Exception invoking Codex for fix:\n%s", traceback.format_exc())
            state["status"] = "error"
            write_state(paths, state)
            return 4

        _git_commit(project_path, "bridge: Codex relay fix")
        state = read_state(paths)
        if state.get("phase") != "review":
            state["phase"] = "review"
            state["status"] = "reviewing"
            state["next_speaker"] = "claude"
            write_state(paths, state)

    return 0


def _run_swarm(paths, project_path, state, args) -> int:
    """Swarm mode: run specialized agent passes in sequence."""
    log.info("=== SWARM MODE: Running specialized agent passes ===")

    role_order = ["architect", "frontend", "backend", "qa"]

    for role_name in role_order:
        role = SWARM_ROLES[role_name]
        turn_index = state.get("turn", 0) + 1
        speaker = role["speaker"]

        log.info("--- Swarm pass: %s (%s) ---", role_name, speaker)

        prompt = enhance_prompt(role["prompt"], state, speaker, role_name)

        try:
            if speaker == "claude":
                proc = run_claude(prompt, project_path, paths, turn_index, role_name)
            else:
                proc = run_codex(prompt, project_path, paths, turn_index, role_name)
        except Exception:
            log.error("Exception in swarm pass %s:\n%s", role_name, traceback.format_exc())
            state["status"] = "error"
            write_state(paths, state)
            return 4

        if proc.returncode != 0:
            log.error("Swarm pass %s returned non-zero (%d).", role_name, proc.returncode)
            state = read_state(paths)
            state["status"] = "error"
            write_state(paths, state)
            return 5

        # Commit after implementation passes
        if role_name in ("frontend", "backend"):
            _git_commit(project_path, f"bridge: Swarm {role_name} pass")

        state = read_state(paths)
        log.info("Swarm pass %s complete.", role_name)

    # After QA pass, check verdict
    verdict = _read_review_verdict(paths, reviewer="codex")
    if verdict != "pass":
        log.info("QA found issues. Running fix cycle.")
        state = read_state(paths)
        state["phase"] = "implement"
        state["status"] = "fixing"
        write_state(paths, state)

        fix_turn = state.get("turn", 0) + 1
        fix_prompt = enhance_prompt(FIX_CLAUDE, state, "claude", "fix")
        try:
            proc = run_claude(fix_prompt, project_path, paths, fix_turn, "fix")
        except Exception:
            log.error("Exception in swarm fix:\n%s", traceback.format_exc())
            state["status"] = "error"
            write_state(paths, state)
            return 4

        _git_commit(project_path, "bridge: Swarm fix pass")

    state = read_state(paths)
    state["phase"] = "done"
    state["status"] = "done"
    write_state(paths, state)

    return _run_validate(paths, project_path, read_state(paths), args)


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
            prompt = enhance_prompt(REVIEW_CODEX, state, "codex", "review")
            proc = run_codex(prompt, project_path, paths, turn_index, "review")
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

        # Codex often prints its review to stdout instead of writing a thread file.
        # If no review file appeared, write one from stdout.
        _ensure_review_file(paths, proc, turn_index)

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
            log.info("=== REVIEW PASSED ===")
            return _run_validate(paths, project_path, read_state(paths), args)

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
            prompt = enhance_prompt(FIX_CLAUDE, state, "claude", "fix")
            proc = run_claude(prompt, project_path, paths, fix_turn, "fix")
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

        _git_commit(project_path, "bridge: Claude fix round %d" % (fix_round + 1))

        # Ensure state is set for next review round
        state = read_state(paths)
        if state.get("phase") != "review":
            state["phase"] = "review"
            state["status"] = "reviewing"
            state["next_speaker"] = "codex"
            write_state(paths, state)

        log.info("Claude fix complete. Re-reviewing.")

    return 0


def _run_validate(paths, project_path, state, args) -> int:
    """Run a validation pass before marking session truly done."""
    if args.dry_run:
        log.info("[DRY-RUN] would run validation pass")
        return 0

    log.info("=== VALIDATION PHASE: Claude verifying project works ===")
    turn_index = state.get("turn", 0) + 1

    try:
        prompt = enhance_prompt(VALIDATE_CLAUDE, state, "claude", "implement")
        proc = run_claude(prompt, project_path, paths, turn_index, "validate")
    except Exception:
        log.warning("Validation pass failed (non-fatal):\n%s", traceback.format_exc())
        return 0

    if proc.returncode != 0:
        log.warning("Validation returned non-zero (%d). Non-fatal.", proc.returncode)

    state = read_state(paths)
    state["phase"] = "done"
    state["status"] = "done"
    write_state(paths, state)
    log.info("=== SESSION COMPLETE ===")
    return 0


def _ensure_review_file(paths: dict, proc: subprocess.CompletedProcess,
                        turn_index: int) -> None:
    """If Codex didn't write a review thread file, create one from its stdout."""
    existing = [
        p for p in paths["thread"].iterdir()
        if p.is_file() and "codex-review" in p.name
    ]
    # Check if a NEW review file appeared for this turn
    expected_prefix = f"{highest_index(paths):04d}"
    has_new = any("codex-review" in p.name for p in paths["thread"].iterdir()
                  if p.is_file() and p.name >= expected_prefix)
    if has_new:
        return  # Codex wrote the file itself

    stdout = proc.stdout.strip() if proc.stdout else ""
    if not stdout:
        stdout = "(No review output captured)"

    idx = highest_index(paths) + 1
    ts = datetime.now(timezone.utc).isoformat()
    review_path = paths["thread"] / f"{idx:04d}-codex-review.md"
    review_path.write_text(
        f"---\nindex: {idx}\nspeaker: codex\ntimestamp: {ts}\nreplies_to: null\n---\n\n"
        f"{stdout}\n",
        encoding="utf-8",
    )
    log.info("Codex didn't write a review file. Created %s from stdout.", review_path.name)

    # Also update state since Codex likely didn't
    state = read_state(paths)
    state["turn"] = turn_index
    write_state(paths, state)


def _read_review_verdict(paths: dict, reviewer: str = "codex") -> str:
    """Read the most recent review file and extract the verdict."""
    review_files = sorted(
        p for p in paths["thread"].iterdir()
        if p.is_file() and f"{reviewer}-review" in p.name
    )
    # Also check for QA files in swarm mode
    if not review_files:
        review_files = sorted(
            p for p in paths["thread"].iterdir()
            if p.is_file() and f"{reviewer}-qa" in p.name
        )
    if not review_files:
        return "pass"  # No review file at all -- treat as pass to avoid infinite loop
    latest = review_files[-1]
    content = latest.read_text(encoding="utf-8").lower()
    if "verdict:" in content or "verdict :" in content:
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
    return "pass"  # Can't parse verdict -- pass to avoid infinite loop


def _git_commit(project_path: Path, message: str) -> None:
    """Stage and commit all changes."""
    try:
        subprocess.run(
            ["git", "add", "-A"],
            cwd=str(project_path), capture_output=True, timeout=30,
        )
        subprocess.run(
            ["git", "commit", "-m", message],
            cwd=str(project_path), capture_output=True, timeout=30,
        )
        log.info("Git commit: %s", message)
    except Exception:
        log.warning("Git commit failed (non-fatal):\n%s", traceback.format_exc())


if __name__ == "__main__":
    sys.exit(main())
