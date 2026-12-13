#!/bin/sh
# Assemble the prime directory for the Paseo desktop snap from the official
# upstream Debian package. Used by snapcraft and by local smoke tests.
#
# Usage: build-payload.sh VERSION DEST WORK
set -eu

version="${1:?usage: $0 VERSION DEST WORK}"
dest="${2:?usage: $0 VERSION DEST WORK}"
work="${3:?usage: $0 VERSION DEST WORK}"
script_dir="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"

deb="Paseo-${version}-amd64.deb"
base="https://github.com/getpaseo/paseo/releases/download/v${version}"

mkdir -p "$work" "$dest"
cd "$work"

if [ ! -f "$deb" ]; then
  curl -fL --retry 3 --retry-delay 2 -o "$deb" "$base/$deb"
fi
# Stable releases publish SHA256SUMS-desktop-linux.txt; prereleases currently
# do not. Verify when present, but do not block prerelease builds on it.
rm -f SHA256SUMS-desktop-linux.txt
if curl -fL --retry 3 --retry-delay 2 \
  -o SHA256SUMS-desktop-linux.txt \
  "$base/SHA256SUMS-desktop-linux.txt"; then
  awk -v f="$deb" '$2 == f' SHA256SUMS-desktop-linux.txt > "$deb.sha256"
  if [ ! -s "$deb.sha256" ]; then
    echo "No checksum for $deb in SHA256SUMS-desktop-linux.txt" >&2
    exit 1
  fi
  sha256sum -c "$deb.sha256"
elif [ "${version#*-}" = "$version" ]; then
  echo "Missing checksums for stable release $version" >&2
  exit 1
else
  echo "No checksums for prerelease $version; relying on HTTPS" >&2
fi

if [ "$(dpkg-deb -f "$deb" Architecture)" != "amd64" ]; then
  echo "Unexpected Debian architecture in $deb" >&2
  exit 1
fi
deb_version="$(dpkg-deb -f "$deb" Version | tr '~' '-')"
if [ "$deb_version" != "$version" ]; then
  echo "Debian package version does not match $version" >&2
  exit 1
fi

dpkg-deb -x "$deb" "$dest"

# Launch through a wrapper that keeps the daemon and Electron state inside the
# snap's per-instance common directory.
install -Dm755 "$script_dir/../snap/local/launch" "$dest/bin/paseo-desktop"
install -Dm755 "$script_dir/../snap/local/cli" "$dest/bin/paseo-cli"

# The desktop app can install this shim into ~/.local/bin as `paseo`. That
# invocation runs outside snapd, so default its state to the same snap common
# directory as the GUI instead of ~/.paseo.
cli="$dest/opt/Paseo/resources/bin/paseo"
awk '
  { print }
  /^RESOURCES_DIR=/ && !added {
    print ""
    print "# Installed into ~/.local/bin, this runs outside snapd. Keep state"
    print "# in the snap instance common directory."
    print "if [ -z \"${PASEO_HOME:-}\" ]; then"
    print "  case \"$SCRIPT_PATH\" in"
    print "    /snap/*/*)"
    print "      snap_name=${SCRIPT_PATH#/snap/}"
    print "      snap_name=${snap_name%%/*}"
    print "      PASEO_HOME=\"${HOME}/snap/${snap_name}/common/paseo\""
    print "      export PASEO_HOME"
    print "      ;;"
    print "  esac"
    print "fi"
    added=1
  }
' "$cli" > "$cli.new"
mv "$cli.new" "$cli"
chmod 755 "$cli"
grep -q 'snap_name=' "$cli"

# The snap store, not the app, owns updates. The Debian payload ships a
# package-type marker that makes electron-updater install a .deb with dpkg.
# Remove it so that path is impossible from inside the snap.
rm -f "$dest/opt/Paseo/resources/package-type"

# Default the in-app updater to "off" as well. This is a byte-for-byte patch of
# the asar (same length, so all offsets stay valid) and is checked so a future
# upstream default does not silently re-enable self-updates.
asar="$dest/opt/Paseo/resources/app.asar"
count="$(LC_ALL=C grep -a -o 'mode: "automatic"' "$asar" | wc -l | tr -d ' ')"
if [ "$count" -ne 1 ]; then
  echo "Expected one updater default in app.asar, found $count" >&2
  exit 1
fi
perl -0pi -e 's/mode: "automatic"/mode: "off"      /' "$asar"
count="$(LC_ALL=C grep -a -o 'mode: "off"      ' "$asar" | wc -l | tr -d ' ')"
if [ "$count" -ne 1 ]; then
  echo "Failed to disable the in-app updater default" >&2
  exit 1
fi

echo "Paseo desktop payload assembled in $dest"
