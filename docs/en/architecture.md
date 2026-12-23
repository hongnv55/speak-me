# Architecture

**English** | [Tiếng Việt](../vi/architecture.md) · [README](../../README.md) · [Features](features.md) · [Deployment](deployment.md)

## Components

`start.sh` runs three processes. A fourth is started only for a session review.

```mermaid
flowchart TB
    UI["Browser<br/>React"]
    subgraph HOST["Your computer (or one container)"]
        subgraph APP["Web app, port 8321"]
            PROXY["Realtime proxy"]
            STT["Parakeet TDT 0.6B v3 INT8"]
            MEM["Memory<br/>context and summaries"]
            EXP["Explanations"]
            MET["Metrics"]
        end
        subgraph S2S["speech-to-speech, port 8322"]
            VAD["Silero VAD"] --> TURN["Smart Turn"]
            TTS["Kokoro-82M"]
        end
        subgraph LLM["llama-server, port 8323"]
            SLOT0["Slot 0: conversation"]
            SLOT1["Slot 1: explanations and summaries"]
        end
        REV["Review llama-server, port 8324<br/>on demand"]
        DB[("data/<br/>SQLite and WAV files")]
    end
    UI <-->|"WebSocket /ws/talk"| PROXY
    PROXY <--> S2S
    TURN --> STT
    S2S --> MEM --> SLOT0
    EXP --> SLOT1
    MEM --> SLOT1
    APP -.-> REV
    APP --> DB
```

| Component | Source | Role |
|---|---|---|
| Web app | `backend/app.py` | Serves the interface, relays the realtime connection, stores turns |
| Speech to text | `backend/asr.py` | Parakeet through ONNX Runtime |
| Voice pipeline | `backend/voice_server.py` | Starts speech-to-speech with the app's settings and prompt |
| Tutor | `backend/tutor.py` | Prompt, topics, levels, parsing of corrections |
| LLM tasks | `backend/llm.py` | Explanations, session review, llama-server command line |
| Memory | `backend/memory.py` | Context budget and automatic summaries |
| Metrics | `backend/metrics.py` | Timing per stage, process statistics |
| Storage | `backend/db.py` | SQLite |
| Interface | `frontend/src/` | React. The built version is in `frontend/dist/` |

## One turn

```mermaid
sequenceDiagram
    actor U as Learner
    participant W as Web app
    participant V as speech-to-speech
    participant S as Parakeet
    participant L as llama-server
    U->>W: audio stream
    W->>V: audio stream
    Note over V: Silero VAD hears silence,<br/>Smart Turn confirms the end
    V->>S: complete utterance (WAV)
    S-->>V: transcript
    V->>W: chat request with history
    W->>L: trimmed history, slot 0
    L-->>V: tokens, streamed
    Note over V: Kokoro reads each sentence<br/>as soon as it is complete
    V-->>W: audio and text
    W-->>U: Alex speaks
    W->>W: store turn, extract correction
    W->>L: explain in Vietnamese when idle, slot 1
```

Stages overlap: the LLM keeps writing the second sentence while Kokoro reads the first. If the learner speaks over Alex, the reply is cancelled and llama-server stops generating.

## Design decisions

| Decision | Reason |
|---|---|
| Speech to text transcribes complete utterances | Continuous transcription would occupy the CPU while the learner speaks |
| Two LLM slots | Background work does not evict the conversation from the prompt cache |
| Background work is cancelled when someone speaks | The CPU is the bottleneck, and the conversation comes first |
| The app's prompt replaces the built-in voice prompt of speech-to-speech | The built-in rules say to correct only when asked |
| Corrections use a fixed spoken format | They can be read aloud and parsed without a second LLM call |

## Memory

speech-to-speech always sends the whole history. The web app decides what the LLM actually sees.

```mermaid
flowchart LR
    A["Turn answered"] --> B{"Context use at or above<br/>LLM_COMPACT_AT?"}
    B -->|no| Z["Continue"]
    B -->|yes| C["Slot 1 summarises old turns<br/>keeps the last 8 verbatim"]
    C --> D["Wait until idle"]
    D --> E["Swap in the summary<br/>and preload slot 0"]
    E --> Z
```

The threshold is `LLM_COMPACT_AT` percent of `LLM_CTX`, or 450 tokens before the end if that comes first. If the context still fills up before a summary is ready, the oldest turns are dropped so that the conversation does not break.

## Storage

Everything is in `data/`.

| Item | Contents |
|---|---|
| `sessions` | Start and end time, topic, level, mode, model, review status |
| `turns` | Transcript, reply, correction, explanation, review, recording name, learned flag |
| `metrics` | Timings of turns, explanations and summaries |
| `audio/<turn>.wav` | Recording of one turn, unless `SAVE_AUDIO=0` |

## HTTP interface

| Path | Purpose |
|---|---|
| `GET /api/status` | Readiness of each component |
| `GET /api/config` | Topics, levels, voices, model names |
| `GET`, `DELETE /api/dashboard` | Dashboard data; clear the metrics |
| `GET /api/sessions`, `GET`, `DELETE /api/sessions/{id}` | History |
| `POST /api/sessions/{id}/review` | Start a review |
| `GET /api/mistakes`, `POST /api/turns/{id}/mastered/{0 or 1}` | Practice |
| `GET /api/audio/{name}` | Play a recording |
| `WS /ws/talk` | Conversation |
| `POST /v1/audio/transcriptions`, `POST /llm/v1/chat/completions` | Internal, used by speech-to-speech |

`/ws/talk` rejects pages from other origins.

## Development

```bash
cd frontend
npm install
npm run build      # writes frontend/dist
```

`tests/` contains stand-ins for the models, for testing the pipeline without downloading weights.
