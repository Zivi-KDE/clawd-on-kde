#!/usr/bin/env bash
# Installs Clawd Overlay for the current user. No root needed.
# Run it again to update: your size and positions (config.json) are kept.
set -euo pipefail

usage() {
  cat <<'END'
Usage: ./install.sh [--no-hooks] [--no-alias]
       ./install.sh --uninstall

  --no-hooks   do not touch Claude Code's settings.json
  --no-alias   do not add the "claude" alias to your shell
  --uninstall  remove everything this script installed
END
}

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
app="$HOME/.local/share/clawd-overlay"
python="$app/.venv/bin/python"
bin="$HOME/.local/bin"
desktop="${XDG_DATA_HOME:-$HOME/.local/share}/applications/clawd-overlay.desktop"
bashrc="$HOME/.bashrc"
zshrc="${ZDOTDIR:-$HOME}/.zshrc"
fish="${XDG_CONFIG_HOME:-$HOME/.config}/fish"
begin="# >>> clawd-overlay >>>"
end="# <<< clawd-overlay <<<"

say() { printf '%s\n' "$*"; }
die() { printf 'Error: %s\n' "$*" >&2; exit 1; }
has() { command -v "$1" >/dev/null 2>&1; }
notes=()
note() { notes+=("$*"); }

# The command that installs a package here: how_to <apt> <dnf> <pacman> <zypper>
how_to() {
  if has apt-get; then say "sudo apt install $1"
  elif has pacman; then say "sudo pacman -S $3"
  elif has zypper; then say "sudo zypper install $4"
  else say "sudo dnf install $2"
  fi
}

find_python() {
  local name
  for name in python3 python3.15 python3.14 python3.13 python3.12 python3.11; do
    if has "$name" && "$name" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
      say "$name"
      return
    fi
  done
  return 1
}

# Lets claude bring Clawd along: add_alias <startup file of bash or zsh>
add_alias() {
  if grep -qs 'clawd-overlay' "$1"; then
    say "$1 already starts Clawd, left as it is."
  elif grep -qsE '^[[:space:]]*(alias[[:space:]]+claude=|function[[:space:]]+claude\b|claude[[:space:]]*\(\))' "$1"; then
    note "$1 has its own alias or function for claude, left as it is. To bring Clawd along, let it run $bin/claude-with-clawd instead."
  else
    [ -z "$(tail -c1 "$1" 2>/dev/null)" ] || echo >> "$1" # the last line may lack its line break
    printf '%s\nalias claude="$HOME/.local/bin/claude-with-clawd"\n%s\n' "$begin" "$end" >> "$1"
    say "Added an alias to $1: claude now brings Clawd along."
  fi
}

hooks=yes alias=yes uninstall=no
for arg in "$@"; do
  case "$arg" in
    --no-hooks) hooks=no ;;
    --no-alias) alias=no ;;
    --uninstall) uninstall=yes ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done

if [ "$uninstall" = yes ]; then
  "$python" -c "" 2>/dev/null || python=python3
  "$python" "$here/scripts/register_hooks.py" remove
  for rc in "$bashrc" "$zshrc"; do
    if grep -qsF "$begin" "$rc"; then
      cp -p "$rc" "$rc.bak-clawd"
      sed -i --follow-symlinks "/^$begin\$/,/^$end\$/d" "$rc"
      say "Removed the alias from $rc"
    fi
  done
  rm -f "$fish/conf.d/clawd-overlay.fish" "$bin/clawd-overlay" "$bin/claude-with-clawd" "$desktop"
  # Only what was installed: anything of your own in that folder stays.
  rm -rf "$app/.venv" "$app/__pycache__"
  rm -f "$app/overlay.py" "$app/clips.py" "$app/hook.py" "$app/assets/clips.bin.gz" "$app/config.json"
  rmdir "$app/assets" "$app" 2>/dev/null || true
  say "Clawd is gone. Open a new terminal to drop the alias."
  exit 0
fi

# ---- Is everything here? Until this is clear, nothing is changed. ----

[ "$(uname -s)" = Linux ] || die "Clawd Overlay only runs on Linux."
uv_hint="Or install uv, which brings its own Python and needs no root: https://docs.astral.sh/uv/"
if ! has uv; then
  if ! system_python="$(find_python)"; then
    found="$(python3 --version 2>/dev/null || echo "none")"
    die "Python 3.11 or newer is required, found: $found.
  Try: $(how_to "python3 python3-venv" python3 python python311)
  $uv_hint"
  fi
  "$system_python" -c 'import ensurepip, venv' 2>/dev/null || die "Python's venv module is missing.
  Try: $(how_to python3-venv python3 python python311)
  $uv_hint"
fi
has pgrep || die "pgrep is missing. Try: $(how_to procps procps-ng procps-ng procps)"
has setsid || die "setsid is missing. Try: $(how_to util-linux util-linux util-linux util-linux)"

