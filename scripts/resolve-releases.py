#!/usr/bin/env python3
"""Resolve upstream Osprey release and nightly tags for the HA add-on sync."""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from typing import Any

REPO = "grayslawson/osprey"
API_BASE = f"https://api.github.com/repos/{REPO}"

# Stable or pre-release (alpha/beta/rc) tags without dev/nightly suffixes.
STABLE_TAG_RE = re.compile(r"^v(\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?)$")
# Immutable nightly tags produced by the Osprey nightly train.
NIGHTLY_TAG_RE = re.compile(r"^nightly-(\d{8})$")
# PEP 440 nightly/dev version embedded in release titles or bodies.
DEV_VERSION_RE = re.compile(r"\b(\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?\.dev\d+)\b")

_PRE_RANK = {"a": 0, "b": 1, "rc": 2, "": 3}
_VER_PARSE_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:(a|b|rc)(\d+))?$")


def _version_sort_key(version: str) -> tuple[int, int, int, int, int]:
    match = _VER_PARSE_RE.match(version)
    if not match:
        return (0, 0, 0, -1, 0)
    major, minor, patch, pre_label, pre_num = match.groups()
    return (
        int(major),
        int(minor),
        int(patch),
        _PRE_RANK[pre_label or ""],
        int(pre_num or 0),
    )


def _api_get(path: str, token: str | None) -> tuple[int, Any]:
    url = f"{API_BASE}{path}"
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "osprey-ha-apps-sync",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return 404, None
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub API {url} returned HTTP {exc.code}: {body}") from exc


def _extract_dev_version(release: dict[str, Any]) -> str:
    for field in ("name", "body"):
        text = release.get(field) or ""
        match = DEV_VERSION_RE.search(text)
        if match:
            return match.group(1)
    return ""


def _resolve_stable(
    token: str | None,
    releases: list[dict[str, Any]],
    override_tag: str | None = None,
) -> tuple[str, str]:
    if override_tag:
        match = STABLE_TAG_RE.match(override_tag)
        if not match:
            raise ValueError(
                f"Stable override ref {override_tag!r} must match vX.Y.Z[aN|bN|rcN]"
            )
        status, rel = _api_get(f"/releases/tags/{override_tag}", token)
        if status == 404 or not isinstance(rel, dict) or rel.get("draft"):
            raise RuntimeError(f"Published release {override_tag!r} not found in {REPO}")
        return override_tag, match.group(1)

    # Prefer /releases/latest (final non-prerelease release).
    status, latest = _api_get("/releases/latest", token)
    if status == 200 and isinstance(latest, dict) and not latest.get("draft"):
        tag = str(latest.get("tag_name") or "")
        match = STABLE_TAG_RE.match(tag)
        if match:
            return tag, match.group(1)

    # While /releases/latest is 404 (e.g. beta phase 0.9.x), pick the newest
    # published non-draft release matching vX.Y.Z[aN|bN|rcN], skipping nightlies.
    candidates: list[tuple[tuple[int, int, int, int, int], str, str, str]] = []
    for rel in releases:
        if rel.get("draft"):
            continue
        tag = str(rel.get("tag_name") or "")
        if tag.startswith("nightly-") or ".dev" in tag:
            continue
        match = STABLE_TAG_RE.match(tag)
        if not match:
            continue
        version = match.group(1)
        published_at = str(rel.get("published_at") or "")
        candidates.append((_version_sort_key(version), published_at, tag, version))

    if not candidates:
        return "", ""
    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    _, _, tag, version = candidates[0]
    return tag, version


