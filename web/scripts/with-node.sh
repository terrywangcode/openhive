#!/bin/sh

set -eu

MIN_NODE_VERSION="20.9.0"

split_version() {
  (
    IFS=.
    set -- $1
    printf '%s %s %s\n' "${1:-0}" "${2:-0}" "${3:-0}"
  )
}

version_ge() {
  current_parts="$(split_version "$1")"
  required_parts="$(split_version "$2")"

  current_major="$(printf '%s' "$current_parts" | cut -d' ' -f1)"
  current_minor="$(printf '%s' "$current_parts" | cut -d' ' -f2)"
  current_patch="$(printf '%s' "$current_parts" | cut -d' ' -f3)"
  required_major="$(printf '%s' "$required_parts" | cut -d' ' -f1)"
  required_minor="$(printf '%s' "$required_parts" | cut -d' ' -f2)"
  required_patch="$(printf '%s' "$required_parts" | cut -d' ' -f3)"

  if [ "$current_major" -gt "$required_major" ]; then
    return 0
  fi
  if [ "$current_major" -lt "$required_major" ]; then
    return 1
  fi
  if [ "$current_minor" -gt "$required_minor" ]; then
    return 0
  fi
  if [ "$current_minor" -lt "$required_minor" ]; then
    return 1
  fi
  if [ "$current_patch" -ge "$required_patch" ]; then
    return 0
  fi
  return 1
}

node_version() {
  "$1" -v 2>/dev/null | tr -d '\r\n' | sed 's/^v//'
}

is_supported_node() {
  candidate="$1"
  if [ ! -x "$candidate" ]; then
    return 1
  fi

  version="$(node_version "$candidate")"
  if [ -z "$version" ]; then
    return 1
  fi

  version_ge "$version" "$MIN_NODE_VERSION"
}

find_supported_node() {
  if [ -n "${OPENHIVE_NODE_BIN:-}" ] && is_supported_node "$OPENHIVE_NODE_BIN"; then
    printf '%s\n' "$OPENHIVE_NODE_BIN"
    return 0
  fi

  if command -v node >/dev/null 2>&1; then
    path_node="$(command -v node)"
    if is_supported_node "$path_node"; then
      printf '%s\n' "$path_node"
      return 0
    fi
  fi

  for candidate in \
    "$HOME/.fnm/aliases/default/bin/node" \
    "$HOME/.volta/bin/node" \
    "$HOME/.asdf/shims/node"
  do
    if is_supported_node "$candidate"; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done

  if [ -d "$HOME/.fnm/node-versions" ]; then
    for candidate in "$HOME"/.fnm/node-versions/*/installation/bin/node; do
      if [ -e "$candidate" ] && is_supported_node "$candidate"; then
        printf '%s\n' "$candidate"
        return 0
      fi
    done
  fi

  return 1
}

if [ "$#" -eq 0 ]; then
  echo "Usage: ./scripts/with-node.sh <command> [args...]" >&2
  exit 64
fi

NODE_BIN="$(find_supported_node || true)"
if [ -z "$NODE_BIN" ]; then
  current_node="not found"
  if command -v node >/dev/null 2>&1; then
    current_node="$(node -v 2>/dev/null || printf 'unusable')"
  fi
  echo "OpenHive web commands require Node.js >= $MIN_NODE_VERSION. Set OPENHIVE_NODE_BIN or install a compatible Node version (for example via fnm, Volta, or asdf). Current PATH node: $current_node" >&2
  exit 1
fi

PATH="$(dirname "$NODE_BIN"):$PATH"
export PATH

exec "$@"
