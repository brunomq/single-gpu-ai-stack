# Service benchmarks — measured live on gpu-host

> Last measured: 2026-11-29 (transcribed from `docs/services.md`; re-run
> `bash scripts/benchmark.sh` on gpu-host to refresh this table).

| id | container | cold start | VRAM while up |
|---|---|---|---|
| `kokoro` | `kokoro-tts` | ~30s | ~0.8 GB |
| `chatterbox` | `chatterbox-tts` | ~60s | ~3.2 GB |
| `qwen` | `qwen-tts` | ~60s | ~4.4 GB |
| `gemma-e4b` | `llama-e4b` | ~30s | ~5.2 GB |
| `gemma-26b` | `llama-26b` | 10s–2min | ~4 GB + streamed experts |
| `inkling` | `strata-inkling` | 30–140s | ~7.5 GB |
| `forge` | `forge-neo` | ~110s | ~3–5 GB |

Method: cold start = container start → first HTTP 200 on the health
endpoint. VRAM = `nvidia-smi` memory.used with only that service up.
