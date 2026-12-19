Unofficial native macOS build of Bob (github.com/bndrwe/bob)

# bob-native

[Bob](https://github.com/bndrwe/bob) is a 3D modeling, lighting and path-tracing engine for AI
agents, by Andrew, under the MIT license. It is written in Rattle, whose compiler only produces
x86-64 Linux binaries, so on a Mac upstream Bob runs through Docker.

This repository builds Bob as a native Apple Silicon (arm64 macOS) binary instead. A script
translates Bob's Rattle source to Rust, and `cargo` compiles it. It is not affiliated with or
endorsed by Bob's author. For Bob itself (the language, examples, issues), go upstream.

## Status

Measured on 2026-12-19 with Bob `607eab3` (`bob 0.1.5`) and Rattle `3237c14`, by
`scripts/update.sh --no-install`:

- **Same output as the official binary.** The `capture-reference` workflow ran upstream's
  `dist/bob-linux-x86_64` (`bob 0.1.5`, sha256 `4e4ab0d389d9…`) on a GitHub-hosted AMD EPYC 9V45
  and captured its results. Against that capture (`scripts/verify.py --ref <capture> --render-smoke`):
  PASS 169, XPASS 7, no failures, and every file has a reference.
  - All 1,008 numeric values compared are bit-identical. The 4 within tolerance are against
    upstream's older `bob 0.1.0` figures (largest relative difference 5.7e-16), not the capture.
  - All 75 small renders are pixel-identical. 7 more scenes need HDR pictures that upstream
    downloads separately, so neither binary rendered them.
  - `verify/ci/math_probe.py check`: all 18,538 elementary-function results are bit-identical.
  - The same check passed for `bob 0.1.3` (818 values, 67 renders) before this update.
- `bob version` and `bob spec` work; `spec` is identical to the text in upstream's `src/lang.rt`.
- `scripts/verify.py` without a capture: PASS 126, XPASS 7, NOREF 43, no failures.
  - XPASS: the known-bug reproductions in upstream's `bench/regress/` now pass.
  - NOREF: 43 files have no reference of upstream's own to compare with (26 examples, 9
    `bench/steps`, 5 `bench/photoreal`, 3 `docs/render_compare/equal_time`). The capture above
    covers them.
  - Numeric references: 33 bit-identical, 4 within tolerance (largest relative difference
    5.7e-16), 0 failing. The references were made with `bob 0.1.0`. The cause of the 4
    differences has not been isolated. A candidate is the later upstream change e473757
    ("rotations by multiples of 90 degrees are exact").
  - Render reference (`docs/render_compare/scene.pipe`): PSNR 36.4 dB.
  - No libm transcendental is imported (`nm -u`).
- `scripts/test_rattle_math.py`: the ported math gives the correctly rounded result, or one within
  Rattle's documented bound, for every input tested; `powi` matches Rattle's algorithm bit for bit.
- Upstream's MCP server test (`tools/mcp/test_mcp.py`): 44 of 44 checks pass.
- Renders are deterministic: 27 scenes rendered twice at 160x120 give byte-identical PNGs
  (`scripts/verify.py --determinism`), and 6 scenes at 320x240 give byte-identical PNGs with 1, 3
  and 7 threads.
- The capture is not committed (12 MB). [`verify/ci/`](verify/ci/README.md) holds the kit to
  make it again: `capture.sh` and `math_probe.py` on any x86-64 Linux machine, or the
  `capture-reference` GitHub Actions workflow, which takes about half a minute.

## Speed

The speed figures were measured with `bob 0.1.3` and have not been measured again for 0.1.5.

### Against the official binary, on the same machine

The `bench-x86` workflow ([`verify/ci/bench.sh`](verify/ci/bench.sh)) builds this port for x86-64
Linux and times it against upstream's official binary on one GitHub-hosted machine (AMD EPYC 9V45,
4 vCPUs, 2026-12-19, `bob 0.1.3`). It first checks that both port builds give the official
binary's results (818 values bit-identical, every small render pixel-identical). Full tables are in
[`verify/BENCH-x86.md`](verify/BENCH-x86.md). Each ratio is the official binary's time over the
port's, so above 1 means the port is faster.

| | port, `target-cpu=x86-64-v3` | port, default x86-64 |
|---|---|---|
| Renders (20 scenes) | **1.22x** (every scene between 1.14x and 1.29x) | 0.87x |
| Modelling (`eval_ms`, 32 tasks) | 1.02x | 0.88x |
| Whole process (`eval --out x.glb`, 32 tasks) | 0.82x | 0.73x |
| Process start (`bob version`) | 0.37x (0.57 ms against 0.21 ms) | 0.34x |

