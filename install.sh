#!/usr/bin/env bash
# Installs Clawd Overlay for the current user. No root needed.
# Run it again to update: your size and positions (config.json) are kept.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./install.sh [--no-hooks] [--no-alias]
       ./install.sh --uninstall

  --no-hooks   do not touch ~/.claude/settings.json
  --no-alias   do not add the "claude" alias to your shell
  --uninstall  remove everything this script installed
EOF
}

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
app="$HOME/.local/share/clawd-overlay"
bin="$HOME/.local/bin"
desktop="$HOME/.local/share/applications/clawd-overlay.desktop"
begin="# >>> clawd-overlay >>>"
end="# <<< clawd-overlay <<<"

say() { printf '%s\n' "$*"; }
die() { printf 'Error: %s\n' "$*" >&2; exit 1; }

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

command -v python3 >/dev/null || die "python3 is missing."

if [ "$uninstall" = yes ]; then
  python3 "$here/scripts/register_hooks.py" remove
  for rc in "$HOME/.bashrc" "$HOME/.zshrc"; do
    if [ -f "$rc" ] && grep -qF "$begin" "$rc"; then
      cp -p "$rc" "$rc.bak-clawd"
      sed -i --follow-symlinks "/^$begin\$/,/^$end\$/d" "$rc"
      say "Removed the alias from $rc"
    fi
  done
  rm -f "$bin/clawd-overlay" "$bin/claude-with-clawd" "$desktop"
  # Only what was installed: anything of your own in that folder stays.
  rm -rf "$app/.venv" "$app/__pycache__"
  rm -f "$app/overlay.py" "$app/clips.py" "$app/hook.py" "$app/assets/clips.bin.gz" "$app/config.json"
  rmdir "$app/assets" "$app" 2>/dev/null || true
  say "Clawd is gone. Open a new terminal to drop the alias."
  exit 0
fi

[ "$(uname -s)" = Linux ] || die "Clawd Overlay only runs on Linux."
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || die "Python 3.11 or newer is required."
need=2.1.335  # older versions do not know the Interrupt hook
if [ "$hooks" = yes ] && have="$(claude --version 2>/dev/null | grep -oE '^[0-9]+(\.[0-9]+)+')"; then
  [ "$(printf '%s\n' "$need" "$have" | sort -V | head -n1)" = "$need" ] ||
    die "Claude Code $have is too old, the hooks need $need or newer. Run: claude update"
fi
if [ "${XDG_SESSION_TYPE:-}" != wayland ] || [[ "${XDG_CURRENT_DESKTOP:-}" != *KDE* ]]; then
  say "Note: this is made for KDE Plasma on Wayland. Elsewhere Clawd may not stay on top or end up in the wrong place."
fi

say "Copying files to $app"
install -Dm755 "$here/overlay.py" "$app/overlay.py"
install -Dm644 "$here/clips.py" "$app/clips.py"
install -Dm755 "$here/hook.py" "$app/hook.py"
install -Dm644 "$here/assets/clips.bin.gz" "$app/assets/clips.bin.gz"
install -Dm755 "$here/bin/clawd-overlay" "$bin/clawd-overlay"
install -Dm755 "$here/bin/claude-with-clawd" "$bin/claude-with-clawd"

say "Installing PyQt6 and numpy into $app/.venv"
python="$app/.venv/bin/python"
if command -v uv >/dev/null; then
  if ! "$python" -c "" 2>/dev/null; then  # not there yet, or its Python is gone after a system upgrade
    rm -rf "$app/.venv"
    uv venv --quiet --python ">=3.11" "$app/.venv"
  fi
  uv pip install --quiet --python "$python" -r "$here/requirements.txt"
else
  if ! "$python" -m pip --version >/dev/null 2>&1; then
    rm -rf "$app/.venv"
    python3 -m venv "$app/.venv"
  fi
  "$python" -m pip install --quiet --disable-pip-version-check -r "$here/requirements.txt"
fi

mkdir -p "$(dirname "$desktop")"
cat > "$desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Clawd Overlay
Comment=An unofficial desktop companion for Claude Code
Comment[de]=Inoffizielles Desktop-Maskottchen für Claude Code
Exec=$bin/clawd-overlay
Terminal=false
Categories=Utility;
EOF

if [ "$hooks" = yes ]; then
  python3 "$here/scripts/register_hooks.py" add
fi

if [ "$alias" = yes ]; then
  for rc in "$HOME/.bashrc" "$HOME/.zshrc"; do
    [ -f "$rc" ] || continue
    if grep -q 'clawd-overlay' "$rc"; then
      say "$rc already starts Clawd, left as it is."
    else
      [ -z "$(tail -c1 "$rc")" ] || echo >> "$rc"  # the last line may lack its line break
      printf '%s\nalias claude="$HOME/.local/bin/claude-with-clawd"\n%s\n' "$begin" "$end" >> "$rc"
      say "Added an alias to $rc: claude now brings Clawd along."
    fi
  done
fi

say ""
say "Done. Open a new terminal and run: claude"
say "Or start Clawd on his own: clawd-overlay"
case ":$PATH:" in
  *":$bin:"*) ;;
  *) say "Note: $bin is not in your PATH." ;;
esac
