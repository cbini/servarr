# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Layout conventions

- **`.env` is required and untracked.** Every service reads `CONFIG_PATH`, `DATA_PATH`, `TZ`, `PUID`, `PGID`, `UMASK`, `RESTART_POLICY` from it. Do not hardcode paths in `compose.yaml`.
- **Config vs data.** Each service's state goes under `${CONFIG_PATH}/<service>`. Media and downloads live under a single `${DATA_PATH}` tree, mounted as `/data` in every *arr container so hardlinks work between `/data/usenet` (SABnzbd downloads) and `/data/media/*` (library). Keep new services on the same `/data` mount, not a separate path, or imports fall back to copying.
- **Torrents** go through **qBittorrent** (`:8081`), which shares **gluetun**'s network namespace so it has no route except the VPN; its web UI port is published on gluetun. The VPN is ProtonVPN Plus over WireGuard (`PROTON_WIREGUARD_KEY` in `.env`, a config generated with NAT-PMP on), US P2P servers only. gluetun gets a forwarded port and pushes it into qBittorrent via `VPN_PORT_FORWARDING_UP_COMMAND`, which relies on qBittorrent's "Bypass authentication for clients on localhost" (only gluetun shares that localhost). PrivadoVPN (bundled with Newshosting, `PRIVADO_USER`/`PRIVADO_PASSWORD`) was used first but has no port forwarding, which stalled low-seed torrents. Downloads go to `/data/torrents`. The *arrs reach it at `gluetun:8081`.
- **Quality profiles** are owned by **Profilarr** (Dictionarry database; Dumpstarr only for Anime 1080p); edit them there, not in the *arrs, or the next sync reverts them. Defaults: movies **1080p Quality**, TV **1080p Efficient**. Exceptions (2026-11-30): Andor and Shōgun on Sonarr's 2160p Balanced; The Odyssey on Radarr's 2160p Quality; 152 movies picked for their HDR grade or 4K master on 1080p Quality HDR, 44 of which are meant for 2160p Quality later if space allows (research in `~/.cache/sonarr-curate/uhd-final.csv` on servarr). Profilarr's Upgrades job re-searches 5 movies per run tagged `profilarr-filter`, which is how profile changes turn into downloads.
- **Edition tags** in Radarr (`directors-cut`, `despecialized`, `extended-edition`, `theatrical-cut`) mark movies kept for a specific cut. Those are unmonitored so nothing replaces them; upgrade them only by manual search for the same edition.
- **Size limits**: quality definitions are set in Profilarr: 1080p at 5–100 MB/min (the minimum rejects sample-only Usenet posts, the maximum caps bloated encodes), 2160p at 15+ MB/min, remuxes at 50+. Preferred must sit between min and max or the sync resets it. SABnzbd pauses below 60G free, so an upgrade (which briefly needs about twice the release size) can't fill the disk.
- **Episode curation**: episodic shows in Sonarr are pruned to their best IMDb-rated episodes with `scripts/sonarr-curate`; the rule and procedure are in the `sonarr-curate` skill (`.claude/skills/sonarr-curate/SKILL.md`).
- **`profiles: [donotstart]`** marks services that are kept in the file but not run by default. Add new experimental services there rather than deleting them.

## Audiobooks

