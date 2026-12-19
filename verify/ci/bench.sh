#!/bin/sh
# Same-machine speed comparison on x86-64 Linux: Bob's official binary (compiled by Rattle) against
# this port built for x86-64 Linux, on the same scenes, one process at a time.
#
#   sh verify/ci/bench.sh [OUT_DIR] [REPS] [RENDER_REPS]
#
# It
#   1. runs verify/ci/capture.sh OUT_DIR/reference: checks the machine (x86-64-v3), fetches upstream
#      Bob at UPSTREAM_REF, checks the official binary against SHA256SUMS and captures its results;
#   2. builds the port twice: for Rust's default x86-64 CPU, and with -C target-cpu=x86-64-v3, the
#      level Rattle compiles for;
#   3. checks both builds give the official binary's results (scripts/verify.py --ref), so the timings
#      compare the same work; stops if either differs;
#   4. times the three binaries with scripts/bench.py --render (median of REPS runs, RENDER_REPS for
#      renders, each after one warm-up), then the official one again as a drift check, and writes
#      OUT_DIR/compare.md with scripts/bench_compare.py.
# Writes .upstream/bob, crate/target/linux-*, OUT_DIR (default verify/out/bench-x86). Sends nothing.
# Needs: sh, git, python3 (3.8+), sha256sum, cargo, network access to github.com.
set -eu

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
cd "$ROOT"

fail() { echo "bench: $*" >&2; exit 1; }

OUT=${1:-verify/out/bench-x86}
REPS=${2:-11}
RENDER_REPS=${3:-1}
for n in "$REPS" "$RENDER_REPS"; do
    case "$n" in '' | *[!0-9]*) fail "REPS and RENDER_REPS must be whole numbers, got '$n'" ;; esac
done
[ ! -e "$OUT" ] || fail "$OUT exists; move it away or pass another OUT_DIR"
command -v cargo >/dev/null || fail "cargo not found"
mkdir -p "$OUT"

# ---- 1. Machine check, upstream at the pinned commit, and the official binary's results.
sh verify/ci/capture.sh "$OUT/reference"
OFFICIAL="$ROOT/.upstream/bob/dist/bob-linux-x86_64"

# ---- 2. The port, twice. Separate target dirs, so RUSTFLAGS does not rebuild the other one.
(cd crate && cargo build --release --locked --target-dir target/linux-x86-64)
(cd crate && RUSTFLAGS="-C target-cpu=x86-64-v3" cargo build --release --locked --target-dir target/linux-x86-64-v3)
PORT="$ROOT/crate/target/linux-x86-64/release/bob"
PORT_V3="$ROOT/crate/target/linux-x86-64-v3/release/bob"
{
    rustc --version
    sha256sum "$OFFICIAL" "$PORT" "$PORT_V3"
    grep -m1 '^model name' /proc/cpuinfo || true
    echo "cpus $(nproc)"
} > "$OUT/machine.txt"

# ---- 3. Same results as the official binary.
python3 scripts/verify.py --bob "$PORT" --upstream .upstream/bob --ref "$OUT/reference" --render-smoke --out "$OUT/verify-x86-64"
python3 scripts/verify.py --bob "$PORT_V3" --upstream .upstream/bob --ref "$OUT/reference" --render-smoke --out "$OUT/verify-x86-64-v3"

# ---- 4. Timings.
python3 scripts/bench.py --bob "$OFFICIAL" --reps "$REPS" --render-reps "$RENDER_REPS" --render --label "official (Rattle)" --out "$OUT/bench-official"
python3 scripts/bench.py --bob "$PORT_V3" --reps "$REPS" --render-reps "$RENDER_REPS" --render --label "port, x86-64-v3" --out "$OUT/bench-port-v3"
python3 scripts/bench.py --bob "$PORT" --reps "$REPS" --render-reps "$RENDER_REPS" --render --label "port, x86-64" --out "$OUT/bench-port-x86-64"
# The official binary once more, last: its ratio to its own first run is the drift over the job.
python3 scripts/bench.py --bob "$OFFICIAL" --reps "$REPS" --render-reps "$RENDER_REPS" --render --label "official, again" --out "$OUT/bench-official-again"
python3 scripts/bench_compare.py "$OUT/bench-official/bench.json" "$OUT/bench-port-v3/bench.json" "$OUT/bench-port-x86-64/bench.json" "$OUT/bench-official-again/bench.json" > "$OUT/compare.md"
cat "$OUT/compare.md"
echo "bench: wrote $OUT"
