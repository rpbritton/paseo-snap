#!/bin/sh
# Resolve the Paseo desktop version. The publisher writes .publish-version for
# stable/beta builds; local builds default to the latest stable release.
set -eu

project_dir="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"

if [ -f "$project_dir/.publish-version" ]; then
  cat "$project_dir/.publish-version"
  exit 0
fi

version="$(
  curl -fsSL --retry 3 \
    'https://api.github.com/repos/getpaseo/paseo/releases?per_page=30' |
    jq -r '[.[] | select(.draft == false and .prerelease == false) | .tag_name | ltrimstr("v")][0]'
)"
[ -n "$version" ] && [ "$version" != "null" ] || {
  echo "No stable Paseo release found" >&2
  exit 1
}
printf '%s\n' "$version"