- x86-64-v3 (AVX2, FMA, BMI) is the level Rattle compiles for. Rust's default x86-64 target is the
  baseline without them, and is slower. The Mac build is built for the M1 family's full
  instruction set (see below), the same way the x86-64-v3 build is.
- The official binary is a static executable. This one loads the system's C library at start, which
  costs about 0.35 ms, so every whole-process run is slower by 0.15 to 0.56 ms.
- The official binary was timed again at the end of the job. Its ratio to its own first run, 0.94x
  for process start and 0.99x to 1.00x elsewhere, is the noise of this measurement.

### On a Mac, against upstream's published figures

Measured on an Apple M5 Pro (18 cores) on 2026-12-19; details in
[`verify/BENCH.md`](verify/BENCH.md). The upstream figures come from upstream's `bench/results`,
taken on a 4-core Xeon at 2.1 GHz under Linux with `bob 0.1.0`. That is different hardware, OS
and Bob version, so the ratios are a rough guide, not a like-for-like comparison.

- Modelling (`eval_ms`, inside the process), over 32 tasks: 2.05x faster (geometric mean).
- Whole process (`eval --out x.glb`, wall time): 0.91x, so slightly slower overall. Starting a
  process takes about 2.5 ms on macOS, against 0.97 ms on upstream's Linux machine. Small tasks
  are therefore slower end to end, and the larger ones are faster: `pipe_tee` is 1.60x.
- Render: `docs/render_compare/scene.pipe` at 640x480 and 16 samples per pixel takes 151 ms.
  Upstream gives about 2.4 s for it, on a loaded 4-core machine.

The binary is built for Rust's default `aarch64-apple-darwin` CPU, `apple-m1`: building with
`-C target-cpu=apple-m1` gives a byte-identical binary, so it runs on any Apple Silicon Mac.
`-C target-cpu=native` was measured too. Its difference was within the noise (0.9% slower), so it
is not used.

## Known differences from the official build

These follow from how the two builds are made, and are confirmed in the sources. Others may be
found by verification.