if [ "$hooks" = yes ]; then
  need=2.1.335 # older versions do not know the Interrupt hook
  if have="$("$here/bin/claude-with-clawd" --version 2>/dev/null | grep -oE '^[0-9]+(\.[0-9]+)+')"; then
    [ "$(printf '%s\n' "$need" "$have" | sort -V | head -n1)" = "$need" ] ||
      die "Claude Code $have is too old, the hooks need $need or newer. Run: claude update"
  else
    note "Claude Code was not found. Clawd reacts to it as soon as it is installed."
  fi
fi
case "${XDG_CURRENT_DESKTOP:-}:${XDG_SESSION_TYPE:-}" in
  *KDE*:wayland) ;;
  *KDE*:x11) note "This is an X11 session. Clawd only shows up on Wayland: pick \"Plasma (Wayland)\" on the login screen." ;;
  *) note "Clawd is made for KDE Plasma on Wayland. Elsewhere he may not show up, not stay on top or be in the wrong place." ;;
esac

# ---- Packages first: if that fails, an older Clawd keeps working ----

say "Installing PyQt6 and numpy into $app/.venv"
mkdir -p "$app"
no_packages="PyQt6 or numpy could not be installed, the reason is above.
  Ready-made packages exist for x86_64 (glibc 2.34 or newer) and arm64 (glibc 2.39 or newer). Is there a network connection?"
if has uv; then
  if ! "$python" -c "" 2>/dev/null; then # not there yet, or its Python is gone after a system upgrade
    rm -rf "$app/.venv"
    uv venv --quiet --python ">=3.11" "$app/.venv"
  fi
  uv pip install --quiet --python "$python" -r "$here/requirements.txt" || die "$no_packages"
else
  if ! "$python" -m pip --version >/dev/null 2>&1; then
    rm -rf "$app/.venv"
    "$system_python" -m venv "$app/.venv"
  fi
  "$python" -m pip install --quiet --disable-pip-version-check -r "$here/requirements.txt" || die "$no_packages"
fi
problem="$("$python" -c 'import numpy; from PyQt6 import QtDBus, QtWidgets' 2>&1)" ||
  die "PyQt6 does not start: $(tail -n1 <<< "$problem")
  If it names a file such as libEGL.so.1, install the package that contains it."

say "Copying files to $app"
install -Dm755 "$here/overlay.py" "$app/overlay.py"
install -Dm644 "$here/clips.py" "$app/clips.py"
install -Dm755 "$here/hook.py" "$app/hook.py"
install -Dm644 "$here/assets/clips.bin.gz" "$app/assets/clips.bin.gz"
install -Dm755 "$here/bin/clawd-overlay" "$bin/clawd-overlay"
install -Dm755 "$here/bin/claude-with-clawd" "$bin/claude-with-clawd"
mkdir -p "$(dirname "$desktop")"
cat > "$desktop" <<END
[Desktop Entry]
Type=Application
Name=Clawd Overlay
Comment=An unofficial desktop companion for Claude Code
Comment[de]=Inoffizielles Desktop-Maskottchen für Claude Code
Exec=$bin/clawd-overlay
Terminal=false
Categories=Utility;
END

if [ "$hooks" = yes ]; then
  "$python" "$here/scripts/register_hooks.py" add
fi

if [ "$alias" = yes ]; then
  shell="$(basename "${SHELL:-}")" # the login shell: here a missing startup file is created
  if [ -f "$bashrc" ] || [ "$shell" = bash ]; then add_alias "$bashrc"; fi
  if [ -f "$zshrc" ] || [ "$shell" = zsh ]; then add_alias "$zshrc"; fi
  if [ -e "$fish/functions/claude.fish" ]; then
    note "$fish/functions/claude.fish is your own, left as it is. To bring Clawd along, let it run $bin/claude-with-clawd."
  elif [ -d "$fish" ] || [ "$shell" = fish ]; then
    mkdir -p "$fish/conf.d"
    cat > "$fish/conf.d/clawd-overlay.fish" <<'END'
# Written by Clawd Overlay's install.sh: claude brings Clawd along.
if status is-interactive
    alias claude "$HOME/.local/bin/claude-with-clawd"
end
END
    say "Added an alias to $fish/conf.d/clawd-overlay.fish: claude now brings Clawd along."
  fi
  case "$shell" in
    bash|zsh|fish) ;;
    *) note "Your shell is ${shell:-unknown}. There, make claude run $bin/claude-with-clawd yourself." ;;
  esac
fi
case ":$PATH:" in
  *":$bin:"*) ;;
  *) note "$bin is not in your PATH. The command clawd-overlay needs its full path until you add it." ;;
esac
if pgrep -u "$(id -u)" -f '/clawd-overlay/overlay.py' >/dev/null; then
  note "Clawd is on screen, still in the old version. Quit him in his menu, he is back with your next claude."
fi

say ""
if [ "$alias" = yes ]; then say "Done. Open a new terminal and run: claude"; else say "Done. Run: claude-with-clawd"; fi
say "Or start Clawd on his own: clawd-overlay"
for text in "${notes[@]+"${notes[@]}"}"; do
  say ""
  say "Note: $text"
done
