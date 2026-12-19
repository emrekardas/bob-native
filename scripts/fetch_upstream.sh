#!/usr/bin/env bash
# Fetch the upstream sources this build is made from, each at the ref pinned in a file:
#   UPSTREAM_REF -> github.com/bndrwe/bob        in .upstream/bob   (required)
#   RATTLE_REF   -> github.com/anthropics/rattle in .upstream/rattle (only if RATTLE_REF exists;
#                   the source of the elementary math that scripts/port_rattle_math.py ports)
# then copy Bob's agent skill and MCP server into vendor/bob/.
#
#   scripts/fetch_upstream.sh                 use the pinned refs (a commit SHA or a tag)
#   scripts/fetch_upstream.sh --latest        first move UPSTREAM_REF to Bob's main
#   scripts/fetch_upstream.sh --latest-rattle first move RATTLE_REF to Rattle's main
#
# --latest never moves RATTLE_REF: a new math library can change geometry, so it is a separate,
# deliberate step. Idempotent: an existing checkout is updated in place (shallow fetch, detached
# HEAD), never deleted. It only reads from GitHub; it never pushes or sends anything.
set -euo pipefail

BOB_URL="https://github.com/bndrwe/bob"
RATTLE_URL="https://github.com/anthropics/rattle"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENDOR="$ROOT/vendor/bob"

die() { echo "fetch_upstream: $*" >&2; exit 1; }

latest_bob=0
latest_rattle=0
for arg in "$@"; do
  case "$arg" in
    --latest) latest_bob=1 ;;
    --latest-rattle) latest_rattle=1 ;;
    -h|--help) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown argument: $arg" ;;
  esac
done

# bump_ref URL REF_FILE: write the SHA of URL's main branch to REF_FILE.
bump_ref() {
  local url="$1" file="$2" sha old
  sha="$(git ls-remote "$url" refs/heads/main | awk '{print $1}')"
  [[ "$sha" =~ ^[0-9a-f]{40}$ ]] || die "could not read main's SHA from $url"
  old="$(tr -d '[:space:]' < "$file" 2>/dev/null || true)"
  printf '%s\n' "$sha" > "$file"
  if [ "$old" = "$sha" ]; then echo "$(basename "$file") already at main ($sha)";
  else echo "$(basename "$file"): ${old:-<none>} -> $sha"; fi
}

# read_ref REF_FILE: print the ref in REF_FILE, checked.
read_ref() {
  local file="$1" ref
  [ -f "$file" ] || die "$(basename "$file") not found at $file"
  ref="$(tr -d '[:space:]' < "$file")"
  [ -n "$ref" ] || die "$(basename "$file") is empty"
  [[ "$ref" =~ ^[A-Za-z0-9._/-]+$ ]] || die "$(basename "$file") has unexpected characters: $ref"
  printf '%s' "$ref"
}

# checkout URL DEST REF: make DEST a shallow checkout of URL at REF, in place; print the commit.
checkout() {
  local url="$1" dest="$2" ref="$3" label head target u
  label="$(basename "$dest")"
  g() { git -C "$dest" "$@"; }
  if [ ! -d "$dest/.git" ]; then
    [ ! -e "$dest" ] || [ -z "$(ls -A "$dest")" ] || die "$dest exists but is not a git checkout; move it away first"
    mkdir -p "$dest"
    g init -q
    g remote add origin "$url"
  fi
  u="$(g remote get-url origin 2>/dev/null || true)"
  [ "${u%.git}" = "$url" ] || die "$dest has origin '$u', expected $url"
  [ -z "$(g status --porcelain --untracked-files=no)" ] || die "$dest has local changes; refusing to touch it"

  head="$(g rev-parse -q --verify HEAD 2>/dev/null || true)"
  target=""
  # A full SHA cannot move: skip the network if it is already checked out.
  if [[ "$ref" =~ ^[0-9a-f]{40}$ ]] && [ "$head" = "$ref" ]; then target="$ref"; fi
  if [ -z "$target" ]; then
    echo "$label: fetching $ref from $url" >&2
    if [[ "$ref" =~ ^[0-9a-f]{40}$ ]]; then
      g fetch -q --depth 1 --no-tags origin "$ref"
    else
      # A tag (or branch) name: try it as a tag first, then as given.
      g fetch -q --depth 1 --no-tags origin "refs/tags/$ref" 2>/dev/null \
        || g fetch -q --depth 1 --no-tags origin "$ref" \
        || die "could not fetch '$ref' from $url"
    fi
    target="$(g rev-parse 'FETCH_HEAD^{commit}')"
  fi
  if [ "$head" = "$target" ]; then
    echo "$label: already at $target" >&2
  else
    g -c advice.detachedHead=false checkout -q --detach "$target"
    echo "$label: ${head:-<empty>} -> $target" >&2
  fi
  printf '%s' "$target"
}

# ---- Bob (required)
[ "$latest_bob" = 1 ] && bump_ref "$BOB_URL" "$ROOT/UPSTREAM_REF"
BOB_REF="$(read_ref "$ROOT/UPSTREAM_REF")"
BOB_DIR="$ROOT/.upstream/bob"
bob_commit="$(checkout "$BOB_URL" "$BOB_DIR" "$BOB_REF")"

# Vendor Bob's agent skill and MCP server, so they follow upstream on every update.
# Copied verbatim: do not edit files under vendor/bob by hand.
for sub in skills tools/mcp; do
  [ -d "$BOB_DIR/$sub" ] || die "upstream Bob has no $sub/ at $bob_commit"
  mkdir -p "$VENDOR/$sub"
  rsync -a --delete --exclude '__pycache__' --exclude '*.pyc' "$BOB_DIR/$sub/" "$VENDOR/$sub/"
done
cp "$BOB_DIR/LICENSE" "$VENDOR/LICENSE"
cat > "$VENDOR/SOURCE" <<EOF
Copied verbatim by scripts/fetch_upstream.sh from $BOB_URL
ref:    $BOB_REF
commit: $bob_commit
paths:  skills/ tools/mcp/ LICENSE
Do not edit these files by hand; rerun scripts/fetch_upstream.sh.
EOF
echo "vendor/bob: synced (skills/, tools/mcp/, LICENSE) from $bob_commit"

# ---- Rattle (only once RATTLE_REF exists)
if [ "$latest_rattle" = 1 ]; then
  bump_ref "$RATTLE_URL" "$ROOT/RATTLE_REF"
fi
if [ -f "$ROOT/RATTLE_REF" ]; then
  RATTLE_REF="$(read_ref "$ROOT/RATTLE_REF")"
  checkout "$RATTLE_URL" "$ROOT/.upstream/rattle" "$RATTLE_REF" >/dev/null
else
  echo "rattle: no RATTLE_REF, skipped"
fi
