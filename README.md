<h1 align="center">Osprey Home Assistant Apps</h1>

<p align="center">
  The official Home Assistant app repository for Osprey, a UniFi G5 PTZ controller for Frigate.
</p>

<p align="center">
  <img alt="Arch: amd64 | aarch64" src="https://img.shields.io/badge/arch-amd64%20%7C%20aarch64-1d4ed8?style=flat-square">
  <img alt="Stage: experimental" src="https://img.shields.io/badge/stage-experimental-b7791f?style=flat-square">
  <a href="https://github.com/grayslawson/osprey/releases"><img alt="Osprey release" src="https://img.shields.io/github/v/release/grayslawson/osprey?include_prereleases&style=flat-square"></a>
</p>

---

Home Assistant reads app repositories from the root of a Git repository: `repository.yaml` plus one folder per add-on slug (`osprey/`, and `osprey-edge/` once nightly builds are published). Each add-on runs the published GHCR container image pinned to its `config.yaml` version, with host networking and Home Assistant ingress built in.

## Install

1. Open **Settings > Apps > App store > Repositories** in Home Assistant.
2. Add this URL:

   ```text
   https://github.com/grayslawson/osprey-ha-apps
   ```

3. Install **Osprey** (recommended) or **Osprey (Nightly)** (when available), set your options (`advertised_host`, `camera_name`, and credentials as needed), and start it.
4. Open the **Osprey** sidebar panel (served via ingress on port `8000`).

> [!WARNING]
> Osprey replaces UniFi Protect as the camera's controller. Adopting a camera requires removing it from Protect and factory-resetting it. Keep all camera and ONVIF ports on a trusted LAN or VLAN.

## Release Channels & Versioning

