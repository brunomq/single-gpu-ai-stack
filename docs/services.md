# GPU host — Local AI services · agent handbook

> Purpose: everything an agent (any Hermes profile, future session, or human) needs to
> **access, use and operate** the local AI services on `gpu-host`.
> All facts verified live on 2026-11-29. As-code in this repo (`deploy/`); deep-dive
> debugging notes live in the the repository's troubleshooting notes.

---

## 1. Host & access

| | |
|---|---|
| Host | `gpu-host` (Arch Linux, RTX 3070 Laptop **8192 MiB**, 15 GiB RAM) |
| LAN IP | `192.168.1.10` — **LAN only**, no public exposure |
| SSH | `ssh -i ~/.ssh/id_ed25519 user@192.168.1.10` (user `user`, NOPASSWD sudo) |
| Disk | root btrfs; service data on the `@srv` subvolume (`/srv`) — **snapshot-immune** |
| Container runtime | Docker + nvidia-container-toolkit 1.20.1 |

## 2. The one rule: one heavy model at a time

The 3070 has **8 GB VRAM** and it does not negotiate. Every service below is sized so that
**only one heavy user** can run at once. Do not start two big services without stopping the other:

| Service | VRAM (measured) |
|---|---|
| strata-inkling | ~7.5 GB (pins the card almost entirely) |
| qwen-tts (2 checkpoints) | ~4.4 GB |
| forge-neo | ~3–5 GB depending on model |
| llama-26b | ~4 GB + streams experts from disk |
| llama-e4b | ~5.2 GB |
| chatterbox-tts | ~3.2 GB |
| kokoro-tts | ~0.8 GB (tiny) |

Before starting `forge` or `qwen-tts`, stop `strata-inkling` first. If a large model crashes
with `cudaMalloc failed` / exit 139, that is VRAM contention, not a bug.

## 3. Service quick reference

All HTTP services listen on `0.0.0.0`; UFW allows 7860, 8001, 8080–8081, 8880–8882, 8888.

| id (dashboard) | Service | Port | Container | UI | Notes |
|---|---|---|---|---|---|
| `forge` | SD Forge Neo (images) | 7860 | `forge-neo` | `http://192.168.1.10:7860` | Illustrious XL + FLUX.2-Klein |
| `kokoro` | Kokoro-82M TTS | 8880 | `kokoro-tts` | `/web` | fastest voice, 0.11 s/sentence |
| `qwen` | Qwen3-TTS 0.6B | 8881 | `qwen-tts` | `/` (voice studio) | 9 presets + **voice cloning** |
| `chatterbox` | Chatterbox-Turbo 350M | 8882 | `chatterbox-tts` | `/` (clone studio) | experimental, tags like `[chuckle]` |
| `inkling` | Inkling 2 Mini SQ-10 (Strata) | 8001 | `strata-inkling` | `/` (web chat) | 26B MoE, multimodal, ~26 tok/s |
| `gemma-e4b` | Gemma 4 E4B IT (official) | 8080 | `llama-e4b` | `/` (built-in chat) | ~75 tok/s daily driver, Q4_K_M |
| `gemma-26b` | Gemma 4 26B IT (official) | 8081 | `llama-26b` | `/` (built-in chat) | ~24 tok/s, MoE streaming, Q4_K_M |
| — | **Dashboard** (always on) | 8888 | systemd `gpu-dashboard` | `http://192.168.1.10:8888` | toggles everything below |

**Persistence policy:** every heavy service is `restart: "no"` — nothing starts itself at boot.
The dashboard is the single control plane.

## 4. Starting / stopping services

Via the dashboard API (recommended — same thing the buttons do):

```bash
# what is up right now
curl -s http://192.168.1.10:8888/api/status

# toggle by id (ids from the table above)
curl -X POST http://192.168.1.10:8888/api/forge/start
curl -X POST http://192.168.1.10:8888/api/forge/stop
```

Via SSH: `docker start <container>` / `docker stop <container>` — but **stop strata first**
when bringing up forge or qwen-tts:

```bash
docker stop strata-inkling && docker start forge-neo      # images
docker stop strata-inkling && docker start qwen-tts       # voice + cloning
```

Cold-start times: kokoro ~30 s · chatterbox ~60 s · qwen ~60 s (two models) ·
e4b ~30 s · 26b 10 s–2 min (disk streaming) · strata 30–140 s · forge ~110 s.

## 5. Using each service

### 5.1 Images — Forge (7860)

WebUI at `http://192.168.1.10:7860`; OpenAI-ish API:

```bash
curl -s http://localhost:7860/sdapi/v1/txt2img -H 'Content-Type: application/json' -d '{
  "prompt": "1girl, solo, cat ears, kimono, cherry blossoms, masterpiece, best quality",
  "negative_prompt": "lowres, bad anatomy, watermark, text",
  "steps": 20, "cfg_scale": 5, "width": 832, "height": 1216,
  "sd_model_checkpoint": "Illustrious-XL-v2.0.safetensors", "sampler_name": "Euler a"
}' | python3 -c "import sys,json,base64;open('/tmp/out.png','wb').write(base64.b64decode(json.load(sys.stdin)['images'][0]))"
```

