Unofficial native macOS build of Bob (github.com/bndrwe/bob)

# bob-native

[Bob](https://github.com/bndrwe/bob) is a 3D modeling, lighting and path-tracing engine for AI
agents, by Andrew, under the MIT license. It is written in Rattle, whose compiler only produces
x86-64 Linux binaries, so on a Mac upstream Bob runs through Docker.

This repository builds Bob as a native Apple Silicon (arm64 macOS) binary instead. A script
translates Bob's Rattle source to Rust, and `cargo` compiles it. It is not affiliated with or
endorsed by Bob's author. For Bob itself (the language, examples, issues), go upstream.

## Status

- Translation and build: in progress.
- Verification against upstream Bob: TODO, to be filled in once `scripts/verify.py` has run.
- Speed against upstream (Docker and native Linux): TODO, to be filled in from `scripts/bench.py`.

Until those sections are filled in, treat this build as unverified.

## Requirements

- An Apple Silicon Mac.
- Rust (stable) with `cargo`. The scripts add `~/.cargo/bin` to `PATH` themselves.
- Python 3 and git.
- No Docker.

## Build and install

```sh
scripts/update.sh
```

This fetches Bob at the commit in `UPSTREAM_REF`, translates it, builds it, verifies it and
installs it as `~/.local/bin/bob`. Use `scripts/update.sh --no-install` to stop before
installing. Make sure `~/.local/bin` is on your `PATH`.

Do not run upstream's `tools/install.sh` for this build: it installs the Docker-based version.

## Updating to a new Bob

Bob changes often. To move to upstream's latest `main`, run:

```sh
scripts/update.sh --latest
```

It writes upstream `main`'s current SHA to `UPSTREAM_REF`, then runs every step:

1. `scripts/fetch_upstream.sh`: shallow-fetches Bob at `UPSTREAM_REF` (a commit SHA or a tag)
   into `.upstream/bob`, and copies Bob's agent skill and MCP server into `vendor/bob/`.
2. `scripts/port.py`: translates the Rattle source into the Rust crate in `crate/`.
3. `cargo build --release` in `crate/`.
4. `scripts/verify.py --bob crate/target/release/bob`: checks the build against upstream Bob.
5. `scripts/install.sh`: copies the binary to `~/.local/bin/bob`. This runs only if
   verification passed.

The run stops at the first step that fails. Then review the diff (`UPSTREAM_REF`, `crate/`,
`vendor/`) and commit it. The generated Rust is committed on purpose, so that every Bob update
shows up in the diff.

To pin a specific version, put a SHA or a tag (for example `v0.1.3`) in `UPSTREAM_REF` and run
`scripts/update.sh`.

## Repository layout

| Path | What it is |
| --- | --- |
| `UPSTREAM_REF` | The upstream commit or tag this build is made from. |
| `scripts/fetch_upstream.sh` | Fetches upstream and syncs `vendor/bob/`. It only reads from GitHub. |
| `scripts/port.py` | The Rattle-to-Rust translator. |
| `crate/` | The Rust crate. `src/rattle_compat.rs` is written by hand; the other sources are generated. |
| `scripts/verify.py`, `verify/` | Checks the native build against upstream Bob. |
| `scripts/bench.py` | Speed comparisons. |
| `scripts/update.sh` | The one-command update pipeline. |
| `scripts/install.sh` | Installs the built binary as `~/.local/bin/bob`. |
| `vendor/bob/` | Bob's agent skill (`skills/`) and MCP server (`tools/mcp/`), copied verbatim from upstream with its `LICENSE`. |
| `.upstream/` | The upstream checkout. Not committed. |

## Generated files are not edited by hand

Generated Rust in `crate/src/` and everything in `vendor/bob/` is rewritten on every update.
Changes made there by hand are lost on the next run. To change the output, fix
`scripts/port.py` or `crate/src/rattle_compat.rs` and run `scripts/update.sh` again.

## Agent skill and MCP server

`vendor/bob/` holds upstream's skill and MCP server unchanged, so they match the Bob version being
built. The MCP server finds `bob` on `PATH` or in `~/.local/bin`, or at the path in the `BOB`
environment variable. Nothing here installs them into an agent; see
[`vendor/bob/tools/mcp/README.md`](vendor/bob/tools/mcp/README.md) for how to add them to a client.

## License

MIT, the same as Bob. See [`LICENSE`](LICENSE): the original copyright belongs to Bob's author,
and the translation and build tooling here are covered by the second line. Upstream's own license
is kept with the vendored files in `vendor/bob/LICENSE`.
