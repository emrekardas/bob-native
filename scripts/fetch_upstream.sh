#!/usr/bin/env bash
# Fetch Bob (github.com/bndrwe/bob) at the ref named in UPSTREAM_REF into .upstream/bob,
# then copy Bob's agent skill and MCP server into vendor/bob/.
#
#   scripts/fetch_upstream.sh            use the ref in UPSTREAM_REF (a commit SHA or a tag)
#   scripts/fetch_upstream.sh --latest   first write upstream main's current SHA to UPSTREAM_REF
#
# Idempotent: an existing checkout is updated in place (shallow fetch, detached HEAD), never
# deleted. It only reads from GitHub; it never pushes or sends anything.
set -euo pipefail

UPSTREAM_URL="https://github.com/bndrwe/bob"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REF_FILE="$ROOT/UPSTREAM_REF"
DEST="$ROOT/.upstream/bob"
VENDOR="$ROOT/vendor/bob"

die() { echo "fetch_upstream: $*" >&2; exit 1; }

latest=0
for arg in "$@"; do
  case "$arg" in
    --latest) latest=1 ;;
    -h|--help) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown argument: $arg" ;;
  esac
done

if [ "$latest" = 1 ]; then
  sha="$(git ls-remote "$UPSTREAM_URL" refs/heads/main | awk '{print $1}')"
  [[ "$sha" =~ ^[0-9a-f]{40}$ ]] || die "could not read upstream main's SHA from $UPSTREAM_URL"
  old="$(tr -d '[:space:]' < "$REF_FILE" 2>/dev/null || true)"
  printf '%s\n' "$sha" > "$REF_FILE"
  if [ "$old" = "$sha" ]; then echo "UPSTREAM_REF already at upstream main ($sha)";
  else echo "UPSTREAM_REF: ${old:-<none>} -> $sha"; fi
fi

[ -f "$REF_FILE" ] || die "UPSTREAM_REF not found at $REF_FILE"
REF="$(tr -d '[:space:]' < "$REF_FILE")"
[ -n "$REF" ] || die "UPSTREAM_REF is empty"
[[ "$REF" =~ ^[A-Za-z0-9._/-]+$ ]] || die "UPSTREAM_REF has unexpected characters: $REF"

g() { git -C "$DEST" "$@"; }

if [ ! -d "$DEST/.git" ]; then
  [ ! -e "$DEST" ] || [ -z "$(ls -A "$DEST")" ] || die "$DEST exists but is not a git checkout; move it away first"
  mkdir -p "$DEST"
  g init -q
  g remote add origin "$UPSTREAM_URL"
fi

url="$(g remote get-url origin 2>/dev/null || true)"
[ "${url%.git}" = "$UPSTREAM_URL" ] || die "$DEST has origin '$url', expected $UPSTREAM_URL"
[ -z "$(g status --porcelain --untracked-files=no)" ] || die "$DEST has local changes; refusing to touch it"

head="$(g rev-parse -q --verify HEAD 2>/dev/null || true)"
target=""
if [[ "$REF" =~ ^[0-9a-f]{40}$ ]]; then
  # A full SHA cannot move: skip the network if we already have it checked out.
  [ "$head" = "$REF" ] && target="$REF"
fi

if [ -z "$target" ]; then
  echo "fetching $REF from $UPSTREAM_URL"
  if [[ "$REF" =~ ^[0-9a-f]{40}$ ]]; then
    g fetch -q --depth 1 --no-tags origin "$REF"
  else
    # A tag (or branch) name: try it as a tag first, then as given.
    g fetch -q --depth 1 --no-tags origin "refs/tags/$REF" 2>/dev/null \
      || g fetch -q --depth 1 --no-tags origin "$REF" \
      || die "could not fetch '$REF' from $UPSTREAM_URL"
  fi
  target="$(g rev-parse FETCH_HEAD^{commit})"
fi

if [ "$head" = "$target" ]; then
  echo "upstream: already at $target"
else
  g -c advice.detachedHead=false checkout -q --detach "$target"
  echo "upstream: ${head:-<empty>} -> $target"
fi

# Vendor Bob's agent skill and MCP server, so they follow upstream on every update.
# Copied verbatim: do not edit files under vendor/bob by hand.
for sub in skills tools/mcp; do
  [ -d "$DEST/$sub" ] || die "upstream has no $sub/ at $target"
  mkdir -p "$VENDOR/$sub"
  rsync -a --delete --exclude '__pycache__' --exclude '*.pyc' "$DEST/$sub/" "$VENDOR/$sub/"
done
cp "$DEST/LICENSE" "$VENDOR/LICENSE"
cat > "$VENDOR/SOURCE" <<EOF
Copied verbatim by scripts/fetch_upstream.sh from $UPSTREAM_URL
ref:    $REF
commit: $target
paths:  skills/ tools/mcp/ LICENSE
Do not edit these files by hand; rerun scripts/fetch_upstream.sh.
EOF
echo "vendor/bob: synced (skills/, tools/mcp/, LICENSE) from $target"