- **Shelfmark** (full image with bundled Chromium for Anna's Archive challenges, `:8084`) is the search/request app: it searches Prowlarr, sends to SABnzbd category `books` (`/data/usenet/complete/books`), then renames and moves the result into `/data/media/audiobooks` using its `{Author}/{Series/}…` template. Readarr is dead; ReadMeABook and AudioBookRequest were dropped in favour of it.
- **Ebooks** come from Shelfmark's Direct Download source (Anna's Archive, mirrors set in Settings) and land in `/data/media/books`. `INGEST_DIR` is Shelfmark's legacy name for its main destination and `DESTINATION_AUDIOBOOK` keeps audiobooks in `/data/media/audiobooks`; both are set in compose, which locks those fields in Shelfmark's UI.
- **AudioBook Bay** is searched by Shelfmark's built-in source (hostname `audiobookbay.lu`), not Prowlarr, which has no definition for it. Magnets go to qBittorrent (`http://gluetun:8081`, category `audiobooks`, completion action Keep); Shelfmark then hardlinks the result into `/data/media/audiobooks` and the torrent keeps seeding from `/data/torrents`. ABB's search returns nothing for long titles with subtitles or dates (e.g. `… 1860-1880`), so use Shelfmark's custom search query with a few title words.
- **Audiobookshelf** (`:13378`) is the library. Its one library has two folders: `/data/media/audiobooks` (Shelfmark) and `/data/usenet/complete/audiobooks` (manual downloads), so nothing has to be moved by hand.
- **abook.link** is an invite-only SMF forum, not an indexer: no API and it can't go in Prowlarr. Posts give a search code and an archive password. `scripts/abook "CODE" [PASSWORD] ["Author - Title"]` (run on servarr) finds the code on NZBKing and has SABnzbd fetch it into category `audiobooks` using SABnzbd's add-only `nzb_key`. NZBKing has no API, so the script parses its search page and refuses when a code matches more than one post; NZBIndex doesn't cover these codes.
- **PDF → audiobook** is done on the Mac with Abogen (Kokoro TTS; servarr's VM is too small): `scripts/pdf2tts` cleans the text, `scripts/proofread` splits it for Claude agents to proofread, then Abogen voices it. The full procedure and Abogen's quirks are in the `pdf-audiobook` skill (`.claude/skills/pdf-audiobook/SKILL.md`).
- SABnzbd deliberately mounts only `/data/usenet`, so no category may point into `/data/media`.

## Infrastructure (not in the repo)

The stack runs in a Proxmox VM named `servarr` (VM 100), Ubuntu 24.04 with the host's Intel N150 iGPU passed through for Plex QuickSync (`/dev/dri`, verified VAAPI decode+encode). It runs Ubuntu's HWE kernel (`linux-generic-hwe-24.04`, 7.0 as of 2026-10); the N150 GPU (`8086:46d4`) isn't supported by the 24.04 GA 6.8 kernel, so keep the HWE kernel rather than installing mainline builds, which get no security updates. To confirm hardware transcoding, force a video transcode and look for `hardware transcoding: final decoder: vaapi, final encoder: vaapi` in Plex's log; `final decoder: , final encoder:` is normal for audio-only transcodes. `DATA_PATH` is an NFS mount served by a separate OpenMediaVault VM (VM 101) from a USB-attached 8 TB (7.3 TiB) ext4 drive. Disk-space questions therefore need checking on the OMV VM, not here; this Mac only holds the compose file.

Docker is not installed on this Mac. The VM is reachable as `ssh servarr`, with the deployed checkout at `~/servarr` (real `.env` lives there). Validate local edits there before committing with `ssh servarr 'cd ~/servarr && docker compose -f - config -q' < compose.yaml`; deploy with `git pull && docker compose pull && docker compose up -d --remove-orphans`.

Home Assistant is deliberately **not** in this stack: it runs as Home Assistant OS in its own Proxmox VM (VM 104, `homeassistant`), kept separate because it is internet-facing. Don't add it back to `compose.yaml`.

- **LinkTap** is integrated via the gateway's local HTTP API using the HACS integration `sh00t2kill/linktap_local_http_component` (no MQTT broker, no cloud). The gateway has a static IP (`192.168.68.3`) set in its own web UI. The integration has no UI to change that IP; to change it, `ha core stop`, edit `"Local IP Address of Gateway"` in `.storage/core.config_entries`, then `ha core start`.
- **Google Home** connects through HA's manual `google_assistant` integration (Cloud-to-Cloud project in the Google Home Developer Console, service-account key at `/config/SERVICE_ACCOUNT.json`, `report_state: true`). Nabu Casa is intentionally not used.
- **Public access** is Tailscale Funnel via the HA Tailscale app (`share_homeassistant: funnel`); HA trusts `127.0.0.1` as a reverse proxy.

### Network

AT&T gateway (`192.168.1.254`, IP passthrough to the Deco) → TP-Link Deco mesh as router on `192.168.68.0/22`, gateway and DNS `192.168.68.1`, DHCP `.68.150–.240`. Static devices use `192.168.68.2–.149`, all `/22`:

| Device | IP | Where the address is set |
|---|---|---|
| pve (Proxmox host) | `.68.86` | `/etc/network/interfaces` (vmbr0), `/etc/hosts`, `/etc/resolv.conf` |
| homeassistant (VM 104) | `.68.95` | `ha network update enp6s18 …` (HA web is on port 80) |
| omv (VM 101) | `.68.112` | OMV web UI only (it regenerates netplan) |
| servarr (VM 100) | `.68.128` | `/etc/netplan/01-static.yaml` |
| dagster (VM 102) | `.68.242` | `/etc/netplan/01-static.yaml` |
| LinkTap gateway | `.68.3` | its web UI (reboot to apply) |

- **Keep the Deco on its default subnet.** On every boot it compares the LAN with the WAN DNS (`192.168.1.254`) and silently renumbers the LAN if it judges a conflict, stranding every static device; custom DNS on the Deco doesn't avoid it. This took everything offline on 2026-10-17 when the LAN was `192.168.0.0/24`.
- **NFS exports from OMV** (edit only in the OMV UI, Services → NFS): `/export/data` → servarr `/data`, `/export/dagster` → dagster `/mnt/nfs/dagster` (both clients `192.168.68.0/22`, mounted via `/etc/fstab` with `x-systemd.automount`), and `/export/proxmox` → pve storage `omv-backup` (client `192.168.68.86/32`, `no_root_squash`). Changing OMV's IP means updating both fstabs and `/etc/pve/storage.cfg`.
- **USB drive dropouts stop NFS.** A power blip to the drive (not the host) makes systemd unmount the exports, which stops `nfs-server`; the disk remounts by itself, but nothing used to restart NFS, so servarr's `hard` `/data` mount hung (load ~19, every *arr stuck) for 12 h on 2026-10-20. A drop-in on OMV, `/etc/systemd/system/srv-dev\x2ddisk\x2dby\x2duuid\x2d77d92ed3\x2dc073\x2d4191\x2d9ba4\x2dd85044861da7.mount.d/restart-nfs.conf` (`Wants=export-data.mount export-dagster.mount export-proxmox.mount nfs-server.service`), now brings them back when the disk remounts. Symptom is `nfs: server 192.168.68.112 not responding` in servarr's kernel log; manual fix is `systemctl start export-data.mount export-dagster.mount export-proxmox.mount nfs-server` on OMV via `qm guest exec 101`.
- **Reaching a VM whose network is broken:** every running VM has the QEMU guest agent, so `qm guest exec <id> -- <cmd>` works from pve; long-running commands (`netplan apply`, mounts) exceed its timeout, so launch them with `nohup … &`. servarr and dagster also have `serial0: socket` for `qm terminal`.
- **Remote access is Tailscale only** (tailnet `tail20e3ce.ts.net`). servarr is a tagged node (`tag:servarr`, installed from Tailscale's apt repo, `--operator` set so `tailscale serve` needs no sudo) hosting one Tailscale Service per app, `https://<name>.tail20e3ce.ts.net` → `127.0.0.1:<port>`: audiobookshelf, shelfmark, sonarr, radarr, prowlarr, sabnzbd, profilarr, pulsarr, qbittorrent. A new app needs the Service defined in the admin console (`tcp:443`, `tag:homelab`, auto-approved for `tag:servarr`), then `tailscale serve --service=svc:<name> --https=443 127.0.0.1:<port>` on servarr. Order matters: if serve ran before the Service existed, the console shows 0 hosts and the URL times out; run `serve … off` then serve again to re-advertise. SABnzbd also needs the name in `host_whitelist` or it rejects requests. pve advertises a subnet route for OMV only (`192.168.68.112/32`).
- **SSH aliases** (`~/.ssh/config` on this Mac): `pve`, `servarr` by LAN IP; `dagster` and `cube` (VM 103, normally stopped) by Tailscale IP. `omv` has no key set up.

### Proxmox host and backups

The Proxmox host is reachable as `ssh pve` (root, 192.168.68.86), and remotely over Tailscale as `pve` (100.90.13.51; installed from Tailscale's apt repo, logged in as the user, key expiry disabled). Its `local-lvm` thin pool is overcommitted, so check `lvs pve/data` usage before adding VM disks, and give new VM disks `discard=on,ssd=1` so guest trims free pool space.

Backups: a nightly vzdump job (02:30, snapshot, zstd, keep 1 daily + 1 weekly) backs up VMs 100, 102 and 104 to the `omv-backup` NFS storage, which is OMV's `/export/proxmox` share on the USB drive (exported only to the host). The OMV VM itself is excluded because it serves that share, and the media under `DATA_PATH` has no backup.
