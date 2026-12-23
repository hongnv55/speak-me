# EngImprove

[English](README.md) | **Tiếng Việt**

Gia sư luyện nói tiếng Anh cho người Việt, chạy hoàn toàn trên máy của bạn. Bạn nói, Alex sửa ngay bằng giọng nói những câu sai hoặc chưa tự nhiên, rồi trò chuyện tiếp. Không cần GPU, không cần API key; giọng nói của bạn không rời khỏi máy.

![Nền tảng](https://img.shields.io/badge/platform-Linux%20x86__64-informational) ![GPU](https://img.shields.io/badge/GPU-not%20required-success) ![Docker](https://img.shields.io/badge/docker-compose-blue)

> **Bạn:** Yesterday I go to the market and buy many fruit.
> **Alex:** Quick fix: "Yesterday I went to the market and bought a lot of fruit." Nice! What did you get?

## Điểm chính

- **Sửa bằng giọng nói trong từng lượt**: lỗi ngữ pháp, và cả câu đúng nhưng chưa tự nhiên nếu bạn muốn.
- **Giải thích tiếng Việt** trên màn hình, viết vào lúc không ai nói.
- **Ôn lỗi và lịch sử**: nghe lại giọng mình, ôn câu từng sai, hoặc soát lại cả buổi bằng model có suy luận.
- **Trò chuyện dài**: lượt cũ được tự động tóm tắt trước khi đầy ngữ cảnh.
- **Dashboard**: độ trễ từng khâu, số token mỗi giây, RAM và CPU của từng thành phần.

Xem thêm: [Tính năng](docs/vi/features.md).

## Cách hoạt động

```mermaid
flowchart LR
    B["Trình duyệt<br/>micro và loa"] <-->|âm thanh| W["Ứng dụng web<br/>FastAPI, SQLite"]
    W <--> V["speech-to-speech<br/>nhận biết lượt nói"]
    V --> S["Parakeet<br/>giọng nói thành chữ"]
    S --> L["llama.cpp<br/>Qwen3.5 4B hoặc Gemma 4 E2B"]
    L --> T["Kokoro<br/>chữ thành giọng nói"]
    T --> V
```

Chi tiết: [Kiến trúc](docs/vi/architecture.md).

## Cấu hình máy

| | Tối thiểu (ước tính) | Khuyến nghị (đang dùng) |
|---|---|---|
| Hệ điều hành | Linux x86_64 | Linux x86_64 |
| CPU | 4 nhân vật lý, có AVX2 | 8 nhân |
| RAM | 12 GB | 16 GB |
| Ổ đĩa trống | 10 GB | từ 15 GB |
| GPU | không cần | không cần |

Cần thêm `curl` (chạy trực tiếp) hoặc Docker có Compose v2, và một trình duyệt mới. Chỉ cần mạng ở lần cài đầu tiên.

## Chạy nhanh

```bash
git clone https://github.com/hongnv55/speak-me.git
cd speak-me
```

**Chạy trực tiếp**

```bash
bash start.sh
```

**Chạy bằng Docker**

```bash
docker compose up --build
```

Lần đầu app tải khoảng 4 GB model vào `models/`. Khi hiện `✓ Sẵn sàng`, mở <http://localhost:8321>. Nhấn `Ctrl+C` để tắt.

Nếu mạng chặn việc tải, xem [Tải model bằng tay](docs/vi/deployment.md#tải-model-bằng-tay).

## Cấu hình

Sửa `config.env` rồi chạy lại. Các mục hay đổi nhất:

| Mục | Tác dụng |
|---|---|
| `LLM_PROFILE` | `qwen` (Qwen3.5 4B) hoặc `gemma` (Gemma 4 E2B) |
| `END_SILENCE_MS` | Tăng lên 900-1200 nếu Alex cướp lời khi bạn ngập ngừng |
| `KOKORO_LANG` | `a` giọng Mỹ, `b` giọng Anh |
| `LLM_CTX` | Càng lớn Alex nhớ càng lâu, tốn thêm RAM |

Toàn bộ cấu hình: [Triển khai](docs/vi/deployment.md#cấu-hình).

## Tài liệu

| Tài liệu | Nội dung |
|---|---|
| [Tính năng](docs/vi/features.md) | Từng màn hình và cách Alex sửa lỗi |
| [Kiến trúc](docs/vi/architecture.md) | Thành phần, luồng dữ liệu, trí nhớ, lưu trữ, API |
| [Triển khai](docs/vi/deployment.md) | Chạy trực tiếp và Docker, cấu hình, mở từ máy khác, xử lý sự cố |

## Quyền riêng tư

Bản ghi âm và lịch sử nằm trong `data/` trên máy bạn. App không có đăng nhập, nên mặc định chỉ nhận kết nối từ chính máy đó.

## Nguồn sử dụng

Xây trên [speech-to-speech](https://github.com/huggingface/speech-to-speech), [llama.cpp](https://github.com/ggml-org/llama.cpp), [Parakeet TDT 0.6B v3](https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx), [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M), [Silero VAD](https://github.com/snakers4/silero-vad) và [Smart Turn](https://huggingface.co/pipecat-ai/smart-turn-v3). Mỗi model và thư viện giữ giấy phép riêng. Hai tệp trong `frontend/public/worklets/` lấy từ speech-to-speech (Apache-2.0, xem `third_party/`).
