#!/bin/sh
# Capture a reference from Bob's official Linux binary, on an x86-64 Linux machine.
#
#   sh verify/ci/capture.sh [OUT_DIR]
#
# Run from a copy of this repository. It
#   1. checks that this is x86-64 Linux with the x86-64-v3 features Rattle compiles for;
#   2. fetches upstream Bob at UPSTREAM_REF into .upstream/bob (read only, from GitHub);
#   3. checks dist/bob-linux-x86_64 against dist/SHA256SUMS;
#   4. runs scripts/verify.py --capture (eval JSON of every scene, plus small renders) and
#      verify/ci/math_probe.py run (the elementary functions, bit for bit) with that binary;
#   5. writes OUT_DIR (default verify/refs/linux-<bob version>) and OUT_DIR.tar.gz.
# It reads nothing outside the repository, writes only .upstream/bob and OUT_DIR, and sends nothing.
# Needs: sh, git, python3 (3.8+), sha256sum, network access to github.com.
set -eu

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
cd "$ROOT"

fail() { echo "capture: $*" >&2; exit 1; }

# ---- 1. The machine. Rattle's code generator emits x86-64-v3 code (avx avx2 bmi1 bmi2 fma lzcnt ...,
# rattle/compiler/backend/x86/inst/specs/Level.antt); on a CPU without them the binary dies with
# SIGILL or, under emulation, may compute other bits (upstream issue #34).
[ "$(uname -s)" = Linux ] || fail "this is $(uname -s); the official binary is a Linux executable"
[ "$(uname -m)" = x86_64 ] || fail "this is $(uname -m); run on x86-64 hardware, not under emulation"
flags=$(grep -m1 '^flags' /proc/cpuinfo | cut -d: -f2)
missing=""
# /proc/cpuinfo names: lzcnt is `abm`, SSE4.1/4.2 are `sse4_1`/`sse4_2`.
for f in sse sse2 ssse3 sse4_1 sse4_2 popcnt cmov avx avx2 bmi1 bmi2 fma abm; do
    case " $flags " in *" $f "*) ;; *) missing="$missing $f" ;; esac
done
[ -z "$missing" ] || fail "CPU lacks x86-64-v3 feature(s):$missing"
if grep -qi -m1 '^flags.* hypervisor' /proc/cpuinfo; then
    echo "capture: note: running in a VM (hypervisor flag); fine for hardware virtualisation, not for emulation"
fi

# ---- 2. Upstream Bob at the pinned commit.
REF=$(tr -d ' \n' < UPSTREAM_REF)
[ -n "$REF" ] || fail "UPSTREAM_REF is empty"
if [ ! -d .upstream/bob/.git ]; then
    mkdir -p .upstream/bob
    git -C .upstream/bob init -q
fi
if [ "$(git -C .upstream/bob rev-parse -q --verify HEAD 2>/dev/null || true)" != "$REF" ]; then
    git -C .upstream/bob fetch -q --depth 1 https://github.com/bndrwe/bob "$REF"
    git -C .upstream/bob checkout -q --force FETCH_HEAD
fi
[ "$(git -C .upstream/bob rev-parse HEAD)" = "$REF" ] || fail ".upstream/bob is not at $REF"
[ -z "$(git -C .upstream/bob status --porcelain)" ] || fail ".upstream/bob has local changes"

# ---- 3. The official binary.
BOB="$ROOT/.upstream/bob/dist/bob-linux-x86_64"
(cd .upstream/bob/dist && sha256sum -c SHA256SUMS) || fail "dist/bob-linux-x86_64 does not match SHA256SUMS"
chmod +x "$BOB"
VERSION=$("$BOB" version | awk '{print $2}')
[ -n "$VERSION" ] || fail "the binary printed no version"
OUT=${1:-verify/refs/linux-$VERSION}
[ ! -e "$OUT" ] || fail "$OUT exists; move it away or pass another OUT_DIR"

# ---- 4. Capture.
python3 scripts/verify.py --bob "$BOB" --upstream .upstream/bob --capture "$OUT" --render-smoke
python3 verify/ci/math_probe.py run --bob "$BOB" --out "$OUT/math_probe.json"
{
    echo "upstream_ref $REF"
    echo "repo_ref $(git rev-parse HEAD 2>/dev/null || echo unknown)"
    echo "bob_sha256 $(sha256sum "$BOB" | cut -d' ' -f1)"
    echo "uname $(uname -a)"
    grep -m1 '^model name' /proc/cpuinfo || true
    echo "flags$flags"
} > "$OUT/machine.txt"

# ---- 5. Pack.
tar -czf "$OUT.tar.gz" -C "$(dirname "$OUT")" "$(basename "$OUT")"
echo "capture: wrote $OUT and $OUT.tar.gz"
