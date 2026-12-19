#!/usr/bin/env bash
# The one command to run when Bob changes upstream:
#
#   scripts/update.sh              rebuild from the ref in UPSTREAM_REF
#   scripts/update.sh --latest     move UPSTREAM_REF to upstream main first
#   scripts/update.sh --latest-rattle  move RATTLE_REF to Rattle's main first (changes the math
#                                      library, so geometry can change: do it on purpose)
#   scripts/update.sh --no-install stop after verification
#
# Steps: fetch upstream (+ vendor skill/MCP, + Rattle if RATTLE_REF exists)
#        -> translate Rattle to Rust (scripts/port.py, then scripts/port_rattle_math.py if present)
#        -> cargo build --release -> verify against upstream (scripts/verify.py) -> install.
# Any failing step stops the run; nothing is installed unless verification passes.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PATH="$HOME/.cargo/bin:$PATH"

fetch_args=()
install=1
for arg in "$@"; do
  case "$arg" in
    --latest) fetch_args+=(--latest) ;;
    --latest-rattle) fetch_args+=(--latest-rattle) ;;
    --no-install) install=0 ;;
    -h|--help) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "update: unknown argument: $arg" >&2; exit 2 ;;
  esac
done

step() { printf '\n==> %s\n' "$*"; }
need() { [ -e "$1" ] || { echo "update: $1 is missing ($2)" >&2; exit 1; }; }

need scripts/port.py "the Rattle-to-Rust translator"
need scripts/verify.py "the verification suite"
need crate/Cargo.toml "the Rust crate"
command -v python3 >/dev/null || { echo "update: python3 not found" >&2; exit 1; }
command -v cargo >/dev/null || { echo "update: cargo not found (expected in ~/.cargo/bin)" >&2; exit 1; }

step "1/5 fetch upstream"
scripts/fetch_upstream.sh ${fetch_args[@]+"${fetch_args[@]}"}

step "2/5 translate Rattle -> Rust (scripts/port.py)"
python3 scripts/port.py
if [ -e scripts/port_rattle_math.py ]; then
  need RATTLE_REF "the Rattle commit that scripts/port_rattle_math.py ports from"
  echo "--- Rattle elementary math (scripts/port_rattle_math.py)"
  python3 scripts/port_rattle_math.py
fi

step "3/5 build (cargo build --release)"
(cd crate && cargo build --release)
BIN="$ROOT/crate/target/release/bob"
need "$BIN" "cargo build did not produce it"

step "4/5 verify (scripts/verify.py)"
python3 scripts/verify.py --bob "$BIN"

if [ "$install" = 1 ]; then
  step "5/5 install"
  scripts/install.sh
else
  step "5/5 install skipped (--no-install)"
fi

rattle_note=""
[ -d .upstream/rattle/.git ] && rattle_note=", rattle $(git -C .upstream/rattle rev-parse --short HEAD)"
step "done: bob $(git -C .upstream/bob rev-parse --short HEAD)$rattle_note"
git status --short -- UPSTREAM_REF RATTLE_REF crate vendor || true
echo "Review the diff above and commit it."