- Checkpoints: `Illustrious-XL-v2.0.safetensors` (anime, 20 steps), `flux-2-klein-4b-fp8.safetensors` (realistic, **4 steps, CFG 1.0**, ~6 s @1024²).
- **Anima (CircleStone × Comfy Org, 2B) — installed 2026-11-30**: `anima-turbo-v1.1.safetensors` + `anima-aesthetic-v1.1.safetensors` (4.2 G each), TE `text_encoder/qwen_3_06b_base.safetensors` (1.2 G), VAE `VAE/qwen_image_vae.safetensors` (was already present). **Module key: `forge_additional_modules_anima = ["text_encoder/qwen_3_06b_base.safetensors", "VAE/qwen_image_vae.safetensors"]`** — without it Forge asserts on missing state dicts (same trap as Klein).
  - Preset auto-applies **ER SDE / Beta / 32 steps / CFG 4**.
  - **Turbo**: CFG 1, 8–12 steps → **5.3–5.7 s @1024²**. **Aesthetic**: CFG 3, 32 steps → ~19.6 s. VRAM ~3.1 G of 8 G.
  - Prompt style: Danbooru tags (`year 2025, newest, normal quality, score_7, safe, 1girl, ...`, artist tags need `@` prefix) or natural language; aesthetic works best **without** score_* tags. License: CircleStone **non-commercial**.
- **Installing extensions**: the UI shows *"Extension access is disabled by command line flag"* unless `--enable-insecure-extension-access` is passed — it **is** set in `deploy/compose.yaml` (`COMMANDLINE_ARGS: "--api --enable-insecure-extension-access"`). Extensions tab → Install from URL → paste git URL → Install → Apply and restart UI (~90 s). Installs persist in the bind-mounted `/srv/forge/extensions`. Only install extensions you trust (they run code inside the container).
- Verify the flag took effect after any recreate: `docker exec forge-neo sh -c "ps -ef | grep launch.py"` — must show `--enable-insecure-extension-access`.
- **Klein requires modules mounted** (Settings → modules): `text_encoder/qwen3_4b_fp8_scaled.safetensors` + `VAE/flux2-vae.safetensors`. If you see `You do not have Qwen3/VAE state dict!`, re-attach them, restart forge.
- First generation after start is slow (~80 s, model load); subsequent ~6 s.

### 5.2 Speech — Kokoro (8880)

```bash
curl -s http://localhost:8880/v1/audio/speech -H 'Content-Type: application/json' \
  -d '{"model":"kokoro","input":"Hello from the GPU!","voice":"af_heart","response_format":"wav"}' \
  -o out.wav
```
Web UI: `/web`. Voices: `GET /v1/audio/voices`. ~0.11 s/sentence on GPU, no auth.

### 5.3 Speech — Qwen3-TTS (8881) · presets + cloning

Presets (`/tts`): `text`, `language` (`English`, `German`, `Portuguese`, `Auto`, …), `speaker`
(`aiden`, `ryan`, `vivian`, `serena`, `sofa`… — full list at `GET /speakers`). ~3.6 s.

```bash
curl -s http://localhost:8881/tts -H 'Content-Type: application/json' \
  -d '{"text":"Hello from the GPU.","language":"English","speaker":"aiden"}' -o preset.wav
```

Cloning (`/tts/clone`): JSON with base64 audio.

```python
payload = {"text": "words to speak", "language": "English",
           "ref_audio_b64": base64.b64encode(open("ref.mp3","rb").read()).decode()}
# optional: "ref_text": "<EXACT transcript of ref clip>"  -- see warning below
# -> POST http://localhost:8881/tts/clone ; returns audio/wav, ~3.5-5 s
```

- **`ref_text` must be the exact words of the reference clip.** Wrong/made-up transcripts stall
  the model (multi-minute hang). For YouTube rips / unknown clips **omit it** (x-vector mode — fast, good).
- Ref audio is clamped to 15 s server-side. One clone at a time (server lock); the studio UI
  aborts after 4 min and suggests a container restart.
- Web studio at `/` (preset card + clone card).

### 5.4 Speech — Chatterbox-Turbo (8882)

Same `/tts` shape; **reference clip must be > 5 s** (`Audio prompt must be longer than 5 seconds!`).
No clip = default voice (0.7 s). With 6 s clip: ~3.6 s. Supports tags `[laugh] [chuckle] [sigh] [gasp]`.
Web UI at `/`.

### 5.5 Chat — Inkling 2 Mini via Strata (8001)

OpenAI + Anthropic compatible; **requires API key**. The key is provisioned on
the host in the Strata service env file (not in git) as `API_KEY` (the env var
name is literally `API_KEY` — other names are ignored):

```bash
KEY=<your-strata-api-key>  # copy from the host's Strata env file
curl -s http://192.168.1.10:8001/v1/chat/completions \
  -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  -d '{"model":"inkling","messages":[{"role":"user","content":"Hello!"}],"max_tokens":300}'
```

