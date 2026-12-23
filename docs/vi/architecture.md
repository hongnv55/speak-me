# Kiến trúc

[English](../en/architecture.md) | **Tiếng Việt** · [README](../../README.vi.md) · [Tính năng](features.md) · [Triển khai](deployment.md)

## Thành phần

`start.sh` chạy ba tiến trình. Tiến trình thứ tư chỉ bật khi soát lại một buổi.

```mermaid
flowchart TB
    UI["Trình duyệt<br/>React"]
    subgraph HOST["Máy của bạn (hoặc một container)"]
        subgraph APP["Ứng dụng web, cổng 8321"]
            PROXY["Proxy realtime"]
            STT["Parakeet TDT 0.6B v3 INT8"]
            MEM["Trí nhớ<br/>ngữ cảnh và tóm tắt"]
            EXP["Giải thích"]
            MET["Đo đạc"]
        end
        subgraph S2S["speech-to-speech, cổng 8322"]
            VAD["Silero VAD"] --> TURN["Smart Turn"]
            TTS["Kokoro-82M"]
        end
        subgraph LLM["llama-server, cổng 8323"]
            SLOT0["Làn 0: trò chuyện"]
            SLOT1["Làn 1: giải thích và tóm tắt"]
        end
        REV["llama-server soát lại, cổng 8324<br/>bật khi cần"]
        DB[("data/<br/>SQLite và file WAV")]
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

| Thành phần | Mã nguồn | Vai trò |
|---|---|---|
| Ứng dụng web | `backend/app.py` | Phục vụ giao diện, chuyển tiếp kết nối realtime, lưu lượt nói |
| Giọng nói thành chữ | `backend/asr.py` | Parakeet qua ONNX Runtime |
| Chuỗi giọng nói | `backend/voice_server.py` | Khởi động speech-to-speech với cấu hình và prompt của app |
| Gia sư | `backend/tutor.py` | Prompt, chủ đề, độ khó, tách câu sửa |
| Việc của LLM | `backend/llm.py` | Giải thích, soát lại buổi, lệnh chạy llama-server |
| Trí nhớ | `backend/memory.py` | Giới hạn ngữ cảnh và tự tóm tắt |
| Đo đạc | `backend/metrics.py` | Thời gian từng khâu, tình trạng tiến trình |
| Lưu trữ | `backend/db.py` | SQLite |
| Giao diện | `frontend/src/` | React. Bản build sẵn nằm ở `frontend/dist/` |

## Một lượt nói

```mermaid
sequenceDiagram
    actor U as Người học
    participant W as Ứng dụng web
    participant V as speech-to-speech
    participant S as Parakeet
    participant L as llama-server
    U->>W: luồng âm thanh
    W->>V: luồng âm thanh
    Note over V: Silero VAD thấy im lặng,<br/>Smart Turn xác nhận đã nói xong
    V->>S: trọn câu nói (WAV)
    S-->>V: phần chữ
    V->>W: yêu cầu trả lời kèm lịch sử
    W->>L: lịch sử đã rút gọn, làn 0
    L-->>V: token, trả dần
    Note over V: Kokoro đọc từng câu<br/>ngay khi câu đó viết xong
    V-->>W: âm thanh và chữ
    W-->>U: Alex nói
    W->>W: lưu lượt nói, tách câu sửa
    W->>L: giải thích tiếng Việt khi rảnh, làn 1
```

Các khâu chạy gối nhau: LLM viết tiếp câu thứ hai trong lúc Kokoro đọc câu đầu. Khi người học nói chen, câu trả lời bị hủy và llama-server ngừng viết.

## Các quyết định thiết kế

| Quyết định | Lý do |
|---|---|
| Chỉ chép lời khi đã nói trọn câu | Chép lời liên tục sẽ chiếm CPU trong lúc người học đang nói |
| LLM có hai làn | Việc nền không đẩy cuộc trò chuyện ra khỏi bộ nhớ đệm prompt |
| Hủy việc nền khi có người nói | CPU là chỗ nghẽn, cuộc trò chuyện được ưu tiên |
| Thay prompt giọng nói có sẵn của speech-to-speech bằng prompt của app | Quy tắc có sẵn chỉ cho sửa khi được hỏi |
| Câu sửa có khuôn cố định | Vừa đọc thành tiếng được, vừa tách được mà không cần gọi LLM lần hai |

## Trí nhớ

speech-to-speech luôn gửi toàn bộ lịch sử. Ứng dụng web quyết định LLM thực sự thấy phần nào.

```mermaid
flowchart LR
    A["Trả lời xong một lượt"] --> B{"Ngữ cảnh đã đạt<br/>LLM_COMPACT_AT?"}
    B -->|chưa| Z["Tiếp tục"]
    B -->|rồi| C["Làn 1 tóm tắt lượt cũ<br/>giữ nguyên văn 8 lượt cuối"]
    C --> D["Chờ lúc rảnh"]
    D --> E["Thay bằng bản tóm tắt<br/>và nạp trước vào làn 0"]
    E --> Z
```

Ngưỡng là `LLM_COMPACT_AT` phần trăm của `LLM_CTX`, hoặc còn cách mức đầy 450 token nếu điểm này đến trước. Nếu ngữ cảnh đầy trước khi tóm tắt xong, các lượt cũ nhất bị bỏ để cuộc trò chuyện không bị đứt.

## Lưu trữ

Tất cả nằm trong `data/`.

| Mục | Nội dung |
|---|---|
| `sessions` | Giờ bắt đầu và kết thúc, chủ đề, độ khó, cách sửa, model, trạng thái soát lại |
| `turns` | Phần chữ, câu trả lời, câu sửa, giải thích, kết quả soát, tên file ghi âm, đã nhớ hay chưa |
| `metrics` | Thời gian của lượt nói, giải thích và tóm tắt |
| `audio/<lượt>.wav` | Ghi âm một lượt nói, trừ khi `SAVE_AUDIO=0` |

## Giao diện HTTP

| Đường dẫn | Mục đích |
|---|---|
| `GET /api/status` | Từng thành phần đã sẵn sàng chưa |
| `GET /api/config` | Chủ đề, độ khó, giọng, tên model |
| `GET`, `DELETE /api/dashboard` | Số liệu Dashboard; xóa số liệu |
| `GET /api/sessions`, `GET`, `DELETE /api/sessions/{id}` | Lịch sử |
| `POST /api/sessions/{id}/review` | Bắt đầu soát lại |
| `GET /api/mistakes`, `POST /api/turns/{id}/mastered/{0 hoặc 1}` | Ôn lỗi |
| `GET /api/audio/{name}` | Nghe bản ghi âm |
| `WS /ws/talk` | Trò chuyện |
| `POST /v1/audio/transcriptions`, `POST /llm/v1/chat/completions` | Nội bộ, speech-to-speech dùng |

`/ws/talk` từ chối trang web từ nguồn khác.

## Phát triển

```bash
cd frontend
npm install
npm run build      # ghi ra frontend/dist
```

`tests/` chứa các model giả để thử cả chuỗi mà không cần tải model thật.
