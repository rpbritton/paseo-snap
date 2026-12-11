# paseo-snap

Ubuntu snaps for [Paseo](https://paseo.sh), the open-source agentic development
environment. The snaps repackage Paseo's official Linux artifacts for the Snap
Store; they do not fork or rebuild Paseo.

Two snaps mirror the two ways Paseo is normally installed:

| Snap | Mirrors | Contents | Command |
| --- | --- | --- | --- |
| `paseo` | Linux `.deb` desktop build | Electron app, bundled daemon, CLI | `paseo` (CLI); app menu for the desktop |
| `paseo-server` | `npm install -g @getpaseo/cli` | Pinned Node.js 22 + official CLI/daemon | `paseo-server` (also `paseo-server.paseo`) |

The snap names were unclaimed on the Snap Store when this repository was
created (2026-12-11). Claim them before publishing.

## Why classic confinement

Both snaps use `confinement: classic`. This is not a shortcut; it is required
by what Paseo does:

- Paseo's daemon launches **the user's own agent CLIs** (`claude`, `codex`,
  `omp`, `opencode`, and 30+ others), plus `git`, `gh`, and the user's shell,
  inside the user's repositories.
- Those binaries live on the host (`~/.local/bin`, `/usr/local/bin`, npm
  global prefixes), and their credentials live in dotfiles such as
  `~/.claude`, `~/.codex`, and `~/.config/gh`.
- Strict confinement cannot execute arbitrary host binaries, and no interface
  grants arbitrary process execution. The `home` interface also excludes most
  dotfiles.

The Snap Store's classic-confinement guidelines cover exactly this case:
"dependent software only available on host" and "access to dot files in
`$HOME`". Classic snaps need manual store approval (typically 3–5 business
days) before they can be published.

## Build

Requirements: Ubuntu with `snapd`, and `snapcraft`. Snapcraft's classic
linter also needs `patchelf` and `binutils` on the host:

```sh
sudo snap install snapcraft --classic
sudo apt-get install -y patchelf binutils
```

Build each snap from its directory:

```sh
(cd paseo && snapcraft pack)
(cd paseo-server && snapcraft pack)
```

Artifacts land next to each `snapcraft.yaml`:

- `paseo/paseo_<version>_amd64.snap`
- `paseo-server/paseo-server_<version>_amd64.snap`

Both build for `amd64` only because upstream publishes Linux desktop binaries
for x86-64 only. Adding `arm64` requires upstream arm64 artifacts and changes to
the build scripts.

## Install locally (before store approval)

```sh
sudo snap install --dangerous --classic ./paseo/paseo_0.20.3_amd64.snap
sudo snap install --dangerous --classic ./paseo-server/paseo-server_0.21.0_amd64.snap
```

Try them:

```sh
paseo --version                  # bundled desktop CLI
snap run paseo.paseo-desktop     # desktop GUI (normally launched from the menu)
paseo-server --version           # headless CLI
paseo-server                     # first-run onboarding / daemon
```

`paseo` is on `PATH` as `/snap/bin/paseo` because the CLI app has the same name
as the snap. The desktop app's own "Install CLI" action is unnecessary under
the snap and should not be used: it creates a symlink into the current snap
revision, which goes stale when the snap refreshes.

## Publish to the Snap Store

1. Claim the names:

   ```sh
   snapcraft login
   snapcraft register paseo
   snapcraft register paseo-server
   ```

2. Request classic confinement for both snaps in the
   [store-requests category](https://forum.snapcraft.io/c/store-requests).
   Paste-ready justification:

   > Paseo is an agentic development environment. Its daemon deliberately
   > launches the user's own, already-installed coding-agent CLIs (Claude
   > Code, Codex, OMP, OpenCode, ...), git, gh, and shells inside the user's
   > repositories, using credentials stored in the user's dotfiles. Strict
   > confinement cannot execute host binaries or read arbitrary dotfiles, and
   > no interface covers arbitrary process execution, so classic confinement
   > is required for the application to function.

3. Upload a build (repeat for the other snap):

   ```sh
   snapcraft upload --release=edge paseo/paseo_0.20.3_amd64.snap
   ```

4. Optional CI publishing. Create a restricted store credential and save its
   contents as the repository secret `SNAPCRAFT_STORE_CREDENTIALS`:

   ```sh
   snapcraft export-login \
     --snaps=paseo,paseo-server \
     --acls=package_access,package_push,package_update,package_release \
     --expires=2027-12-31 \
     snap-store-login.txt
   ```

   `.github/workflows/build.yml` builds both snaps on every push and pull
   request. It only publishes when run manually from the Actions tab, where
   you choose the channel (defaults to `edge`). Promote revisions in the store
   after testing.

## Updating versions

- `paseo/snapcraft.yaml`: set `version` to the GitHub release version. The
  build script downloads `Paseo-<version>-amd64.deb` and verifies both the
  release checksum and the Debian package version.
- `paseo-server/snapcraft.yaml`: set `version` to the npm
  `@getpaseo/cli` version. The build script verifies the installed CLI reports
  that version.
- `paseo-server/scripts/build-payload.sh`: bump `node_version` and
  `node_sha256` together when updating the bundled Node.js runtime.

The two versions can differ: Paseo has published desktop and npm releases on
different schedules.

## What the packaging changes

- **Desktop**: the `.deb` is extracted into the snap. Two deliberate
  modifications are made:
  - `resources/package-type` is removed, so electron-updater cannot try to
    install a `.deb` with `dpkg` from inside the snap.
  - The default in-app update mode is changed from `automatic` to `off` by a
    same-length byte patch of `app.asar`. Snapd owns updates. The build fails if
    the upstream default changes, forcing a review of this patch.
- **Server**: Node.js is bundled from the official tarball (checksum-pinned),
  and `@getpaseo/cli` is installed at build time. The build removes the
  ~355 MB per-platform Claude Code binary shipped by the Anthropic SDK (Paseo
  uses the host's `claude`, as upstream's desktop packaging also does), prunes
  non-linux-x64 `node-pty` prebuilds, and drops the npm toolchain.

## Known limitations

- **Classic approval is a prerequisite.** Until the store approves it,
  installs must use `--dangerous`.
- **One daemon per host.** The desktop app and `paseo-server` both default to
  `~/.paseo` and TCP port 6767. Installing both is fine, but do not run both
  daemons at once.
- **Bring your own agents.** Neither snap bundles Claude Code, Codex, OMP, or
  any other provider; install and authenticate them on the host. `git` and
  (optionally) `gh` should also be installed.
- **Chromium sandbox.** Snaps cannot ship the setuid `chrome-sandbox` helper.
  Paseo's own Linux launcher probes for unprivileged user namespaces and falls
  back to `--no-sandbox` when they are unavailable, which is expected on
  Ubuntu 24.04 with its default user-namespace restrictions.
- **Desktop libraries come from the host.** Like the `.deb`, the desktop snap
  relies on the host's GTK/Electron runtime libraries; install it on a normal
  Ubuntu desktop session.
- **Desktop CLI symlink.** As noted above, prefer `/snap/bin/paseo` over the
  app's "Install CLI" action.

## Repository layout

```
paseo/                      desktop snap (snapcraft.yaml, desktop entry, payload script)
paseo-server/               headless daemon/CLI snap (snapcraft.yaml, wrapper, payload script)
.github/workflows/build.yml build both snaps, optionally publish to the store
```
