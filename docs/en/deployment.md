# Deployment

**English** | [Tiếng Việt](../vi/deployment.md) · [README](../../README.md) · [Features](features.md) · [Architecture](architecture.md)

- [Requirements](#requirements)
- [Native](#native)
- [Docker](#docker)
- [Configuration](#configuration)
- [Downloading models by hand](#downloading-models-by-hand)
- [Access from another device](#access-from-another-device)
- [Backup and update](#backup-and-update)
- [Troubleshooting](#troubleshooting)

## Requirements

| | Minimum (estimate) | Recommended (in use) |
|---|---|---|
| CPU | x86_64, 4 physical cores, AVX2 | 8 cores |
| RAM | 12 GB | 16 GB |
| Free disk | 10 GB: about 4 GB of models, the rest for libraries | 15 GB or more |
| OS | Linux | Linux |

A session review needs free RAM for a second model: its file size plus 1 GB, about 3.6 GB for Qwen3.5 4B. The app checks before loading it.

## Native

```bash
bash start.sh
```

| Command | Purpose |
|---|---|
| `bash start.sh` | Install if needed, then run |
| `bash start.sh install` | Reinstall libraries and check the models |
| `bash start.sh deps` | Install libraries only, without models |
| `bash start.sh test` | Measure correction quality and speed, while the app is running |
| `bash start.sh bench 1 5 6` | Simulate 1, 5 and 6 people talking at once; stop the app first |

Python, uv, llama.cpp and the libraries go to `~/.local/share/engimprove`. Nothing is installed system-wide. If the prebuilt llama.cpp does not run on your CPU, the script compiles it, which needs `git` and `build-essential`.

Logs: `~/.local/share/engimprove/logs/`.

## Docker

```bash
docker compose up --build        # foreground
docker compose up --build -d     # background
docker compose logs -f           # startup progress
docker compose down              # stop
```

One container runs the whole pipeline. Models, recordings and `config.env` stay on the host:

| Host | Container |
|---|---|
| `./models` | `/app/models` |
| `./data` | `/app/data` |
| `./config.env` (read-only) | `/app/config.env` |

Native and Docker can share the same `models/` and `data/`, but do not run both at once.

Optional settings go in a `.env` file next to `docker-compose.yml`:

| Variable | Default | Purpose |
|---|---|---|
| `HOST_PORT` | `8321` | Port on the host |
| `BIND_ADDR` | `127.0.0.1` | Address the port listens on |
| `PUID`, `PGID` | `1000` | User that owns `models/` and `data/`. See `id -u` and `id -g` |
| `MODELS_PATH` | `./models` | Models folder on the host |
| `DATA_PATH` | `./data` | Data folder on the host |

In Docker, leave `MODELS_DIR`, `RUNTIME_DIR` and `APP_PORT` in `config.env` alone: the image sets its own values.

After editing `config.env`:

```bash
docker compose restart
```

Component logs and tests:

```bash
docker compose exec app sh -c 'tail -n 50 /opt/engimprove/logs/*.log'
docker compose exec app bash start.sh test
docker compose down && docker compose run --rm app bash start.sh bench 1 5 6
```

The container does not start with the computer, because the models occupy several GB of RAM. Add `restart: unless-stopped` to the service if you want that.

If you limit the container's CPUs, also set `LLM_THREADS` and `TTS_THREADS`: automatic detection sees all the cores of the host.

## Configuration

Settings live in `config.env`. An environment variable with the same name takes precedence, for example `LLM_CTX=8192 bash start.sh`.

| Setting | Default | Meaning |
|---|---|---|
| `LLM_PROFILE` | `qwen` | Conversation model: `qwen` or `gemma` |
| `GEMMA_REPO`, `GEMMA_FILE` | see file | Hugging Face repository, and text the GGUF file name must contain |
| `QWEN_REPO`, `QWEN_FILE` | see file | Same, for Qwen |
| `LLM_CTX` | `4096` | Context in tokens, per slot. Minimum 2048 |
| `LLM_COMPACT_AT` | `90` | Summarise old turns at this percentage. `0` disables it |
| `REVIEW_PROFILE` | `qwen` | Model for session reviews |
| `REVIEW_THINK_TOKENS` | `256` | Reasoning budget per sentence. `0` is faster |
| `KOKORO_LANG` | `a` | `a` American, `b` British |
| `KOKORO_SPEED` | `1.0` | Speaking rate |
| `END_SILENCE_MS` | `600` | Silence that ends your turn |
| `VAD_THRESHOLD` | `0.6` | Microphone threshold, 0 to 1. Higher ignores more noise |
| `SAVE_AUDIO` | `1` | Keep recordings |
| `LLM_THREADS`, `TTS_THREADS` | `0` | CPU threads. `0` is automatic |
| `APP_PORT`, `S2S_PORT`, `LLM_PORT`, `REVIEW_PORT` | `8321` to `8324` | Local ports |
| `MODELS_DIR`, `RUNTIME_DIR` | empty | Where models and libraries go |

Voices for the other accent are not downloaded until needed. After changing `KOKORO_LANG`, delete `models/.ready` and start again.

To use a different model, change the repository and file text of a profile. A GGUF file that is already in `models/<profile>/` and matches is used without downloading.

## Downloading models by hand

Use this when the terminal cannot reach Hugging Face but a browser can. Files that already exist are not downloaded again.

| Source | Files | Destination |
|---|---|---|
| [unsloth/Qwen3.5-4B-GGUF](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/tree/main) | the `Q4_K_M` GGUF file | `models/qwen/` |
| [istupakov/parakeet-tdt-0.6b-v3-onnx](https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx/tree/main) | `config.json`, `vocab.txt`, `nemo128.onnx`, `encoder-model.int8.onnx`, `decoder_joint-model.int8.onnx` | `models/parakeet-v3-int8/` |
| [hexgrad/Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M/tree/main) | `config.json`, `kokoro-v1_0.pth`, and from `voices/`: `af_heart.pt`, `af_bella.pt`, `am_michael.pt`, `am_fenrir.pt` | `$KOKORO`, voices in `$KOKORO/voices/` |
| [pipecat-ai/smart-turn-v3](https://huggingface.co/pipecat-ai/smart-turn-v3/tree/main) | `smart-turn-v3.2-cpu.onnx` | `$TURN` |

Create the folders for the last two rows first:

```bash
HUB=models/hf/hub
KOKORO=$HUB/models--hexgrad--Kokoro-82M/snapshots/main
TURN=$HUB/models--pipecat-ai--smart-turn-v3/snapshots/main
mkdir -p $KOKORO/voices $TURN $HUB/models--hexgrad--Kokoro-82M/refs $HUB/models--pipecat-ai--smart-turn-v3/refs
printf main > $HUB/models--hexgrad--Kokoro-82M/refs/main
printf main > $HUB/models--pipecat-ai--smart-turn-v3/refs/main
```

Silero VAD and the sentence-splitting data come from GitHub and are downloaded by the script.

If llama.cpp cannot be downloaded, get `llama-*-bin-ubuntu-x64.tar.gz` from its [releases](https://github.com/ggml-org/llama.cpp/releases) and put it next to `start.sh`. Both native and Docker installs pick it up.

## Access from another device

Browsers allow the microphone only on `localhost` or over HTTPS, so opening `http://<ip>:8321` from another device will not work.

**SSH tunnel**, the simplest option. On the other computer:

```bash
ssh -L 8321:localhost:8321 user@your-computer
```

Then open <http://localhost:8321> there.

**HTTPS reverse proxy**, for phones or a permanent address. Example for [Caddy](https://caddyserver.com):

```
engimprove.example.com {
    basic_auth {
        me <hash from: caddy hash-password>
    }
    reverse_proxy 127.0.0.1:8321
}
```

The app has no login of its own, so always put authentication in front of it. The proxy must keep the original `Host` header, as Caddy does, or the conversation is rejected. Keep the app itself on `127.0.0.1`: do not set `BIND_ADDR` (Docker) or `APP_HOST` (native) to `0.0.0.0` on a network you do not trust.

Only one person can talk at a time.

## Backup and update

Back up `data/` with the app stopped. `models/` can be downloaded again.

```bash
git pull
bash start.sh                    # native
docker compose up --build -d     # Docker
```

Libraries are reinstalled only when `requirements.lock` changes.

## Troubleshooting

| Problem | What to do |
|---|---|
| Alex interrupts when you pause | Raise `END_SILENCE_MS` to 900-1200 |
| Noise triggers the microphone | Raise `VAD_THRESHOLD` to 0.7 |
| Replies are slow | See which stage dominates on the Dashboard. Close other programs that use the CPU |
| Alex forgets earlier topics | Raise `LLM_CTX` to 8192 |
| Review is too slow | `REVIEW_THINK_TOKENS=0` |
| Port already in use | Another copy may be running. Otherwise change `APP_PORT`, or `HOST_PORT` for Docker |
| Docker: cannot write to `models` or `data` | Set `PUID` and `PGID` in `.env` to the folder owner |
| The microphone does not work | Use `localhost` or HTTPS, and allow the microphone in the browser |
| A component stops | Read its log: `llm.log`, `app.log`, `voice.log` or `review.log` |
