# Paseo snaps

Two Ubuntu snaps for [Paseo](https://paseo.sh), built from upstream artifacts
(no fork).

| Snap | Mirrors | Command |
| --- | --- | --- |
| `paseo` | `npm install -g @getpaseo/cli` (Node 22 bundled) | `paseo` |
| `paseo-desktop` | Linux `.deb` desktop build (bundles the daemon) | `paseo-desktop` |

The names follow prior art: the bare name is the CLI/daemon (`docker`,
`syncthing`, `tailscale`); the GUI gets `-desktop` (`signal-desktop`,
`element-desktop`, `telegram-desktop`). Both names were unclaimed on
2026-12-11.

## Coexistence

Both snaps can be installed together; their binaries are namespaced by snap.
They share `~/.paseo` and TCP port 6767, so run only one daemon at a time. The
native `.deb` plus the npm CLI combination behaves the same way: separate
binaries, shared state and port. Installing the `paseo` snap alongside the npm
CLI also gives two `paseo` commands; `PATH` decides which one wins, so pick one.
Keep CLI and daemon versions aligned when mixing.

The desktop snap is GUI-only. Use the `paseo` snap for CLI work; the desktop
app's "Install CLI" action is unnecessary and points at the current revision,
which goes stale after a refresh.

## Classic confinement

Both snaps use `confinement: classic`. Paseo must start the provider CLIs,
`git`, `gh`, and shells that users installed on the host, and read their
dotfiles. Strict confinement cannot execute host binaries or reach arbitrary
dotfiles, and no interface covers arbitrary process execution.

Classic is **not deprecated**. The Store's current
[classic guidelines](https://snapcraft.io/docs/reference/administration/reviewing-classic-confinement-snaps#supported)
(updated 2026-11-30) list both "AI agent/assistant that runs arbitrary
user-directed code and needs to reach files and programs that aren’t known at
build time" and "running arbitrary command ... developer tool to organize dev
environments" as supported categories. Approval is manual (typically 3–5
business days) and strict is preferred; the
[classic request queue](https://forum.snapcraft.io/c/store-requests/classic-confinement/26)
is active, including agent hosts with the same architecture as Paseo. If a
request is rejected, a strict snap cannot do Paseo's job; the fallback is the
upstream `.deb`/AppImage.

## Build

```sh
sudo snap install snapcraft --classic
sudo apt-get install -y patchelf binutils   # classic linter

(cd paseo && snapcraft pack)
(cd paseo-desktop && snapcraft pack)
```

Versions are resolved at build time, not pinned in `snapcraft.yaml`. A local
build uses `.publish-version` if present, otherwise the latest stable upstream
release. The publisher writes that file temporarily for stable/beta builds.
Both snaps are `amd64` only because upstream publishes Linux desktop artifacts
for x86-64 only. Artifacts:

- `paseo/paseo_<version>_amd64.snap`
- `paseo-desktop/paseo-desktop_<version>_amd64.snap`

## Install locally

```sh
sudo snap install --dangerous --classic paseo/paseo_0.21.0_amd64.snap
sudo snap install --dangerous --classic paseo-desktop/paseo-desktop_0.21.0_amd64.snap

paseo --version
paseo-desktop        # or launch Paseo from the app menu
```

## Publish

Register the names and request classic once:

```sh
snapcraft login
snapcraft register paseo
snapcraft register paseo-desktop
```

Create a restricted store credential and save it as the repository secret
`SNAPCRAFT_STORE_CREDENTIALS`:

```sh
snapcraft export-login --snaps=paseo,paseo-desktop \
  --acls=package_access,package_push,package_update,package_release \
  --expires=2027-12-31 store-login.txt
```

The first revision of each snap needs classic approval. Upload it manually to
`edge`, then wait for approval:

```sh
snapcraft upload --release=edge paseo/paseo_0.21.0_amd64.snap
snapcraft upload --release=edge paseo-desktop/paseo-desktop_0.21.0_amd64.snap
```

After that, `.github/workflows/publish.yml` runs daily at 06:17 UTC (and on
manual dispatch). It resolves stable/beta from the GitHub releases for
`paseo-desktop` and from npm dist-tags for `paseo`, builds only versions
missing from the Store, and publishes:

- the stable target to `stable`;
- the beta target to `beta`;
- when stable supersedes beta, the beta channel is moved to the stable revision.

Snaps not yet on the Store are skipped, so the first manual upload is required.
Each published Store revision also gets a GitHub Release and tag such as
`paseo-desktop-v0.21.0-r1` (version, revision, channels, upstream link). Tags
are created by CI and are unsigned; your commits are unaffected. Use
`workflow_dispatch` with `dry_run` to see the plan without building, uploading,
or creating releases.

## Versions and packaging notes

- No version pin: `adopt-info` resolves the target from `.publish-version` or
  the latest stable upstream. The build scripts verify the artifact version.
- For a local beta build, write the version to `.publish-version` in that
  project (gitignored), run `snapcraft pack`, then remove it.
- `paseo/scripts/build-payload.sh` pins Node (`22.24.0` + SHA-256).
- Desktop build removes `resources/package-type` and sets the in-app updater
  default to `off`; snapd owns updates. The build fails if upstream changes
  that default.
- The CLI build prunes the 355 MB bundled Claude Code binary and non-linux
  `node-pty` prebuilds, then removes npm. Paseo uses the host's `claude`.
- The desktop app uses the host's GTK runtime libraries, like the `.deb`.
  Chromium sandboxing depends on user namespaces; Paseo's launcher falls back
  to `--no-sandbox` when they are unavailable.

Packaging code is Apache-2.0 (see `LICENSE`); Paseo itself is Apache-2.0.
