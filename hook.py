#!/usr/bin/env python3
"""Uebersetzt Ereignisse aus Claude Code in das, was Clawd gerade tun soll. Aufruf: hook.py <Ereignis> < JSON

Laeuft mit dem `python3` des Systems, auch einem alten (ab 3.6). Darum hier keine neueren Schreibweisen.
"""
import json
import os
import random
import re
import sys
import time

RUNTIME_DIR = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
HERE = f"{RUNTIME_DIR}/clawd-overlay" if os.path.isdir(RUNTIME_DIR) else f"/tmp/clawd-overlay-{os.getuid()}"
STATE_FILE = os.environ.get("CLAWD_STATE") or f"{HERE}/state.json"  # das liest overlay.py

# Sekunden, ab denen etwas einen besonderen Moment wert ist
LONG_TOOL = 60  # ein Befehl, der so lange lief und geklappt hat: gruener Haken
GOOD_TURN = 60  # so lange am Stueck gearbeitet: Pokal
BIG_TURN = 240  # richtig lange: Party

HELPERS = {"Agent", "Task", "Workflow"}
ASKS = {"AskUserQuestion", "ExitPlanMode"}
QUIET = re.compile(r"^(Todo\w*|Task(Create|Update|List|Get|Output|Stop)|EnterPlanMode)$")
# Woerter im Namen eines Werkzeugs, das erste passende zaehlt
KINDS = (
    ("web", {"web", "browser", "chrome", "fetch", "navigate", "url"}),
    ("command", {"bash", "shell", "power", "terminal", "exec", "execute", "command", "run", "monitor"}),
    ("reply", {"reply", "comment", "message", "draft"}),
    ("edit", {"edit", "write", "create", "update", "publish", "insert", "replace", "delete", "add", "notebook"}),
    ("read", {"read", "grep", "glob", "ls", "list", "search", "get", "find", "query", "view", "resolve", "skill", "lsp"}),
)
SHIPS = re.compile(r"\bgit\s+push\b|\bgh\s+(pr|release)\s+create\b|\b(npm|cargo|uv|poetry)\s+publish\b|\btwine\s+upload\b")
TESTS = re.compile(
    r"\b(pytest|vitest|jest|unittest|tox|nox)\b|\b(npm|pnpm|yarn|bun|deno|cargo|go|dotnet|make|gradle|mvn)\s+(run\s+)?test\b"
)
NEEDS_YOU = {"permission_prompt", "elicitation_dialog", "elicitation_url_dialog", "agent_needs_input"}


def for_tool(tool: str):
    if tool in ASKS:
        return "question"
    if tool in HELPERS:
        return "agents"
    if tool == "SendMessage":  # an einen Helfer
        return random.choice(("plane", "screens"))
    if QUIET.match(tool):
        return None
    server, _, name = tool.rpartition("__")  # mcp__server__werkzeug
    words = {w.lower() for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+", name)}
    if re.search(r"chrome|browser", server, re.I):
        words.add("browser")
    if "send" in words:
        return "letter-out"
    return next((kind for kind, known in KINDS if words & known), "thinking-again")


def pick(event: str, data: dict, worked: float):
    """Was er tun soll; None = weitermachen wie bisher. `worked` ist, wie viele Sekunden der Auftrag schon laeuft."""
    tool = str(data.get("tool_name") or "")
    if data.get("agent_id") and event != "Notification":
        return None  # das war ein Helfer, Clawd sieht ihm weiter zu
    if event == "UserPromptSubmit":
        return random.choice(("thinking", "thinking", "thinking-again", "letter-in"))
    if event == "PreToolUse":
        return "background" if (data.get("tool_input") or {}).get("run_in_background") else for_tool(tool)
    if event == "PostToolUse":
        command = str((data.get("tool_input") or {}).get("command") or "") if tool == "Bash" else ""
        if SHIPS.search(command):
            return "rocket"
        if TESTS.search(command) or (tool not in ASKS and (data.get("duration_ms") or 0) >= LONG_TOOL * 1000):
            return "passed"
        return None if QUIET.match(tool) else "thinking-again"
    if event == "PostToolUseFailure":
        return "idle" if data.get("is_interrupt") else "failed" if tool in HELPERS else "oops"
    if event == "Notification":
        kind = data.get("notification_type")
        return "question" if kind in NEEDS_YOU else "letter-in" if kind == "agent_completed" else None
    if event == "PreCompact":
        return "compact"
    if event == "SessionStart":
        return "arrivals" if data.get("source") != "compact" else "thinking-again" if worked else "idle"
    if event == "Stop":
        if worked >= BIG_TURN:
            return "party"
        return "trophy" if worked >= GOOD_TURN else random.choice(("done", "done", "dance"))
    if event == "StopFailure":
        return "usage" if data.get("error") in ("rate_limit", "billing_error") else "offline"
    if event == "Interrupt":
        return "idle"
    return None


def main():
    event = sys.argv[1] if len(sys.argv) > 1 else "PreToolUse"
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        data = {}
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            turns = dict(json.load(f).get("turns") or {})
    except (OSError, ValueError, TypeError, AttributeError):
        turns = {}

    now, session = time.time(), str(data.get("session_id") or "")
    state = pick(event, data, now - turns[session] if session in turns else 0.0)
    if state is None:
        return
    if event == "UserPromptSubmit":
        turns[session] = now
    elif event in ("Stop", "StopFailure", "Interrupt"):
        turns.pop(session, None)
    turns = {key: since for key, since in turns.items() if now - since < 86400}
    temp = f"{STATE_FILE}.{os.getpid()}"
    try:
        os.makedirs(os.path.dirname(STATE_FILE), mode=0o700, exist_ok=True)
        with open(temp, "w", encoding="utf-8") as f:
            json.dump({"state": state, "event": event, "ts": now, "turns": turns}, f)
        os.replace(temp, STATE_FILE)
    except OSError:
        pass


if __name__ == "__main__":
    main()