- **Vision**: send OpenAI-style `content` parts — `{"type":"image_url","image_url":{"url":"data:image/png;base64,..."}}` plus a text part. Works (vision shard attached); first picture ~60 s (CPU vision reader), text ~26 tok/s.
- Web chat UI at `http://192.168.1.10:8001` (About → Settings → paste key).
- Managed install: model+shard live in `/srv/llm/strata-data` (11 GB). Startup downloads nothing now.

### 5.6 Chat — Gemma 4 (llama.cpp) · 8080 E4B / 8081 26B-A4B

No auth; OpenAI-compatible. Built-in chat UI at `/`.

```bash
curl -s http://localhost:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"Introduce yourself in two sentences."}],"max_tokens":300}'
```

- **Give it ≥ 300 `max_tokens`.** Gemma-4 "thinks" first: with a small budget the whole reply is
  consumed by `reasoning_content` and `content` comes back **empty**. *(Both hosted Gemmas now serve with thinking OFF by default — re-enable per request with `"chat_template_kwargs": {"enable_thinking": true}`; with thinking on, use ≥ 2048 tokens.)*
- `-e4b` = **gemma-4-e4b-it Q4_K_M + f16 mmproj**, fully VRAM-resident, ~72–78 tok/s.
- `-26b` = **gemma-4-26b-a4b-it Q4_K_M** (plus f16 mmproj), experts streamed from disk, ~17–24 tok/s.
- **`-e4b` is `restart: unless-stopped`** — it auto-restarts if it dies. Before starting 26B (or strata/forge/qwen), **stop `llama-e4b` explicitly**: e4b (4.4 G) + 26B (4.2 G) > 8 G, and the 26B dies silently while e4b grabs the card back. When in doubt: `docker stop llama-e4b` first.
- 26B must run alone (stop strata/forge/qwen first). Both Gemmas have `mmproj` vision projectors loaded.
- `model` field is ignored — the server serves whatever it loaded.

## 6. Where models live (`/srv`, snapshot-immune)

| Path | Contents |
|---|---|
| `/srv/forge/models/` | `Stable-diffusion/` (Illustrious, Klein), `text_encoder/qwen3_4b_fp8_scaled.safetensors`, `VAE/flux2-vae.safetensors` |
| `/srv/llm/models/` | GGUF: `gemma-4-E4B…`, `gemma-4-26B-A4B…`, `mmproj-*`, `mtp-*` (llama.cpp) |
| `/srv/llm/strata-data/` | Strata managed install (pack + vision shard + drafter + engine) |
| `/srv/tts/qwen/hf/` | HF cache: Qwen3-TTS CustomVoice + Base checkpoints |
| `/srv/tts/chatterbox/hf/` | Chatterbox-Turbo weights |

Docker images/containers live in `/var/lib/docker` on **root** btrfs (the only snapshot-exposed part).

## 7. Gotcha checklist (learned the hard way)

1. **VRAM first** — `cudaMalloc failed` / crash-loop = another service holds the card. Stop it.
2. **Gemma thinking budget** — `max_tokens` ≥ 300 or you get empty `content`.
3. **Strata key env is `API_KEY`** (not `STRATA_API_KEY`); wrong name ⇒ Strata self-generates a key ⇒ UI login wall.
4. **Qwen clone:** empty transcript is safe; a wrong transcript hangs. Ref ≤ 15 s (clamped).
5. **Chatterbox ref must be > 5 s.**
6. **Klein modules** must be attached in Forge or it asserts on missing state dicts.
7. **`restart: "no"` is deliberate** — services stay parked; start them via the dashboard to keep
   the one-at-a-time doctrine. Don't "fix" this to `unless-stopped`.
8. Debugging readiness after recreates: don't grep `docker logs` (stale container still answers) —
   wait for the container **ID to change**, then the readiness log line.

## 8. 60-second smoke test (all services)

```bash
ssh user@192.168.1.10 'bash -s' <<'EOF'
curl -s -o /dev/null -w 'dashboard   %{http_code}\n' http://localhost:8888/
curl -s -o /dev/null -w 'forge       %{http_code}\n' http://localhost:7860/
curl -s -o /dev/null -w 'kokoro      %{http_code}\n' http://localhost:8880/health
curl -s -o /dev/null -w 'qwen-tts    %{http_code}\n' http://localhost:8881/health
curl -s -o /dev/null -w 'chatterbox  %{http_code}\n' http://localhost:8882/health
curl -s -o /dev/null -w 'inkling     %{http_code}\n' http://localhost:8001/health
curl -s -o /dev/null -w 'gemma-e4b   %{http_code}\n' http://localhost:8080/health
curl -s -o /dev/null -w 'gemma-26b   %{http_code}\n' http://localhost:8081/health
EOF
```
Non-200 usually means "parked by design" (`restart: "no"`), not broken — start it from the dashboard.

## 9. Related docs

- Deep debugging playbook: the repository's troubleshooting notes
- Compose + wrappers: `deploy/` (dashboard, tts/{kokoro,qwen,chatterbox}, llm/{strata,llama-*})
