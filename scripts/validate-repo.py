#!/usr/bin/env python3
"""Validate Home Assistant add-on manifests and repository layout."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent

# PEP 440 / semver-compatible version (no leading 'v').
VERSION_RE = re.compile(
    r"^\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?(?:\.post\d+)?(?:\.dev\d+)?(?:-[0-9A-Za-z.-]+)?$"
)
SLUG_RE = re.compile(r"^[a-z0-9_]+$")

REQUIRED_FILES = (
    "config.yaml",
    "README.md",
    "DOCS.md",
    "CHANGELOG.md",
    "translations/en.yaml",
    "run.sh",
)


def _load_yaml(path: Path, errors: list[str]) -> Any:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        errors.append(f"{path.relative_to(REPO_ROOT)}: cannot read file ({exc})")
        return None
    if not text.strip():
        errors.append(f"{path.relative_to(REPO_ROOT)}: file is empty")
        return None
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as exc:
        errors.append(f"{path.relative_to(REPO_ROOT)}: invalid YAML ({exc})")
        return None


def _is_git_executable(rel_posix: str) -> bool | None:
    try:
        result = subprocess.run(
            ["git", "ls-files", "-s", "--", rel_posix],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if result.returncode != 0 or not result.stdout.strip():
        return None
    mode = result.stdout.split()[0]
    return mode == "100755"


def _validate_repository_yaml(errors: list[str]) -> None:
    repo_yaml = REPO_ROOT / "repository.yaml"
    data = _load_yaml(repo_yaml, errors)
    if not isinstance(data, dict):
        if data is not None:
            errors.append("repository.yaml: expected a YAML mapping")
        return
    for key in ("name", "url", "maintainer"):
        val = data.get(key)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"repository.yaml: missing or empty '{key}'")


def _validate_addon(addon_dir: Path, slugs: dict[str, str], errors: list[str]) -> None:
    rel_dir = addon_dir.relative_to(REPO_ROOT).as_posix()

    for rel_file in REQUIRED_FILES:
        file_path = addon_dir / rel_file
        if not file_path.is_file():
            errors.append(f"{rel_dir}/{rel_file}: missing required file")
        elif file_path.stat().st_size == 0:
            errors.append(f"{rel_dir}/{rel_file}: file is empty")

    run_sh = addon_dir / "run.sh"
    if run_sh.is_file():
        git_exec = _is_git_executable(f"{rel_dir}/run.sh")
        if git_exec is False:
            errors.append(f"{rel_dir}/run.sh: not executable in git index (expected mode 100755)")
        if os.name == "posix" and not os.access(run_sh, os.X_OK):
            errors.append(f"{rel_dir}/run.sh: missing executable permission bit")

    config = _load_yaml(addon_dir / "config.yaml", errors)
    if not isinstance(config, dict):
        if config is not None:
            errors.append(f"{rel_dir}/config.yaml: expected a YAML mapping")
        return

    for key in ("name", "slug", "version", "description", "image"):
        val = config.get(key)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"{rel_dir}/config.yaml: missing or empty string '{key}'")

    slug = config.get("slug")
    if isinstance(slug, str) and slug.strip():
        if not SLUG_RE.match(slug):
            errors.append(f"{rel_dir}/config.yaml: invalid slug {slug!r}")
        if slug in slugs:
            errors.append(
                f"{rel_dir}/config.yaml: duplicate slug {slug!r} (already used by {slugs[slug]})"
            )
        else:
            slugs[slug] = rel_dir

    version = config.get("version")
    if isinstance(version, str) and version.strip():
        if not VERSION_RE.match(version):
            errors.append(
                f"{rel_dir}/config.yaml: invalid version {version!r} "
                "(expected PEP 440 / semver-like without leading 'v')"
            )
        version_file = addon_dir / "VERSION"
        if version_file.is_file():
            file_ver = version_file.read_text(encoding="utf-8").strip()
            if file_ver != version:
                errors.append(
                    f"{rel_dir}/VERSION ({file_ver!r}) does not match "
                    f"config.yaml version ({version!r})"
                )

    image = config.get("image")
    if isinstance(image, str) and image.strip():
        last_segment = image.rsplit("/", 1)[-1]
        if ":" in last_segment or "@" in last_segment:
            errors.append(
                f"{rel_dir}/config.yaml: image {image!r} must not include a tag or digest "
                "(Supervisor appends :<version>)"
            )

    arch = config.get("arch")
    if not isinstance(arch, list) or not arch or not all(isinstance(a, str) and a for a in arch):
        errors.append(f"{rel_dir}/config.yaml: 'arch' must be a non-empty list of strings")

    if rel_dir == "osprey-edge":
        if config.get("slug") != "osprey_edge":
            errors.append(f"{rel_dir}/config.yaml: expected slug 'osprey_edge'")
        if config.get("stage") != "experimental":
            errors.append(f"{rel_dir}/config.yaml: expected stage 'experimental'")

    translations = _load_yaml(addon_dir / "translations" / "en.yaml", errors)
    if not isinstance(translations, dict):
        if translations is not None:
            errors.append(f"{rel_dir}/translations/en.yaml: expected a YAML mapping")
        return

    options = config.get("options")
    config_keys = set(options.keys()) if isinstance(options, dict) else set()
    trans_config = translations.get("configuration")
    trans_keys = set(trans_config.keys()) if isinstance(trans_config, dict) else set()

    missing_in_trans = sorted(config_keys - trans_keys)
    extra_in_trans = sorted(trans_keys - config_keys)
    if missing_in_trans:
        errors.append(
            f"{rel_dir}/translations/en.yaml: missing configuration keys: {missing_in_trans}"
        )
    if extra_in_trans:
        errors.append(
            f"{rel_dir}/translations/en.yaml: extra configuration keys not in options: {extra_in_trans}"
        )


def main() -> int:
    errors: list[str] = []
    _validate_repository_yaml(errors)

    addon_dirs = sorted(
        p for p in REPO_ROOT.iterdir() if p.is_dir() and not p.name.startswith(".") and (p / "config.yaml").is_file()
    )
    if not any(p.name == "osprey" for p in addon_dirs):
        errors.append("osprey/: required add-on directory is missing")

    slugs: dict[str, str] = {}
    for addon_dir in addon_dirs:
        _validate_addon(addon_dir, slugs, errors)

    if errors:
        print("Validation failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    checked = ", ".join(p.name for p in addon_dirs)
    print(f"Validation passed (repository.yaml, add-ons: {checked}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
