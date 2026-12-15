# Single-GPU AI Stack — self-hosted AI services on one 8 GB GPU

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) [![Last commit](https://img.shields.io/github/last-commit/brunomq/single-gpu-ai-stack)](https://github.com/brunomq/single-gpu-ai-stack/commits/master) [![CI](https://github.com/brunomq/single-gpu-ai-stack/actions/workflows/ci.yml/badge.svg)](https://github.com/brunomq/single-gpu-ai-stack/actions/workflows/ci.yml) ![Linux](https://img.shields.io/badge/platform-Linux-yellow)

Turning a laptop (Arch Linux, RTX 3070 Laptop 8 GB, btrfs-on-LUKS) into a small GPU
inference server running [sd-webui-forge-classic (neo)](https://github.com/Haoming02/sd-webui-forge-classic/tree/neo),
seven containerised services, and a dashboard control plane — deployed as code with
an upgrade path to GitOps.

> **Sanitization note:** public copy of a real setup. Host IPs, usernames and SSH key
> paths were replaced with placeholders (`192.168.1.10`, `user`, `~/.ssh/...`).

- **Status:** live — 7 services on one 8 GB GPU + dashboard control plane
- **Agent handbook:** [`docs/services.md`](docs/services.md) — how to access, use and toggle every service
- **Target host:** `user@<lan-ip>` (LAN only, no public exposure)
- **Services:** Forge (images) · Kokoro + Qwen3-TTS + Chatterbox (voice + cloning) ·
  Inkling 2 Mini via Strata · Gemma 4 E4B/26B via
  llama.cpp · dashboard at `:8888` (manual workload switching)


![Dashboard screenshot](docs/dashboard.jpg)

*The `deploy/dashboard` control plane from a local run (three health ports
stubbed so Kokoro, Gemma 4 E4B and Inkling show as running).*

Known limits and reasoning: [`docs/trade-offs.md`](docs/trade-offs.md).

## The core constraint

**Run one heavy workload at a time.** Stop the current container before starting
another. The dashboard does not enforce GPU exclusivity. The Compose policy
`restart: "no"` keeps stopped containers from starting at boot.

## Layout

```
deploy/
  compose.yaml               shared docker-compose conventions
  dashboard/                 Flask control plane (start/stop/health-check per service)
  llm/                       llama.cpp (E4B, 26B), Strata (Inkling)
  tts/                       Kokoro, Qwen3-TTS, Chatterbox
docs/
  services.md                agent handbook: access, per-service usage, gotchas
  benchmarks.md              measured VRAM + cold-start table (see scripts/benchmark.sh)
  remote-access.md           phone/laptop access over Tailscale, LAN-only
  trade-offs.md              limitations, honest notes on what it is not
```

## Architecture

![The browser polls Flask. The dashboard controls seven Docker services sharing 8 GB of VRAM. Switch heavy workloads manually.](docs/architecture/control.svg)

## How it works

- Each service is a Docker container with an HTTP health endpoint, UFW-allowed port,
  and data on a snapshot-immune btrfs subvolume (`/srv`).
- The dashboard (Flask + `services.yaml`) polls health endpoints, renders status
  cards, and starts or stops containers on request.
- Measured VRAM and cold-start times per service are documented in
  [`docs/services.md`](docs/services.md) — the numbers are real, not estimates.

## Adapting it

1. Copy `deploy/dashboard/services.yaml` and adjust `cwd`/`start` commands and
   ports to your host.
2. `pip install -r deploy/dashboard/requirements.txt` in a venv, then run
   `python deploy/dashboard/app.py` (or install the provided systemd unit with
   `User=` set to your username).
3. Bring services up via the dashboard at `http://127.0.0.1:8888`.

License: MIT.