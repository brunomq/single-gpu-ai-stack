# Trade-offs and limitations

What this stack does not do, and why.

## One heavy model at a time, enforced by convention

8 GB of VRAM cannot hold the LLM, the image model and a TTS stack together. The
`group` setting in `services.yaml` is a rule the dashboard enforces; the GPU does
not. Anything started outside the dashboard (a plain `docker compose up`, a
script) can ignore it. The guard is a small control-plane trick for a single
user, not real GPU scheduling.

`restart: "no"` means nothing comes back after a reboot. I wanted the dashboard
to be the only thing that decides what owns the GPU, and that works, but the
cost is that the stack stays down until someone opens the dashboard and starts a
service. The cold start times in `docs/benchmarks.md` are the price.

## Performance and concurrency

The card is a mobile RTX 3070 with 8 GB: it throttles under sustained load, has
no ECC, shares memory with the desktop and runs consumer drivers. Fine for a
lab, not a serving platform.

Each service is a single-user dev tool. There is no request queue, no batching
and no per-request isolation, so two concurrent inference calls can serialize or
run the model out of memory.

Health checks are port probes. A process that still holds its port while stuck
loading weights or wedged in CUDA reports as running, because nothing reads the
response body or checks for a timeout.

The numbers in `benchmarks.md` cover cold start and `nvidia-smi` memory.used
only. I did not measure tokens per second or latency, and each row was taken
with one service running.

## Network and access

The stack listens on the LAN only, no port forwards and no TLS. Remote use goes
through Tailscale, as described in `docs/remote-access.md`. The dashboard has no
authentication: anyone on the LAN or tailnet can start and stop services, so it
should never be exposed publicly. UFW opens the service ports to the LAN too,
with no per-service auth, rate limiting or audit log of who toggled what.

## Day-to-day operation

There is no metrics stack and no alerting: no Prometheus exporter, no GPU
history, just the dashboard cards and a benchmark run when I want fresh numbers.

Images are pinned by tag, not digest. The CUDA and driver expectations live
inside the images, and a host driver upgrade can break a container that worked
yesterday. CI cannot catch that because GitHub runners have no GPU, so this
repo's CI only checks the YAML and scripts.

Weights and app data sit on btrfs subvolumes under `/srv`. Snapshots help with
local mistakes, but there is no off-box backup, and the recovery plan for a lost
model file is to download it again.

The public copy leaves out the private deployment's host-specific volumes and
scripts. To use it elsewhere, edit `services.yaml`.
