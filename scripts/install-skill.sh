#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)"
SRC="$ROOT/skills/pulse"

if [ ! -f "$SRC/SKILL.md" ]; then
  echo "error: $SRC/SKILL.md not found" >&2
  exit 1
fi

install_one() {
  dest="$1"
  mkdir -p "$(dirname "$dest")"
  rm -rf "$dest"
  cp -R "$SRC" "$dest"
  echo "installed Pulse skill -> $dest"
}

if [ "${1:-}" = "--dir" ]; then
  [ -n "${2:-}" ] || { echo "usage: $0 [--dir PATH]" >&2; exit 2; }
  install_one "$2"
  exit 0
fi

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
  echo "usage: $0 [--dir PATH]"
  echo "Installs skills/pulse/ into ~/.agents/skills/pulse (and ~/.gemini/config/skills/pulse if ~/.gemini/config exists)."
  exit 0
fi

install_one "$HOME/.agents/skills/pulse"
if [ -d "$HOME/.gemini/config" ]; then
  install_one "$HOME/.gemini/config/skills/pulse"
fi
