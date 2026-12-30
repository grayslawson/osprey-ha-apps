#!/usr/bin/env bash
# Mirror an upstream Osprey nightly checkout into the osprey-edge/ add-on.
#
#   scripts/sync-edge-addon.sh <upstream-checkout> <app-repository-checkout> [nightly-version]
#
# Kept in osprey-ha-apps so nightly syncing works cleanly even against older
# upstream tags whose scripts/sync-ha-apps.sh does not support --edge.
# Does not overwrite repository.yaml (owned by the stable add-on sync).
set -euo pipefail

upstream="${1:?usage: sync-edge-addon.sh <upstream-checkout> <app-repository-checkout> [nightly-version]}"
target="${2:?usage: sync-edge-addon.sh <upstream-checkout> <app-repository-checkout> [nightly-version]}"
version_arg="${3:-}"

if [[ -n "$version_arg" ]]; then
  version="${version_arg#v}"
else
  version="$(tr -d '[:space:]' < "$upstream/VERSION")"
fi

if [[ ! "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+((a|b|rc)[0-9]+)?\.dev[0-9]+$ ]]; then
  echo "sync-edge-addon.sh: refusing non-nightly version '$version' (expected PEP 440 .devYYYYMMDD)" >&2
  exit 1
fi

addon="$target/osprey-edge"

# The Supervisor builds each add-on with its own directory as the build context,
# so vendored source lives inside osprey-edge/src/.
rm -rf "$addon/src" "$addon/translations"
mkdir -p "$addon/src"

cp -R "$upstream/src/osprey" "$addon/src/osprey"
cp -R "$upstream/pyunifiwire" "$addon/src/pyunifiwire"
rm -rf "$addon/src/pyunifiwire/tests"
find "$addon/src" -name __pycache__ -type d -prune -exec rm -rf {} +

printf '%s\n' "$version" > "$addon/VERSION"
cp "$upstream/LICENSE" "$addon/LICENSE"
cp "$upstream/NOTICE" "$addon/NOTICE"
cp "$upstream/homeassistant/addon/osprey/run.sh" "$addon/run.sh"
cp "$upstream/homeassistant/addon/osprey/assist-config.py" "$addon/assist-config.py"
cp "$upstream/homeassistant/addon/osprey/CHANGELOG.md" "$addon/CHANGELOG.md"
cp -R "$upstream/homeassistant/addon/osprey/translations" "$addon/translations"
chmod 0755 "$addon/run.sh"

# Rewrite config.yaml for the experimental nightly add-on channel.
# Keep image untagged: Home Assistant Supervisor appends :<version>.
python3 - "$upstream/homeassistant/addon/osprey/config.yaml" "$addon/config.yaml" "$version" <<'PY'
import re
import sys

src_path, dst_path, version = sys.argv[1], sys.argv[2], sys.argv[3]
with open(src_path, "r", encoding="utf-8") as fh:
    lines = fh.read().splitlines()

out: list[str] = []
seen = set()
for line in lines:
    if re.match(r"^name:", line):
        out.append("name: Osprey (Nightly)")
        seen.add("name")
    elif re.match(r"^slug:", line):
        out.append("slug: osprey_edge")
        seen.add("slug")
    elif re.match(r"^stage:", line):
        out.append("stage: experimental")
        seen.add("stage")
    elif re.match(r"^version:", line):
        out.append(f'version: "{version}"')
        seen.add("version")
    elif re.match(r"^panel_title:", line):
        out.append("panel_title: Osprey (Nightly)")
        seen.add("panel_title")
    elif re.match(r"^image:", line):
        out.append("image: ghcr.io/grayslawson/{arch}-osprey-addon")
        seen.add("image")
    else:
        out.append(line)

if "stage" not in seen:
    out.insert(3, "stage: experimental")

required = {"name", "slug", "version", "image"}
missing = sorted(required - seen)
if missing:
    raise SystemExit(f"sync-edge-addon.sh: missing required keys in config.yaml: {missing}")

with open(dst_path, "w", encoding="utf-8") as fh:
    fh.write("\n".join(out) + "\n")
PY

banner_file="$(mktemp)"
trap 'rm -f "$banner_file"' EXIT
cat > "$banner_file" <<EOF
> [!WARNING]
> **Unreleased nightly build (\`${version}\`).** This add-on tracks automated nightly builds from \`grayslawson/osprey\`. Expect frequent updates and occasional breaking changes. For normal use, install the **Osprey** add-on instead.

EOF

for doc in README.md DOCS.md; do
  {
    cat "$banner_file"
    cat "$upstream/homeassistant/addon/osprey/$doc"
  } > "$addon/$doc"
done

# Same image as the upstream add-on, with COPY paths rewritten for the vendored layout.
sed -e 's|^COPY src /opt/osprey/src$|COPY src/osprey /opt/osprey/src/osprey|' \
    -e 's|^COPY pyunifiwire /opt/osprey/pyunifiwire$|COPY src/pyunifiwire /opt/osprey/pyunifiwire|' \
    -e 's|^COPY homeassistant/addon/osprey/run.sh /run.sh$|COPY run.sh /run.sh|' \
    -e 's|^COPY homeassistant/addon/osprey/assist-config.py |COPY assist-config.py |' \
    "$upstream/homeassistant/addon/osprey/Dockerfile" > "$addon/Dockerfile"

if grep -q '^COPY \(src /\|pyunifiwire\|homeassistant\)' "$addon/Dockerfile"; then
  echo "sync-edge-addon.sh: an upstream COPY line was not rewritten" >&2
  exit 1
fi

echo "Synced the Osprey (Nightly) $version add-on into $addon."
