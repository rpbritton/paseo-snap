# paseo-snap

Ubuntu snaps for [Paseo](https://paseo.sh):

- `paseo` — Paseo daemon and CLI, with Node.js bundled.
- `paseo-desktop` — Paseo's official Linux desktop build, which bundles the daemon.

Both are amd64 classic-confinement snaps. Each keeps state under
`~/snap/<snap>/common`, separate from the `.deb` and npm packages. The daemon
listens on `127.0.0.1:6767`, so run one daemon at a time.

## Build

```sh
sudo snap install snapcraft --classic
sudo apt-get install -y patchelf binutils

(cd paseo && snapcraft pack)
(cd paseo-desktop && snapcraft pack)
```

## Install

```sh
sudo snap install --dangerous --classic paseo/paseo_*_amd64.snap
sudo snap install --dangerous --classic paseo-desktop/paseo-desktop_*_amd64.snap
```

CI builds on push and pull requests. Publishing runs daily via
`.github/workflows/publish.yml`.

Packaging code is Apache-2.0.
