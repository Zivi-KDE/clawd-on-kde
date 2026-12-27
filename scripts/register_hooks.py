#!/usr/bin/env python3
"""Adds Clawd's hooks to Claude Code's settings.json, or removes them again. Everything else in that file stays as it is.

Usage: register_hooks.py add|remove
"""
import json
import os
import shutil
import sys
import time
from pathlib import Path

CLAUDE = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
SETTINGS = (CLAUDE / "settings.json").resolve()  # a symlink into your dotfiles stays one
MARK = "clawd-overlay/hook.py"
APP = "$HOME/.local/share/clawd-overlay"
PYTHON = "python3" if shutil.which("python3") else f'"{APP}/.venv/bin/python"'  # any version will do for the hook
COMMAND = f'{PYTHON} "{APP}/hook.py" {{event}}'
# Event -> matcher (None where Claude Code has none)
EVENTS = {
    "SessionStart": None,
    "UserPromptSubmit": None,
    "PreToolUse": "*",
    "PostToolUse": "*",
    "PostToolUseFailure": "*",
    "Notification": None,
    "PreCompact": None,
    "Stop": None,
    "StopFailure": None,
    "Interrupt": None,
}


def is_ours(hook) -> bool:
    return isinstance(hook, dict) and MARK in str(hook.get("command", "")).replace('"', "")


def add(hooks: dict) -> int:
    added = 0
    for event, matcher in EVENTS.items():
        groups = hooks.setdefault(event, [])
        if any(is_ours(hook) for group in groups for hook in group.get("hooks", [])):
            continue
        hook: dict = {"type": "command", "command": COMMAND.format(event=event)}
        if event == "PostToolUse":
            hook["async"] = True  # never keeps Claude waiting
        groups.append({**({"matcher": matcher} if matcher else {}), "hooks": [hook]})
        added += 1
    return added


def remove(hooks: dict) -> int:
    removed = 0
    for event in list(hooks):
        kept = []
        for group in hooks[event]:
            others = [hook for hook in group.get("hooks", []) if not is_ours(hook)]
            removed += len(group.get("hooks", [])) - len(others)
            if others or not group.get("hooks"):
                kept.append({**group, "hooks": others})
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]
    return removed


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ("add", "remove"):
        print(__doc__, file=sys.stderr)
        return 2
    is_add = sys.argv[1] == "add"
    if SETTINGS.exists():
        try:
            settings = json.loads(SETTINGS.read_text(encoding="utf-8") or "{}")
        except ValueError as error:
            print(f"{SETTINGS} is not valid JSON ({error}). Nothing was changed.", file=sys.stderr)
            return 1
    elif is_add:
        settings = {}
    else:
        return 0

    hooks = settings.setdefault("hooks", {})
    changed = add(hooks) if is_add else remove(hooks)
    if not hooks:
        del settings["hooks"]
    if not changed:
        print("Claude Code hooks: nothing to change.")
        return 0
    if SETTINGS.exists():
        backup = SETTINGS.with_name(f"settings.json.bak-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(SETTINGS, backup)
        print(f"Backup: {backup}")
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    temp = SETTINGS.with_name("settings.json.clawd-new")
    temp.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(SETTINGS)
    print(f"Claude Code hooks: {changed} {'added' if is_add else 'removed'}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
