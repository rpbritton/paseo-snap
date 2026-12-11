#!/bin/sh
# Resolve the @getpaseo/cli version. The publisher writes .publish-version for
# stable/beta builds; local builds default to the npm latest tag.
set -eu

project_dir="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"

if [ -f "$project_dir/.publish-version" ]; then
  cat "$project_dir/.publish-version"
  exit 0
fi

version="$(curl -fsSL --retry 3 \
  'https://registry.npmjs.org/@getpaseo%2Fcli/latest' | jq -r .version)"
[ -n "$version" ] && [ "$version" != "null" ] || {
  echo "No @getpaseo/cli release found" >&2
  exit 1
}
printf '%s\n' "$version"
