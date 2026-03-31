#!/bin/sh
set -eu

src="${BOOTSTRAP_SOURCE:-/app/defaults/agent}"
dst="${BOOTSTRAP_TARGET:-/data/config}"
version="${BOOTSTRAP_VERSION:-unknown}"

mkdir -p "$dst"

if [ -d "$src" ]; then
  find "$src" -mindepth 1 | while IFS= read -r path; do
    rel="${path#$src/}"
    target="$dst/$rel"

    if [ -d "$path" ]; then
      mkdir -p "$target"
      continue
    fi

    mkdir -p "$(dirname "$target")"
    if [ ! -e "$target" ]; then
      cp "$path" "$target"
    fi
  done
fi

printf '%s\n' "$version" > "$dst/.version"
