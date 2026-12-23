# Thư mục model

`bash start.sh` tự tải mọi thứ vào đây. File nào đã có sẵn thì bỏ qua.

| Thư mục | Nội dung |
|---|---|
| `gemma/` | Gemma 4 E2B (.gguf) |
| `qwen/` | Qwen3.5-4B (.gguf), chỉ có khi dùng tới |
| `parakeet-v3-int8/` | Parakeet: 2 file `.int8.onnx`, `nemo128.onnx`, `vocab.txt`, `config.json` |
| `hf/` | Kokoro và Smart Turn |
| `torch/`, `nltk/` | Silero VAD và dữ liệu tách câu |

Tự tải tay: đặt file `.gguf` vào `gemma/` hoặc `qwen/` (hay thẳng vào `models/`), và giữ nguyên tên gốc. Tên file phải chứa giá trị `GEMMA_FILE` hoặc `QWEN_FILE` trong `config.env`.

Đổi nơi đặt model: sửa `MODELS_DIR` trong `config.env`.
