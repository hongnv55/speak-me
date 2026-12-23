# EngImprove

Luyện nói tiếng Anh trên máy cá nhân. Bạn nói, Alex sửa ngay câu sai hoặc chưa hay bằng giọng nói, rồi trò chuyện tiếp. Giải thích tiếng Việt hiện trên màn hình.

## Chạy

```bash
bash start.sh
```

Lần đầu script tự cài thư viện và tải model (model khoảng 4,5 GB vào `models/`, thư viện khoảng 1,5 GB vào `~/.local/share/engimprove`). Các lần sau chỉ cần nạp model. Khi hiện `✓ Sẵn sàng`, trình duyệt mở http://localhost:8321. Nhấn `Ctrl+C` để tắt.

Cần Linux x86_64 và `curl`. Không cần GPU, Python hay Node.

## Dashboard

Mục **Dashboard** hiện thời gian chờ từng khâu (im lặng, nghe, nghĩ, cất giọng), tốc độ LLM, RAM và CPU của từng thành phần, và so sánh các model đã dùng. Mở được cả khi đang nói chuyện.

## Đo trên máy này

Để app chạy, mở cửa sổ khác:

```bash
bash start.sh test
```

Script đo 40 câu (20 sai, 10 chưa tự nhiên, 10 đã tốt): tỉ lệ sửa đúng, sửa nhầm, độ trễ; và Parakeet có giữ nguyên lỗi khi nghe không.

Giả lập nhiều người cùng nói (tắt app trước):

```bash
bash start.sh bench 1 5 6
```

## Đổi sang Qwen3.5-4B

Trong `config.env`, đổi `LLM_PROFILE=gemma` thành `LLM_PROFILE=qwen`, rồi chạy lại `bash start.sh`. Model mới tự tải nếu chưa có. Muốn dùng model khác, đổi `GEMMA_REPO`/`GEMMA_FILE` hoặc `QWEN_REPO`/`QWEN_FILE`.

## Chỉnh thường gặp (config.env)

| Vấn đề | Sửa |
|---|---|
| Alex cướp lời khi bạn ngập ngừng | tăng `END_SILENCE_MS` lên 900-1200 |
| Tiếng ồn kích hoạt micro | tăng `VAD_THRESHOLD` lên 0.7 |
| Muốn giọng Anh-Anh | `KOKORO_LANG=b`, rồi `bash start.sh install` để tải giọng |
| Muốn Alex nhớ lâu hơn | tăng `LLM_CTX` lên 8192. Đạt `LLM_COMPACT_AT` (90%) thì tự tóm tắt lượt cũ |
| Soát lại quá chậm | `REVIEW_THINK_TOKENS=0` |
| Không muốn lưu ghi âm | `SAVE_AUDIO=0` |

Lời dặn cho Alex (prompt), chủ đề và độ khó nằm ở `backend/tutor.py`.

## Cấu trúc

| Phần | Vai trò |
|---|---|
| `backend/app.py` | Web, proxy realtime, STT Parakeet INT8, lưu SQLite |
| `backend/voice_server.py` | Chạy speech-to-speech: Silero VAD, Smart Turn, Kokoro |
| `backend/metrics.py` | Đo từng khâu cho mục Dashboard |
| `backend/llm.py` | llama.cpp: giải thích lúc rảnh, soát lại cả buổi bằng Qwen |
| `backend/tutor.py` | Prompt, tách câu sửa |
| `frontend/` | React. Bản build sẵn ở `frontend/dist`; sửa xong chạy `npm install && npm run build` |
| `models/` | Toàn bộ model. Xem `models/README.md` nếu muốn tự tải |
| `data/` | Lịch sử và ghi âm của bạn, chỉ nằm trên máy này |

Log: `~/.local/share/engimprove/logs/`. Hai tệp trong `frontend/public/worklets/` lấy từ huggingface/speech-to-speech (Apache-2.0, giấy phép ở `third_party/`).
