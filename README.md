Unofficial native macOS build of Bob (github.com/bndrwe/bob)

# bob-native

[Bob](https://github.com/bndrwe/bob) is a 3D modeling, lighting and path-tracing engine for AI
agents, by Andrew, under the MIT license. It is written in Rattle, whose compiler only produces
x86-64 Linux binaries, so on a Mac upstream Bob runs through Docker.

This repository builds Bob as a native Apple Silicon (arm64 macOS) binary instead. A script
translates Bob's Rattle source to Rust, and `cargo` compiles it. It is not affiliated with or
endorsed by Bob's author. For Bob itself (the language, examples, issues), go upstream.

## Status

Measured on 2026-12-19 with Bob `0106c9e` (`bob 0.1.3`) and Rattle `3237c14`, by
`scripts/update.sh --no-install`:

- `bob version` and `bob spec` work; `spec` is identical to the text in upstream's `src/lang.rt`.
- `scripts/verify.py`: PASS 100, XPASS 7, NOREF 35, no failures.
  - XPASS: the known-bug reproductions in upstream's `bench/regress/` now pass.
  - NOREF: 35 files have no reference to compare with (18 examples, 9 `bench/steps`, 5
    `bench/photoreal`, 3 `docs/render_compare/equal_time`). They are only checked to run without
    errors.
  - Numeric references: 33 bit-identical, 4 within tolerance (largest relative difference
    5.7e-16), 0 failing. The references were made with `bob 0.1.0`.
  - Render reference (`docs/render_compare/scene.pipe`): PSNR 36.4 dB.
  - No libm transcendental is imported (`nm -u`).
- `scripts/test_rattle_math.py`: the ported math gives the correctly rounded result, or one within
  Rattle's documented bound, for every input tested; `powi` matches Rattle's algorithm bit for bit.
- Upstream's MCP server test (`tools/mcp/test_mcp.py`): 44 of 44 checks pass.
- Speed against upstream (Docker and native Linux): TODO, to be filled in from `scripts/bench.py`.

## Known differences from the official build

These follow from how the two builds are made, and are confirmed in the sources. Others may be
found by verification.

- **Elementary functions** (`sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `atan2`, `exp`, `ln`,
  `powf`, `powi`). These are not taken from macOS's math library. They are translated from
  Rattle's own implementation, at the commit in `RATTLE_REF`, and `scripts/verify.py` checks with
  `nm -u` that the binary imports none of libm's. It is not known which Rattle commit the official
  binary was built with. The table constants in upstream's `dist` binary match the pinned commit
  exactly, but that is indirect evidence. The output has not yet been compared directly with the
  official x86 build's.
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
translates them, builds the result, tests and verifies it, and installs it as `~/.local/bin/bob`. Use `scripts/update.sh --no-install` to stop before
installing. Make sure `~/.local/bin` is on your `PATH`.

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
| `crate/` | The Rust crate. `src/rattle_compat.rs` is written by hand; the other sources are generated. |
| `crate/src/rattle_math/` | Rattle's elementary math in Rust. Generated. |
| `crate/mathcheck/` | A small test harness built from the same `rattle_math` sources as Bob. |
| `scripts/verify.py`, `verify/` | Checks the native build against upstream Bob. |
| `verify/extra/` | Extra test scripts and their expected results, such as the cases from upstream issue #34. |
| `scripts/bench.py` | Speed comparisons. |
| `scripts/update.sh` | The one-command update pipeline. |
| `scripts/install.sh` | Installs the built binary as `~/.local/bin/bob`. |
| `vendor/bob/` | Bob's agent skill (`skills/`) and MCP server (`tools/mcp/`), copied verbatim from upstream with its `LICENSE`. |
| `THIRD_PARTY_NOTICES.md` | Licenses and notices of the code taken from Rattle. Generated. |
| `.upstream/` | The upstream checkouts. Not committed. |

## Generated files are not edited by hand

Generated Rust in `crate/src/` (including `rattle_math/`), everything in `vendor/bob/` and
`THIRD_PARTY_NOTICES.md` are rewritten on every update. Changes made there by hand are lost on the
next run. To change the output, fix `scripts/port.py`, `scripts/port_rattle_math.py`,
`scripts/gen_notices.py` or `crate/src/rattle_compat.rs` and run `scripts/update.sh` again.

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
