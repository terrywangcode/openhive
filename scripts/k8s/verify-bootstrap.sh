#!/bin/sh
set -eu

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

src="$tmpdir/defaults"
dst="$tmpdir/data"

mkdir -p "$src" "$dst"
cat >"$src/HEARTBEAT.md" <<'EOF'
default heartbeat
EOF
cat >"$src/MEMORY.md" <<'EOF'
default memory
EOF

BOOTSTRAP_SOURCE="$src" \
BOOTSTRAP_TARGET="$dst" \
BOOTSTRAP_VERSION="v-test-1" \
  sh scripts/k8s/bootstrap-config.sh

test -f "$dst/HEARTBEAT.md"
test -f "$dst/MEMORY.md"
test "$(cat "$dst/.version")" = "v-test-1"

printf '%s\n' 'custom heartbeat' > "$dst/HEARTBEAT.md"
cat >"$src/NEW.md" <<'EOF'
new default
EOF

BOOTSTRAP_SOURCE="$src" \
BOOTSTRAP_TARGET="$dst" \
BOOTSTRAP_VERSION="v-test-2" \
  sh scripts/k8s/bootstrap-config.sh

test "$(cat "$dst/HEARTBEAT.md")" = "custom heartbeat"
test -f "$dst/NEW.md"
test "$(cat "$dst/.version")" = "v-test-2"

printf '%s\n' "bootstrap verification passed"
