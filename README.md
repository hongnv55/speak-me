# EngImprove

**English** | [Tiếng Việt](README.vi.md)

A voice tutor for Vietnamese learners of English that runs entirely on your own computer. You talk, and Alex corrects wrong or unnatural sentences out loud straight away, then carries on the conversation. No GPU, no API key; your voice never leaves the machine.

![Platform](https://img.shields.io/badge/platform-Linux%20x86__64-informational) ![GPU](https://img.shields.io/badge/GPU-not%20required-success) ![Docker](https://img.shields.io/badge/docker-compose-blue)

> **You:** Yesterday I go to the market and buy many fruit.
> **Alex:** Quick fix: "Yesterday I went to the market and bought a lot of fruit." Nice! What did you get?

## Highlights

- **Spoken corrections in every turn**: grammar mistakes, and optionally sentences that are correct but unnatural.
- **Explanations in Vietnamese** on screen, written while nobody is talking.
- **Practice and history**: replay your recordings, revisit mistakes, or re-check a whole session with a reasoning model.
- **Long conversations**: old turns are summarised automatically before the context fills up.
- **Dashboard**: latency of each stage, tokens per second, RAM and CPU per component.

The web interface is in Vietnamese. More in [Features](docs/en/features.md).

## How it works

```mermaid
flowchart LR
    B["Browser<br/>microphone and speaker"] <-->|audio| W["Web app<br/>FastAPI, SQLite"]
    W <--> V["speech-to-speech<br/>turn detection"]
    V --> S["Parakeet<br/>speech to text"]
    S --> L["llama.cpp<br/>Qwen3.5 4B or Gemma 4 E2B"]
    L --> T["Kokoro<br/>text to speech"]
    T --> V
```

Details: [Architecture](docs/en/architecture.md).

## Requirements

| | Minimum (estimate) | Recommended (in use) |
|---|---|---|
| OS | Linux x86_64 | Linux x86_64 |
| CPU | 4 physical cores with AVX2 | 8 cores |
| RAM | 12 GB | 16 GB |
| Free disk | 10 GB | 15 GB or more |
| GPU | none | none |

You also need `curl` (native) or Docker with Compose v2, and a recent browser. An internet connection is needed only for the first installation.

## Quick start

```bash
git clone https://github.com/hongnv55/speak-me.git
cd speak-me
```

**Native**

```bash
bash start.sh
```

**Docker**

```bash
docker compose up --build
```

The first run downloads about 4 GB of models into `models/`. When you see `✓ Sẵn sàng` (ready), open <http://localhost:8321>. Press `Ctrl+C` to stop.

If the download is blocked on your network, see [Downloading models by hand](docs/en/deployment.md#downloading-models-by-hand).

## Configuration

Edit `config.env`, then restart. The settings people change most:

| Setting | Purpose |
|---|---|
| `LLM_PROFILE` | `qwen` (Qwen3.5 4B) or `gemma` (Gemma 4 E2B) |
| `END_SILENCE_MS` | Raise to 900-1200 if Alex interrupts your pauses |
| `KOKORO_LANG` | `a` American, `b` British |
| `LLM_CTX` | Larger means Alex remembers more, and uses more RAM |

All settings: [Deployment](docs/en/deployment.md#configuration).

## Documentation

| Document | Contents |
|---|---|
| [Features](docs/en/features.md) | What each screen does and how corrections work |
| [Architecture](docs/en/architecture.md) | Components, data flow, memory, storage, API |
| [Deployment](docs/en/deployment.md) | Native and Docker setup, configuration, access from other devices, troubleshooting |

## Privacy

Recordings and history stay in `data/` on your machine. The app has no login, so it only accepts connections from the same computer by default.

## Credits

Built on [speech-to-speech](https://github.com/huggingface/speech-to-speech), [llama.cpp](https://github.com/ggml-org/llama.cpp), [Parakeet TDT 0.6B v3](https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx), [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M), [Silero VAD](https://github.com/snakers4/silero-vad) and [Smart Turn](https://huggingface.co/pipecat-ai/smart-turn-v3). Each model and library keeps its own licence. The two files in `frontend/public/worklets/` come from speech-to-speech (Apache-2.0, see `third_party/`).
