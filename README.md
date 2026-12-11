# paseo-snap

Ubuntu snaps for [Paseo](https://paseo.sh):

- `paseo` — Paseo daemon and CLI, with Node.js bundled.
- `paseo-desktop` — Paseo's official Linux desktop build, which bundles the daemon.

Both are amd64 snaps. Each keeps state under `~/snap/<snap>/common`, separate
from the `.deb` and npm packages.

The daemon defaults to `127.0.0.1:6767`. To run more than one, give each its
own port before starting it:

```sh
paseo daemon config set daemon.listen 127.0.0.1:6768
```

For `paseo-desktop`, point at its snap home:

```sh
paseo --home ~/snap/paseo-desktop/common/paseo \
  daemon config set daemon.listen 127.0.0.1:6769
```

Restart the daemon or desktop app after changing the port.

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
