#!/usr/bin/env python3
"""Publish the Paseo snaps from upstream stable/beta releases.

Run daily (or manually). For each snap, stable and beta targets are derived
from the upstream release channel. If stable supersedes the beta target, the
beta channel is moved to the stable revision. Existing revisions are reused;
builds happen only when the target version is missing.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GITHUB = "https://api.github.com/repos/getpaseo/paseo/releases?per_page=30"
NPM = "https://registry.npmjs.org/@getpaseo%2Fcli"
STORE = "https://api.snapcraft.io/v2/snaps/info/{}"
SNAPCRAFT = shutil.which("snapcraft") or "/snap/bin/snapcraft"


def fetch(url, headers=None):
    request = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def core(version):
    match = re.match(r"^(\d+)\.(\d+)\.(\d+)", version or "")
    return tuple(map(int, match.groups())) if match else (0, 0, 0)


def upstream():
    headers = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    releases = fetch(GITHUB, headers)

    def latest(prerelease):
        for release in releases:
            if release.get("draft") or bool(release.get("prerelease")) != prerelease:
                continue
            version = release["tag_name"].lstrip("v")
            assets = {asset["name"] for asset in release.get("assets", [])}
            if f"Paseo-{version}-amd64.deb" in assets:
                return version
        return None

    npm = fetch(NPM).get("dist-tags", {})
    return {
        "paseo-desktop": (latest(False), latest(True)),
        "paseo": (npm.get("latest"), npm.get("beta")),
    }


def store_channels(snap):
    try:
        document = fetch(STORE.format(snap), {"Snap-Device-Series": "16"})
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return {}
        raise
    channels = {}
    for entry in document.get("channel-map", []):
        channel = entry.get("channel", {})
        risk = channel.get("risk")
        if channel.get("track") != "latest" or channel.get("architecture") != "amd64":
            continue
        if risk not in ("stable", "beta", "candidate", "edge"):
            continue
        revision = entry.get("revision", 0)
        if risk not in channels or revision > channels[risk]["revision"]:
            channels[risk] = {"version": entry["version"], "revision": revision}
    return channels


def find_revision(channels, version):
    for channel in channels.values():
        if channel["version"] == version:
            return channel["revision"]
    return None


def plan(snap, stable, beta, channels):
    target_beta = beta if beta and core(beta) > core(stable) else stable
    builds, uploads, releases = set(), {}, []

    def need(risk, target):
        current = channels.get(risk, {}).get("version")
        if current == target:
            return
        if risk == "stable" and core(target) < core(current or "0"):
            print(f"{snap}: skip stable downgrade {current} -> {target}")
            return
        if risk == "beta" and target != stable and core(target) < core(current or "0"):
            print(f"{snap}: skip beta downgrade {current} -> {target}")
            return
        revision = find_revision(channels, target)
        if revision:
            releases.append((revision, risk))
        else:
            builds.add(target)
            uploads.setdefault(target, set()).add(risk)

    need("stable", stable)
    if target_beta == stable:
        if channels.get("beta", {}).get("version") != stable:
            if core(stable) < core(channels.get("beta", {}).get("version", "0")):
                print(f"{snap}: skip beta downgrade to {stable}")
            else:
                revision = find_revision(channels, stable)
                if revision:
                    releases.append((revision, "beta"))
                else:
                    builds.add(stable)
                    uploads.setdefault(stable, set()).add("beta")
    else:
        need("beta", target_beta)

    return target_beta, builds, uploads, sorted(set(releases))


def run(args, dry_run, cwd=None):
    print("+ " + " ".join(str(arg) for arg in args))
    if not dry_run:
        subprocess.run([str(arg) for arg in args], cwd=cwd, check=True)


def build(snap, version, dry_run):
    manifest = ROOT / snap / "snapcraft.yaml"
    original = manifest.read_text()
    patched, count = re.subn(
        r'(?m)^version: .*$', f'version: "{version}"', original, count=1
    )
    if count != 1:
        raise SystemExit(f"{manifest}: cannot set version")
    if dry_run:
        print(f"[dry-run] build {snap} {version}")
        return None
    manifest.write_text(patched)
    try:
        run(["sudo", SNAPCRAFT, "pack", "--destructive-mode"], dry_run, ROOT / snap)
    finally:
        manifest.write_text(original)
    artifact = ROOT / snap / f"{snap}_{version}_amd64.snap"
    if not artifact.exists():
        raise SystemExit(f"missing build artifact: {artifact}")
    return artifact


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    for snap, (stable, beta) in upstream().items():
        if not stable:
            print(f"{snap}: no upstream stable release found")
            continue
        channels = store_channels(snap)
        target_beta, builds, uploads, releases = plan(snap, stable, beta, channels)
        print(
            f"{snap}: stable={stable} beta={target_beta} "
            f"store={ {k: v['version'] for k, v in channels.items()} }"
        )
        if not builds and not uploads and not releases:
            print(f"{snap}: up to date")
            continue
        if not channels and not args.dry_run:
            print(f"{snap}: not published yet; do the first upload manually")
            continue
        for version in sorted(builds):
            artifact = build(snap, version, args.dry_run)
            if args.dry_run:
                continue
            channels_to_release = sorted(uploads.get(version, ()))
            command = [SNAPCRAFT, "upload"]
            if channels_to_release:
                command.append("--release=" + ",".join(channels_to_release))
            command.append(artifact)
            run(command, args.dry_run)
        for revision, channel in releases:
            run([SNAPCRAFT, "release", snap, revision, channel], args.dry_run)


if __name__ == "__main__":
    main()
