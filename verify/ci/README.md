# Capturing an x86 reference

The native build is checked against what Bob's official binary (`dist/bob-linux-x86_64`, built by
Rattle for x86-64 Linux) prints for the same scenes. That binary needs a real x86-64 Linux CPU with
x86-64-v3 (AVX2, FMA, BMI, LZCNT); emulation is not good enough (upstream issue #34: Rosetta computes
other bits).

Files here:

- `capture.sh`: the whole capture, one command. Checks the CPU, fetches Bob at `UPSTREAM_REF`,
  checks the binary against `SHA256SUMS`, runs `scripts/verify.py --capture --render-smoke` and
  `math_probe.py run`, and writes `verify/refs/linux-<version>/` and a `.tar.gz` of it.
- `math_probe.py`: sin, cos, tan, asin, acos, atan, atan2, exp, log and pow on about 18,000
  inputs, through Bob's `print()`, which writes each f64 exactly.
- [`.github/workflows/capture-reference.yml`](../../.github/workflows/capture-reference.yml): a
  GitHub Actions workflow that runs `capture.sh` (see below).
- `bench.sh` and [`.github/workflows/bench-x86.yml`](../../.github/workflows/bench-x86.yml): a
  same-machine speed comparison. On one x86-64 Linux machine it captures the official binary's
  results, builds the port for x86-64 and x86-64-v3, checks both builds give those results, times
  all three with `scripts/bench.py --render` (the official binary twice, first and last, as a drift
  check) and writes `compare.md` with `scripts/bench_compare.py`. Start it with
  `gh workflow run bench-x86.yml`; the comparison is on the run's summary page and in the
  `bob-bench-x86` artifact.

## On your own x86-64 Linux machine

Copy the repository there without the build output, for example
`rsync -a --exclude crate/target --exclude crate/mathcheck/target --exclude .upstream bob-native/ host:bob-native/`.
It needs git, python3, sha256sum and access to github.com. Then:

    cd bob-native && sh verify/ci/capture.sh

Bring back `verify/refs/linux-<version>.tar.gz`.

## With GitHub Actions

Start `capture-reference` from the Actions tab, or with `gh workflow run capture-reference.yml`
(it only runs by hand). Then download the artifact `bob-reference-linux-<version>`, for example
with `gh run download <run id> -n bob-reference-linux-<version> --dir verify/refs/linux-<version>`. It needs no secrets and gets a read-only token.

## Comparing on the Mac

    tar -xzf linux-0.1.3.tar.gz -C verify/refs/
    python3 scripts/verify.py --bob crate/target/release/bob --ref verify/refs/linux-0.1.3 --render-smoke
    python3 verify/ci/math_probe.py check --bob crate/target/release/bob --ref verify/refs/linux-0.1.3/math_probe.json

The first compares every geometry field of every part (V, F, tris, WT, NM, B, components, g, vol,
area, bbox) and the smoke renders' PSNR. The second prints, per function, how many of the probe's
results differ from the official binary's: 0 means the ported math matches to the bit.
`math_probe.py` can't see the sign of a zero result, NaN bits or `powi`.
