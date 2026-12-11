#!/bin/sh
# Assemble the prime directory for the Paseo server snap: a pinned Node.js
# runtime plus the official @getpaseo/cli npm package. Used by snapcraft and by
# local smoke tests.
#
# Usage: build-payload.sh VERSION DEST WORK
set -eu

version="${1:?usage: $0 VERSION DEST WORK}"
dest="${2:?usage: $0 VERSION DEST WORK}"
work="${3:?usage: $0 VERSION DEST WORK}"

project_dir="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"

# Pinned independently of the snap version. Update the checksum with the
# tarball from https://nodejs.org/dist/v<version>/SHASUMS256.txt.
node_version="22.24.0"
node_sha256="d97f6cf3dcda8aac8401ffc168b0e6b6debb387a10816752e40e4bc88de33fa2"
node_dirname="node-v${node_version}-linux-x64"
node_tarball="${node_dirname}.tar.xz"
node_base="https://nodejs.org/dist/v${node_version}"

mkdir -p "$work" "$dest"
cd "$work"

if [ ! -f "$node_tarball" ]; then
  curl -fL --retry 3 --retry-delay 2 -o "$node_tarball" "$node_base/$node_tarball"
fi
printf '%s  %s\n' "$node_sha256" "$node_tarball" | sha256sum -c -

if [ ! -d "$node_dirname" ]; then
  tar -xJf "$node_tarball"
fi

rm -rf "$dest/usr"
mkdir -p "$dest/usr" "$dest/bin"
cp -a "$node_dirname/." "$dest/usr/"

export PATH="$dest/usr/bin:$PATH"
npm install --global --prefix "$dest/usr" \
  "@getpaseo/cli@${version}" --no-audit --no-fund

cli="$dest/usr/lib/node_modules/@getpaseo/cli"
nm="$cli/node_modules"

# Paseo drives the user's own provider CLIs. The Anthropic SDK ships a ~355 MB
# per-platform Claude Code binary that Paseo does not use; upstream's desktop
# packaging drops it for the same reason.
rm -rf "$nm"/@anthropic-ai/claude-agent-sdk-*
# Keep only the prebuild this snap's architecture can execute.
if [ -d "$nm/node-pty/prebuilds" ]; then
  find "$nm/node-pty/prebuilds" -mindepth 1 -maxdepth 1 -type d \
    ! -name linux-x64 -exec rm -rf {} +
fi
rm -rf "$nm/node-pty/third_party"

# The npm toolchain is only needed at build time; the daemon runs on node.
rm -rf "$dest/usr/lib/node_modules/npm" \
       "$dest/usr/lib/node_modules/corepack"
rm -f "$dest/usr/bin/npm" "$dest/usr/bin/npx" "$dest/usr/bin/corepack" \
      "$dest/usr/bin/paseo"
rm -rf "$dest/usr/share/doc" "$dest/usr/share/man" "$dest/usr/include"

install -Dm755 "$project_dir/snap/local/paseo" "$dest/bin/paseo"

reported="$("$dest/usr/bin/node" "$cli/dist/index.js" --version)"
if [ "$reported" != "$version" ]; then
  echo "Bundled paseo CLI reports $reported, expected $version" >&2
  exit 1
fi

echo "Paseo server payload assembled in $dest"
