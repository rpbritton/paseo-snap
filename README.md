# paseo-snap

Ubuntu snaps for [Paseo](https://paseo.sh), an agentic development environment.

- `paseo` — headless daemon and CLI.
- `paseo-desktop` — desktop app, including the daemon and CLI.

Both are amd64. Use `paseo` on servers and `paseo-desktop` on a desktop. Each
keeps its state under `~/snap/<snap>/common`.

## Build

Install [Snapcraft](https://snapcraft.io/snapcraft), then:

```sh
sudo snap install snapcraft --classic
(cd paseo && snapcraft pack)
(cd paseo-desktop && snapcraft pack)
```

## Install

```sh
sudo snap install --dangerous --classic paseo/paseo_*_amd64.snap
sudo snap install --dangerous --classic paseo-desktop/paseo-desktop_*_amd64.snap
```

The desktop app starts from the application menu or with `paseo-desktop`. Its
CLI is `paseo-desktop.paseo`:

```sh
paseo-desktop.paseo --help
```

For a bare `paseo` command, add an alias if no other `paseo` command is installed:

```sh
sudo snap alias paseo-desktop.paseo paseo
```

Remove it with `sudo snap unalias paseo`.

CI builds on push and pull requests. Publishing runs daily via
`.github/workflows/publish.yml`.

Packaging code is Apache-2.0.