This repository never mirrors unreleased `main` commits into the default `osprey/` add-on. Every manifest version corresponds to a published release tag and GHCR image tag from [`grayslawson/osprey`](https://github.com/grayslawson/osprey/releases).

| Add-on | Folder | Slug | Upstream source | Version format | Intended use |
| --- | --- | --- | --- | --- | --- |
| **Osprey** | `osprey/` | `osprey` | Latest published release (`/releases/latest`; while in beta, newest non-draft `vX.Y.Z[aN\|bN\|rcN]`) | `0.9.0b8`, `0.9.0`, ... | Recommended channel |
| **Osprey (Nightly)** | `osprey-edge/` | `osprey_edge` | Latest immutable `nightly-YYYYMMDD` pre-release (created once published) | `0.9.0b9.dev20261230`, ... | Testing unreleased fixes; `stage: experimental` |

### Version ordering & image pulling

- Both add-ons use `image: ghcr.io/grayslawson/{arch}-osprey-addon` with **no tag** on the `image:` line. Home Assistant Supervisor appends `:<version>` automatically.
- Versions follow PEP 440 ordering (for example: `0.9.0b8` < `0.9.0b9.dev20261230` < `0.9.0b9` < `0.9.0rc1` < `0.9.0`). Nightly images never move the `latest` Docker tag.
- Because `osprey` and `osprey_edge` use distinct slugs, they appear as separate apps in the App store. Stop one before starting the other if both use host networking and the same ports (`8000`/`8554`).

> [!NOTE]
> If you prefer to keep nightly builds completely out of your Home Assistant App store catalog, an alternative pattern is maintaining a separate `osprey-ha-apps-edge` repository that users opt into explicitly. For now, both channels live side-by-side here with `stage: experimental` on `osprey-edge/`.

### Syncing & git tags

The [sync workflow](.github/workflows/sync.yml) runs daily (`23 5 * * *` UTC), on manual `workflow_dispatch` (with optional `channel` and `ref` inputs), and on `repository_dispatch` (`osprey-release` / `osprey-nightly`):

1. `scripts/resolve-releases.py` resolves the latest published release tag (never `main`) and, if available, the latest `nightly-YYYYMMDD` pre-release.
2. `osprey/` is mirrored by running the checked-out release tag's `scripts/sync-ha-apps.sh`.
3. `osprey-edge/` is mirrored by `scripts/sync-edge-addon.sh` with a warning banner in `README.md` and `DOCS.md`.
4. `scripts/validate-repo.py` checks `repository.yaml`, required files, executable `run.sh`, version/image rules, unique slugs, and `options` ↔ `translations/en.yaml` parity before committing.
5. Whenever `osprey/config.yaml` advances to a version without an existing tag, the workflow creates and pushes an annotated tag `osprey-v<version>` in this repository.

### Pinning, rolling back, and reporting issues

- **Roll back / pin:** check the [`osprey-v<version>` tags](https://github.com/grayslawson/osprey-ha-apps/tags) to inspect or restore a previous manifest version, or run `workflow_dispatch` on `sync.yml` with `channel: stable` and an explicit `ref` (e.g., `v0.9.0b8`) if a maintainer needs to republish an older release.
- **Report issues:** include the add-on name (`Osprey` or `Osprey (Nightly)`), the exact version shown in the Home Assistant app info page (e.g., `0.9.0b8` or `0.9.0b9.dev20261230`), and the relevant add-on log output when opening an issue on [`grayslawson/osprey`](https://github.com/grayslawson/osprey/issues).

## Repository layout

| Path | Description |
| --- | --- |
| `repository.yaml` | Metadata Home Assistant reads when adding this repository |
| `osprey/` | Stable/beta add-on manifest (`config.yaml`), entrypoint, Dockerfile, and vendored source (`osprey/src/`) |
| `osprey-edge/` | Nightly add-on channel (generated automatically once `nightly-*` releases exist) |
| `scripts/resolve-releases.py` | Resolves published stable/beta and `nightly-YYYYMMDD` tags from `grayslawson/osprey` |
| `scripts/sync-edge-addon.sh` | Mirrors a nightly upstream checkout into `osprey-edge/` with warning banners |
| `scripts/validate-repo.py` | Validates `repository.yaml` and every add-on directory (run by `.github/workflows/validate.yml`) |

<details>
<summary>Key add-on options (from <code>osprey/config.yaml</code>)</summary>

| Option | Default | Notes |
| --- | --- | --- |
| `advertised_host` | `""` | Fixed LAN IP of the Home Assistant host reachable by the camera and Frigate |
| `camera_ip` / `camera_mac` | `""` | Target camera address or MAC (optional if using the setup wizard) |
| `camera_name` | `osprey-g5-ptz` | Camera identifier used in Frigate and console |
| `tracks` | `video1:h264,video2:h265` | Per-track encoder codec mapping |
| `onvif_port` / `rtsp_port` | `8000` / `8554` | Listening ports (host networking is enabled) |
| `admin_password` | `""` | Password for the operator console |
| `onvif_username` / `onvif_password` | `frigate` / `""` | ONVIF credentials for Frigate |
| `rtsp_username` / `rtsp_password` | `osprey` / `""` | RTSP credentials for Frigate |
| `security` | `auto` | `auto`, `secure`, or `legacy` |
| `assist` | `false` | Starts the optional Assist & Survey process using MQTT from the Supervisor and `osprey-assist.json` in the add-on config folder |

</details>

## Updating and verification

- **Verify it is running:** open the **Osprey** panel via ingress, or check the add-on log for startup health and `/healthz`.
- **Update:** refresh the App store in Home Assistant after a new Osprey release publishes.
- **Troubleshooting:** confirm `host_network` access on your Home Assistant host, verify ports `7442`, `7444`, `7550`, `8000`, `8554` (TCP) and `3702`, `10001` (UDP) are reachable on the LAN, and see Osprey's [troubleshooting guide](https://github.com/grayslawson/osprey/blob/main/docs/troubleshooting.md).

Do not open PRs editing `osprey/src/` or `osprey-edge/` here directly. Submit changes in [grayslawson/osprey](https://github.com/grayslawson/osprey), which is the source of truth.

## Osprey ecosystem

| Repository | Role |
| --- | --- |
| [`osprey`](https://github.com/grayslawson/osprey) | PTZ controller, RTSP/ONVIF server, browser console, and optional Assist/Survey process |
| [`pyunifiwire`](https://github.com/grayslawson/osprey/tree/main/pyunifiwire) | Zero-dependency UniFi camera wire-protocol library |
| [`raptor-vision`](https://github.com/grayslawson/raptor-vision) | Scene-understanding library and guarded Frigate config writer |
| [`kestrel`](https://github.com/grayslawson/kestrel) | AI auto-configuration sidecar for Frigate zones, masks, profiles, and event analysis |
| [`osprey-ha-apps`](https://github.com/grayslawson/osprey-ha-apps) | Home Assistant app repository for Osprey |
| [`homebrew-osprey`](https://github.com/grayslawson/homebrew-osprey) | Homebrew tap for the `osprey` diagnostics CLI |
| [`chocolatey-packages`](https://github.com/grayslawson/chocolatey-packages) | Chocolatey packages for the Windows Compose/diagnostics launcher |
