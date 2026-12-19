#!/usr/bin/env bash
# Install the native build as ~/.local/bin/bob (or $BOB_INSTALL_DIR/bob).
# Run after scripts/update.sh has verified the build; update.sh calls this itself.
# This does not run or replace upstream's tools/install.sh (which sets up Docker).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$ROOT/crate/target/release/bob"
DIR="${BOB_INSTALL_DIR:-$HOME/.local/bin}"
DST="$DIR/bob"

[ -x "$SRC" ] || { echo "install: $SRC not found; build it first (scripts/update.sh)" >&2; exit 1; }
mkdir -p "$DIR"

# An earlier Docker-based install leaves a shell-script shim here: keep a copy of it.
if [ -f "$DST" ] && ! file -b "$DST" | grep -q 'Mach-O'; then
  cp -p "$DST" "$DST.pre-native.bak"
  echo "install: kept the previous (non-native) $DST as $DST.pre-native.bak"
fi

# Copy to a new file and rename over the old one: overwriting a signed Mach-O in place
# can get it killed by macOS code signing checks.
tmp="$(mktemp "$DIR/.bob.XXXXXX")"
trap 'rm -f "$tmp"' EXIT
cp "$SRC" "$tmp"
chmod 755 "$tmp"
mv -f "$tmp" "$DST"
trap - EXIT
echo "install: $DST <- $SRC"

case ":$PATH:" in
  *":$DIR:"*) ;;
  *) echo "install: warning: $DIR is not on PATH. Add it, e.g.: echo 'export PATH=\"$DIR:\$PATH\"' >> ~/.zshrc" >&2 ;;
esac
resolved="$(command -v bob 2>/dev/null || true)"
if [ -n "$resolved" ] && [ "$resolved" != "$DST" ]; then
  echo "install: warning: 'bob' on PATH resolves to $resolved, not $DST" >&2
fi
