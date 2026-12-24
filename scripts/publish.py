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
REPO = os.environ.get("GITHUB_REPOSITORY")
TOKEN = os.environ.get("GITHUB_TOKEN")
SHA = os.environ.get("GITHUB_SHA", "main")
RUN = os.environ.get("GITHUB_RUN_ID")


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
    if dry_run:
        print(f"[dry-run] build {snap} {version}")
        return None
    project = ROOT / snap
    version_file = project / ".publish-version"
    original = version_file.read_text() if version_file.exists() else None
    version_file.write_text(version + "\n")
    artifact = project / f"{snap}_{version}_amd64.snap"
    try:
        # adopt-info resolves from .publish-version during pull; clear cached
        # pull/build state so a second channel build cannot reuse the first.
        run(["sudo", "rm", "-rf", "parts", "stage", "prime"], dry_run, project)
        run(["sudo", "rm", "-f", artifact], dry_run)
        run(["sudo", SNAPCRAFT, "pack", "--destructive-mode"], dry_run, project)
    finally:
        if original is None:
            version_file.unlink(missing_ok=True)
        else:
            version_file.write_text(original)
    if not artifact.exists():
        raise SystemExit(f"missing build artifact: {artifact}")
    return artifact


def github(method, path, payload=None):
    if not (REPO and TOKEN):
        return None
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {TOKEN}",
    }
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        f"https://api.github.com/repos/{REPO}{path}",
        data=data,
        headers=headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def gh(args):
    print("+ gh " + " ".join(str(arg) for arg in args))
    env = os.environ.copy()
    if TOKEN:
        env.setdefault("GH_TOKEN", TOKEN)
    subprocess.run(["gh", *args], cwd=ROOT, env=env, check=True)


def upstream_url(snap, version):
    if snap == "paseo-desktop":
        return f"https://github.com/getpaseo/paseo/releases/tag/v{version}"
    return f"https://www.npmjs.com/package/@getpaseo/cli/v/{version}"


def github_only(dry_run):
    """Build and publish versioned GitHub releases without the Store."""
    versions = upstream()
    for snap, (stable, beta) in versions.items():
        if not stable:
            print(f"{snap}: no upstream stable release found")
            continue
        targets = [(stable, False)]
        if beta and core(beta) > core(stable):
            targets.append((beta, True))
        for version, prerelease in targets:
            tag = f"{snap}-v{version}"
            artifact = ROOT / snap / f"{snap}_{version}_amd64.snap"
            if dry_run:
                print(f"[dry-run] GitHub release {tag}")
                build(snap, version, True)
                continue
            if not (REPO and TOKEN):
                print("github releases skipped: GITHUB_REPOSITORY/GITHUB_TOKEN unset")
                return
            release = github("GET", f"/releases/tags/{tag}")
            if release is not None:
                names = {asset.get("name") for asset in release.get("assets", [])}
                if artifact.name in names:
                    print(f"{tag}: release and asset already exist")
                    continue
            artifact = build(snap, version, False)
            body = "\n".join(
                [
                    f"Snap: `{snap}`",
                    f"Version: `{version}`",
                    f"Upstream: {upstream_url(snap, version)}",
                    "Built snap attached while Store publishing is pending.",
                ]
            )
            if RUN:
                body += f"\nWorkflow run: https://github.com/{REPO}/actions/runs/{RUN}"
            if release is None:
                args = [
                    "release", "create", tag, str(artifact),
                    "--repo", REPO,
                    "--target", SHA,
                    "--title", f"{snap} {version}",
                    "--notes", body,
                ]
                if prerelease:
                    args.append("--prerelease")
                gh(args)
            else:
                gh(["release", "upload", tag, str(artifact), "--repo", REPO, "--clobber"])


def create_releases(store, dry_run):
    if not (REPO and TOKEN):
        print("github releases skipped: GITHUB_REPOSITORY/GITHUB_TOKEN unset")
        return
    for snap, channels in store.items():
        revisions = {}
        for risk, channel in channels.items():
            entry = revisions.setdefault(
                channel["revision"],
                {"version": channel["version"], "channels": []},
            )
            entry["channels"].append(risk)
        for revision, info in sorted(revisions.items()):
            tag = f"{snap}-v{info['version']}-r{revision}"
            risks = ",".join(sorted(info["channels"]))
            if dry_run:
                print(f"[dry-run] GitHub release {tag} ({risks})")
                continue
            if github("GET", f"/releases/tags/{tag}"):
                continue
            if snap == "paseo-desktop":
                upstream = f"https://github.com/getpaseo/paseo/releases/tag/v{info['version']}"
            else:
                upstream = f"https://www.npmjs.com/package/@getpaseo/cli/v/{info['version']}"
            body = "\n".join(
                [
                    f"Snap: `{snap}`",
                    f"Version: `{info['version']}`",
                    f"Store revision: `{revision}`",
                    f"Channels: {risks}",
                    f"Upstream: {upstream}",
                ]
            )
            if RUN:
                body += f"\nWorkflow run: https://github.com/{REPO}/actions/runs/{RUN}"
            github(
                "POST",
                "/releases",
                {
                    "tag_name": tag,
                    "target_commitish": SHA,
                    "name": f"{snap} {info['version']} (r{revision})",
                    "body": body,
                    "prerelease": "-" in info["version"],
                    "draft": False,
                },
            )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--github-only",
        action="store_true",
        help="Build snapshots and publish versioned GitHub releases without the Store",
    )
    args = parser.parse_args()

    if args.github_only:
        github_only(args.dry_run)
        return

    versions = upstream()
    for snap, (stable, beta) in versions.items():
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

    # Re-read channels after uploads/releases so GitHub release metadata
    # reflects the final channel map.
    create_releases(
        {snap: store_channels(snap) for snap in versions},
        args.dry_run,
    )


if __name__ == "__main__":
    main()