- **Elementary functions** (`sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `atan2`, `exp`, `ln`,
  `powf`, `powi`). These are not taken from macOS's math library. They are translated from
  Rattle's own implementation, at the commit in `RATTLE_REF`, and `scripts/verify.py` checks with
  `nm -u` that the binary imports none of libm's. It is not known which Rattle commit the official
  binary was built with. The table constants in upstream's `dist` binary match the pinned commit
  exactly, and `verify/ci/math_probe.py` finds no difference from the official binary's results
  on 18,538 inputs.
- **Panics.** Both builds abort without unwinding and print the same `panicked: ...` message. The
  official build dies by `SIGILL` (exit status 132 in a shell), and this one by `SIGABRT` (134).
- **Write errors.** `cli` names a failed write to standard output by its Linux error number (5,
  11, 28, 32). Numbers 5, 28 and 32 mean the same on macOS. A "resource temporarily unavailable"
  error, which is 35 on macOS, gets the generic message `failed printing to stdout`.

## Requirements

- An Apple Silicon Mac.
- Rust (stable) with `cargo`. The scripts add `~/.cargo/bin` to `PATH` themselves.
- Python 3 and git.
- No Docker.

## Build and install

```sh
scripts/update.sh
```

This fetches Bob at the commit in `UPSTREAM_REF` and Rattle at the commit in `RATTLE_REF`,
translates them, builds the result, tests and verifies it, and installs it as `~/.local/bin/bob`.
Make sure `~/.local/bin` is on your `PATH`.

To build and verify first and install afterwards:

```sh
scripts/update.sh --no-install
scripts/install.sh
```

`scripts/install.sh` copies `crate/target/release/bob` to `~/.local/bin/bob`, or to
`$BOB_INSTALL_DIR/bob` when that is set. If an earlier, non-native `bob` is there, it keeps a copy
as `bob.pre-native.bak`. It warns when the folder is not on `PATH`, or when another `bob` comes
first.

Do not run upstream's `tools/install.sh` for this build: it installs the Docker-based version.

## Updating to a new Bob

Bob changes often. To move to upstream's latest `main`, run:

```sh
scripts/update.sh --latest
```

It writes upstream `main`'s current SHA to `UPSTREAM_REF`, then runs every step:

1. `scripts/fetch_upstream.sh`: shallow-fetches Bob at `UPSTREAM_REF` (a commit SHA or a tag)
   into `.upstream/bob`, and Rattle at `RATTLE_REF` into `.upstream/rattle`. It also copies Bob's
   agent skill and MCP server into `vendor/bob/`.
2. `scripts/port.py` translates Bob's Rattle source into the Rust crate in `crate/`.
   `scripts/port_rattle_math.py` translates Rattle's elementary math into `crate/src/rattle_math/`.
   `scripts/gen_notices.py` regenerates `THIRD_PARTY_NOTICES.md`.
3. `cargo build --release` in `crate/`, then `scripts/test_rattle_math.py`, which checks the
   ported math against correctly rounded references.
4. `scripts/verify.py --bob crate/target/release/bob`: checks the build against upstream Bob.
5. `scripts/install.sh`: copies the binary to `~/.local/bin/bob`. This runs only if every
   earlier step passed.

The run stops at the first step that fails. Then review the diff (`UPSTREAM_REF`, `RATTLE_REF`,
`THIRD_PARTY_NOTICES.md`, `crate/`, `vendor/`) and commit it. The generated Rust is committed on purpose, so that every Bob update
shows up in the diff.

To pin a specific version, put a SHA or a tag (for example `v0.1.3`) in `UPSTREAM_REF` and run
`scripts/update.sh`.

`--latest` never moves `RATTLE_REF`, because a different math library can change the geometry.
Moving it is a separate, deliberate step: `scripts/update.sh --latest-rattle`.

## Repository layout

| Path | What it is |
| --- | --- |
| `UPSTREAM_REF` | The upstream Bob commit or tag this build is made from. |
| `RATTLE_REF` | The Rattle commit whose elementary math is ported. |
| `scripts/fetch_upstream.sh` | Fetches both upstreams and syncs `vendor/bob/`. It only reads from GitHub. |
| `scripts/port.py` | The Rattle-to-Rust translator for Bob's source. |
| `scripts/port_rattle_math.py` | Translates Rattle's f64 elementary functions into `crate/src/rattle_math/`. |
| `scripts/test_rattle_math.py` | Checks the ported math against correctly rounded references, using `crate/mathcheck/`. |
| `scripts/gen_notices.py` | Writes `THIRD_PARTY_NOTICES.md` from the Rattle checkout. |
| `crate/` | The Rust crate. `src/rattle_compat.rs` (Rattle library parts Rust lacks) and `src/bob_compat.rs` (impls Rust's method lookup needs for Bob's code) are written by hand; the other sources are generated. |
| `crate/src/rattle_math/` | Rattle's elementary math in Rust. Generated. |
| `crate/mathcheck/` | A small test harness built from the same `rattle_math` sources as Bob. |
| `scripts/verify.py`, `verify/` | Checks the native build against upstream Bob. |
| `verify/BENCH.md` | The latest speed measurements, against upstream's published figures. |
| `verify/BENCH-x86.md` | The same-machine comparison with the official binary on x86-64 Linux. |
| `verify/ci/` | A kit to capture reference output from the official binary on x86-64 Linux, and the same-machine benchmark (`bench.sh`). |
| `verify/extra/` | Extra test scripts and their expected results, such as the cases from upstream issue #34. |
| `scripts/bench.py` | Speed comparisons. |
| `scripts/bench_compare.py` | Compares `bench.py` runs made on one machine. |
| `scripts/update.sh` | The one-command update pipeline. |
| `scripts/install.sh` | Installs the built binary as `~/.local/bin/bob`. |
| `vendor/bob/` | Bob's agent skill (`skills/`) and MCP server (`tools/mcp/`), copied verbatim from upstream with its `LICENSE`. |
| `THIRD_PARTY_NOTICES.md` | Licenses and notices of the code taken from Rattle. Generated. |
| `.upstream/` | The upstream checkouts. Not committed. |

## Generated files are not edited by hand

Generated Rust in `crate/src/` (including `rattle_math/`), everything in `vendor/bob/` and
`THIRD_PARTY_NOTICES.md` are rewritten on every update. Changes made there by hand are lost on the
next run. To change the output, fix `scripts/port.py`, `scripts/port_rattle_math.py`,
`scripts/gen_notices.py`, `crate/src/rattle_compat.rs` or `crate/src/bob_compat.rs` and run
`scripts/update.sh` again.

## Agent skill and MCP server

`vendor/bob/` holds upstream's skill and MCP server unchanged, so they match the Bob version being
built. The MCP server finds `bob` on `PATH` or in `~/.local/bin`, or at the path in the `BOB`
environment variable. Nothing here installs them into an agent; see
[`vendor/bob/tools/mcp/README.md`](vendor/bob/tools/mcp/README.md) for how to add them to a client.

## License

MIT, the same as Bob. See [`LICENSE`](LICENSE): the original copyright belongs to Bob's author,
and the translation and build tooling here are covered by the second line. Upstream's own license
is kept with the vendored files in `vendor/bob/LICENSE`.

Code this build takes from other projects, such as the math ported from Rattle, keeps its own
licenses and notices. They are listed in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
