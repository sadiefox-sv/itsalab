# itsalab

The Docker Compose stacks behind my homelab: about 50 self-hosted services and a few
small apps I wrote myself, all running on a single Docker host.

This is a **sanitized copy** of my private repo. It's here for reference and ideas,
not as a one-click installer. Every stack needs its own `.env` (and sometimes a
config folder) before it will start.

## Layout

```
stacks/
  <stack>/
    compose.yaml      # the stack itself
    .env.example      # names of the variables it needs (no values)
    Dockerfile        # only where an image is built locally
```

Each stack is self-contained. Run it from its own folder:

```
cd stacks/<stack>
cp .env.example .env     # then fill in real values
docker compose up -d
```

## What's in here

| Area | Stacks |
|---|---|
| Media | jellyfin, navidrome, immich, arr-stack, gluetun-slskd, beets-io, music-tagger |
| Productivity and home | actual, grocy, linkwarden, journiv, reactive-resume, snippet-box, it-tools, os-ticket |
| Security and identity | authelia, vaultwarden, 2fauth, infisical, crowdsec |
| Networking | cf-tun-ddns, unifi-control, netbox, netalertx, ntopng, addrwatch, rustdesk, smokeping, speedtest, librespeed |
| Monitoring and notifications | uptime-kuma, monitoring-agents (node-exporter + cAdvisor), dozzle, umami, notif (ntfy, Gotify, LoggiFly), apc-upsd |
| Infrastructure | gitea, arcane, docker-socket-proxy, rclone, homepage, searxng, mozilla-syncserver, protonmail-bridge, owntracks |

### Things I built

| Stack | What it is |
|---|---|
| `foxdash` | A wall-mounted kiosk dashboard: weather, calendar, NYC subway and bus arrivals, and "leave by" times for upcoming events. Python backend with a Raspberry Pi kiosk setup script and unit tests. See its [README](stacks/foxdash/README.md). |
| `budgetbrain-api` / `budgetbrain-ui` | A read-only AI layer over Actual Budget. Ask questions about your spending through a local LLM (Ollama) with tool calls; React + Vite frontend. |
| `actual/actual-bridge` | A small Node service that exposes Actual Budget data to other tools. |
| `billsplit` | n8n workflows plus Postgres for splitting shared bills. |
| `searxng/fox` | A custom theme for SearXNG. |
| `journiv/scripts` | A helper that creates a daily journal entry template. |

## Conventions

These are applied as each stack gets migrated, so not every stack has all of them yet.

- **No secrets in Git.** Real values live in `.env` (mode 600, git-ignored), and `.env.example` lists the names only. Some stacks read secrets from files (`*_FILE=/run/secrets/...`) or get them from Infisical at startup.
- **Allow-list `.gitignore`.** Everything is ignored by default and only known-safe files are re-included, so a stray key or database can't slip into a commit.
- **Hardening:** `no-new-privileges`, `cap_drop: ALL` with only the capabilities a service needs, `read_only` root filesystems where the app allows it, and memory limits.
- **Log rotation** on every service (`json-file`, 10 MB x 3).
- **Pinned project names** and relative bind mounts, so a stack behaves the same wherever its folder lives.
- **Docker socket access goes through a socket proxy** with only the API sections a tool needs, never a raw `/var/run/docker.sock` mount where avoidable.
- Optional parts sit behind compose **profiles** (for example `docker compose --profile geocoder up -d`).

## Placeholders

Personal details have been replaced with generic values. Swap in your own:

| Placeholder | Means |
|---|---|
| `example.com` | your domain (`service.example.com`) |
| `192.0.2.x` | your LAN addresses (RFC 5737 documentation range) |
| `docker-host`, `ai-host`, `nas-host` | the Docker host, the machine running Ollama, the NAS |
| `/opt/stacks` | where this repo is checked out |
| `/mnt/data`, `/mnt/nas` | local data disk and NAS mount |
| `Etc/UTC` | your timezone |
| `change-me` | a value you must set |

## License

[MIT](LICENSE). Third-party images and apps referenced here keep their own licenses.

## Disclaimer

This is my personal setup, shared as-is. Read each compose file before running it,
check the images and versions, and don't expose anything to the internet without
putting authentication in front of it.