def _resolve_edge(
    token: str | None,
    releases: list[dict[str, Any]],
    override_tag: str | None = None,
) -> tuple[str, str]:
    if override_tag:
        if not NIGHTLY_TAG_RE.match(override_tag):
            raise ValueError(
                f"Edge override ref {override_tag!r} must match nightly-YYYYMMDD"
            )
        status, rel = _api_get(f"/releases/tags/{override_tag}", token)
        if status == 404 or not isinstance(rel, dict) or rel.get("draft"):
            raise RuntimeError(f"Published nightly {override_tag!r} not found in {REPO}")
        return override_tag, _extract_dev_version(rel)

    candidates: list[tuple[str, str, str, str]] = []
    for rel in releases:
        if rel.get("draft"):
            continue
        tag = str(rel.get("tag_name") or "")
        match = NIGHTLY_TAG_RE.match(tag)
        if not match:
            continue
        date_key = match.group(1)
        published_at = str(rel.get("published_at") or "")
        dev_ver = _extract_dev_version(rel)
        candidates.append((date_key, published_at, tag, dev_ver))

    if not candidates:
        return "", ""
    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    _, _, tag, dev_ver = candidates[0]
    return tag, dev_ver


def _write_outputs(values: dict[str, str]) -> None:
    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as fh:
            for key, value in values.items():
                if "\n" in value or "\r" in value:
                    raise ValueError(f"Output {key!r} contains newline")
                fh.write(f"{key}={value}\n")
    for key, value in values.items():
        print(f"{key}={value}")


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or None
    event_name = os.environ.get("EVENT_NAME", "").strip()
    event_action = os.environ.get("EVENT_ACTION", "").strip()
    channel = (os.environ.get("INPUT_CHANNEL") or "all").strip().lower()
    explicit_ref = (os.environ.get("INPUT_REF") or "").strip()
    dispatch_tag = (os.environ.get("DISPATCH_TAG") or "").strip()
    dispatch_version = (os.environ.get("DISPATCH_VERSION") or "").strip()

    if channel not in {"all", "stable", "edge"}:
        print(f"error: unsupported channel {channel!r}", file=sys.stderr)
        return 2

    sync_stable = channel in {"all", "stable"}
    sync_edge = channel in {"all", "edge"}
    stable_override: str | None = None
    edge_override: str | None = None

    if event_name == "repository_dispatch":
        if event_action == "osprey-release":
            sync_stable = True
            sync_edge = False
            if dispatch_tag:
                stable_override = dispatch_tag
        elif event_action == "osprey-nightly":
            sync_stable = False
            sync_edge = True
            if dispatch_tag:
                edge_override = dispatch_tag
    elif explicit_ref:
        if channel == "stable":
            stable_override = explicit_ref
        elif channel == "edge":
            edge_override = explicit_ref
        elif NIGHTLY_TAG_RE.match(explicit_ref):
            sync_stable = False
            sync_edge = True
            edge_override = explicit_ref
        elif STABLE_TAG_RE.match(explicit_ref):
            sync_stable = True
            sync_edge = False
            stable_override = explicit_ref
        else:
            print(
                f"error: explicit ref {explicit_ref!r} does not match "
                "vX.Y.Z[aN|bN|rcN] or nightly-YYYYMMDD",
                file=sys.stderr,
            )
            return 2

    status, releases_raw = _api_get("/releases?per_page=30", token)
    if status == 404 or not isinstance(releases_raw, list):
        releases: list[dict[str, Any]] = []
    else:
        releases = [r for r in releases_raw if isinstance(r, dict)]

    stable_tag = ""
    stable_version = ""
    if sync_stable:
        stable_tag, stable_version = _resolve_stable(token, releases, stable_override)

    edge_tag = ""
    edge_version = ""
    if sync_edge:
        edge_tag, edge_version = _resolve_edge(token, releases, edge_override)
        if edge_tag and not edge_version and dispatch_version:
            if DEV_VERSION_RE.fullmatch(dispatch_version):
                edge_version = dispatch_version

    _write_outputs(
        {
            "sync_stable": "true" if sync_stable else "false",
            "sync_edge": "true" if sync_edge else "false",
            "stable_tag": stable_tag,
            "stable_version": stable_version,
            "edge_tag": edge_tag,
            "edge_version": edge_version,
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
