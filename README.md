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

Home Assistant reads app repositories from the root of a Git repository: `repository.yaml` plus one folder per add-on slug (`osprey/`). This app runs the published GHCR container image pinned to `osprey/config.yaml`, with host networking and Home Assistant ingress built in.

## Install

1. Open **Settings > Apps > App store > Repositories** in Home Assistant.
2. Add this URL:

   ```text
   https://github.com/grayslawson/osprey-ha-apps
   ```

3. Install **Osprey**, set your options (`advertised_host`, `camera_name`, and credentials as needed), and start it.
4. Open the **Osprey** sidebar panel (served via ingress on port `8000`).

> [!WARNING]
> Osprey replaces UniFi Protect as the camera's controller. Adopting a camera requires removing it from Protect and factory-resetting it. Keep all camera and ONVIF ports on a trusted LAN or VLAN.

## Repository layout

| Path | Description |
| --- | --- |
| `repository.yaml` | Metadata Home Assistant reads when adding this repository |
| `osprey/` | Add-on manifest (`config.yaml`), entrypoint, and Dockerfile |
| `osprey/src/` | Vendored Osprey source mirrored from the main repo so the add-on builds standalone |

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
- **Update:** refresh the App store in Home Assistant after a new Osprey release publishes. The [sync workflow](.github/workflows/sync.yml) runs `scripts/sync-ha-apps.sh` from the [Osprey repository](https://github.com/grayslawson/osprey) on a schedule and on demand, committing mirrored updates automatically.
- **Troubleshooting:** confirm `host_network` access on your Home Assistant host, verify ports `7442`, `7444`, `7550`, `8000`, `8554` (TCP) and `3702`, `10001` (UDP) are reachable on the LAN, and see Osprey's [troubleshooting guide](https://github.com/grayslawson/osprey/blob/main/docs/troubleshooting.md).

Do not open PRs editing `osprey/src/` here directly. Submit changes in [grayslawson/osprey](https://github.com/grayslawson/osprey), which is the source of truth.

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
