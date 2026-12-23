# Triển khai

[English](../en/deployment.md) | **Tiếng Việt** · [README](../../README.vi.md) · [Tính năng](features.md) · [Kiến trúc](architecture.md)

- [Cấu hình máy](#cấu-hình-máy)
- [Chạy trực tiếp](#chạy-trực-tiếp)
- [Docker](#docker)
- [Cấu hình](#cấu-hình)
- [Tải model bằng tay](#tải-model-bằng-tay)
- [Mở từ thiết bị khác](#mở-từ-thiết-bị-khác)
- [Sao lưu và cập nhật](#sao-lưu-và-cập-nhật)
- [Xử lý sự cố](#xử-lý-sự-cố)

## Cấu hình máy

| | Tối thiểu (ước tính) | Khuyến nghị (đang dùng) |
|---|---|---|
| CPU | x86_64, 4 nhân vật lý, có AVX2 | 8 nhân |
| RAM | 12 GB | 16 GB |
| Ổ đĩa trống | 10 GB: khoảng 4 GB cho model, còn lại cho thư viện | từ 15 GB |
| Hệ điều hành | Linux | Linux |

Soát lại một buổi cần thêm RAM trống cho model thứ hai: bằng kích thước file cộng 1 GB, khoảng 3,6 GB với Qwen3.5 4B. App tự kiểm tra trước khi nạp.

## Chạy trực tiếp

```bash
bash start.sh
```

| Lệnh | Tác dụng |
|---|---|
| `bash start.sh` | Cài nếu chưa có, rồi chạy |
| `bash start.sh install` | Cài lại thư viện và kiểm tra model |
| `bash start.sh deps` | Chỉ cài thư viện, không tải model |
| `bash start.sh test` | Đo chất lượng sửa lỗi và tốc độ, khi app đang chạy |
| `bash start.sh bench 1 5 6` | Giả lập 1, 5 và 6 người cùng nói; tắt app trước |

Python, uv, llama.cpp và các thư viện nằm trong `~/.local/share/engimprove`. Không cài gì vào hệ thống. Nếu bản llama.cpp dựng sẵn không chạy được trên CPU của bạn, script tự biên dịch, khi đó cần `git` và `build-essential`.

Log: `~/.local/share/engimprove/logs/`.

## Docker

```bash
docker compose up --build        # chạy ở cửa sổ hiện tại
docker compose up --build -d     # chạy nền
docker compose logs -f           # xem tiến trình khởi động
docker compose down              # tắt
```

Một container chạy cả chuỗi xử lý. Model, bản ghi âm và `config.env` vẫn nằm trên máy bạn:

| Trên máy | Trong container |
|---|---|
| `./models` | `/app/models` |
| `./data` | `/app/data` |
| `./config.env` (chỉ đọc) | `/app/config.env` |

Bản chạy trực tiếp và bản Docker dùng chung được `models/` và `data/`, nhưng đừng chạy cả hai cùng lúc.

Các mục tùy chọn đặt trong file `.env` cạnh `docker-compose.yml`:

| Biến | Mặc định | Tác dụng |
|---|---|---|
| `HOST_PORT` | `8321` | Cổng trên máy |
| `BIND_ADDR` | `127.0.0.1` | Địa chỉ mà cổng lắng nghe |
| `PUID`, `PGID` | `1000` | Người dùng sở hữu `models/` và `data/`. Xem bằng `id -u` và `id -g` |
| `MODELS_PATH` | `./models` | Thư mục model trên máy |
| `DATA_PATH` | `./data` | Thư mục dữ liệu trên máy |

Khi dùng Docker, để nguyên `MODELS_DIR`, `RUNTIME_DIR` và `APP_PORT` trong `config.env`: image đã đặt giá trị riêng.

Sau khi sửa `config.env`:

```bash
docker compose restart
```

Xem log từng thành phần và chạy phép đo:

```bash
docker compose exec app sh -c 'tail -n 50 /opt/engimprove/logs/*.log'
docker compose exec app bash start.sh test
docker compose down && docker compose run --rm app bash start.sh bench 1 5 6
```

Container không tự bật cùng máy, vì model chiếm vài GB RAM. Nếu muốn, thêm `restart: unless-stopped` vào service.

Nếu giới hạn CPU của container, hãy đặt cả `LLM_THREADS` và `TTS_THREADS`: phần tự dò luôn thấy toàn bộ nhân của máy.

## Cấu hình

Cấu hình nằm trong `config.env`. Biến môi trường cùng tên được ưu tiên, ví dụ `LLM_CTX=8192 bash start.sh`.

| Mục | Mặc định | Ý nghĩa |
|---|---|---|
| `LLM_PROFILE` | `qwen` | Model trò chuyện: `qwen` hoặc `gemma` |
| `GEMMA_REPO`, `GEMMA_FILE` | xem trong file | Kho Hugging Face, và đoạn chữ phải có trong tên file GGUF |
| `QWEN_REPO`, `QWEN_FILE` | xem trong file | Như trên, cho Qwen |
| `LLM_CTX` | `4096` | Ngữ cảnh tính bằng token, cho mỗi làn. Thấp nhất 2048 |
| `LLM_COMPACT_AT` | `90` | Dùng tới bao nhiêu phần trăm thì tóm tắt lượt cũ. `0` là tắt |
| `REVIEW_PROFILE` | `qwen` | Model soát lại buổi |
| `REVIEW_THINK_TOKENS` | `256` | Số token suy luận cho mỗi câu. `0` nhanh hơn |
| `KOKORO_LANG` | `a` | `a` giọng Mỹ, `b` giọng Anh |
| `KOKORO_SPEED` | `1.0` | Tốc độ nói |
| `END_SILENCE_MS` | `600` | Im lặng bao lâu thì coi là nói xong |
| `VAD_THRESHOLD` | `0.6` | Ngưỡng micro từ 0 đến 1. Cao hơn thì bỏ qua nhiều tiếng ồn hơn |
| `SAVE_AUDIO` | `1` | Lưu bản ghi âm |
| `LLM_THREADS`, `TTS_THREADS` | `0` | Số luồng CPU. `0` là tự chọn |
| `APP_PORT`, `S2S_PORT`, `LLM_PORT`, `REVIEW_PORT` | `8321` đến `8324` | Các cổng trên máy |
| `MODELS_DIR`, `RUNTIME_DIR` | để trống | Nơi đặt model và thư viện |

Giọng của vùng còn lại chưa được tải sẵn. Sau khi đổi `KOKORO_LANG`, xóa `models/.ready` rồi chạy lại.

Muốn dùng model khác, đổi kho và đoạn tên file của một profile. File GGUF đã có trong `models/<profile>/` và khớp tên thì được dùng luôn, không tải.

## Tải model bằng tay

Dùng khi terminal không vào được Hugging Face nhưng trình duyệt thì được. File đã có sẽ không bị tải lại.

| Nguồn | File | Đặt vào |
|---|---|---|
| [unsloth/Qwen3.5-4B-GGUF](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/tree/main) | file GGUF bản `Q4_K_M` | `models/qwen/` |
| [istupakov/parakeet-tdt-0.6b-v3-onnx](https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx/tree/main) | `config.json`, `vocab.txt`, `nemo128.onnx`, `encoder-model.int8.onnx`, `decoder_joint-model.int8.onnx` | `models/parakeet-v3-int8/` |
| [hexgrad/Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M/tree/main) | `config.json`, `kokoro-v1_0.pth`, và trong `voices/`: `af_heart.pt`, `af_bella.pt`, `am_michael.pt`, `am_fenrir.pt` | `$KOKORO`, giọng vào `$KOKORO/voices/` |
| [pipecat-ai/smart-turn-v3](https://huggingface.co/pipecat-ai/smart-turn-v3/tree/main) | `smart-turn-v3.2-cpu.onnx` | `$TURN` |

Tạo trước thư mục cho hai dòng cuối:

```bash
HUB=models/hf/hub
KOKORO=$HUB/models--hexgrad--Kokoro-82M/snapshots/main
TURN=$HUB/models--pipecat-ai--smart-turn-v3/snapshots/main
mkdir -p $KOKORO/voices $TURN $HUB/models--hexgrad--Kokoro-82M/refs $HUB/models--pipecat-ai--smart-turn-v3/refs
printf main > $HUB/models--hexgrad--Kokoro-82M/refs/main
printf main > $HUB/models--pipecat-ai--smart-turn-v3/refs/main
```

Silero VAD và dữ liệu tách câu lấy từ GitHub, script tự tải.

Nếu không tải được llama.cpp, lấy `llama-*-bin-ubuntu-x64.tar.gz` ở trang [releases](https://github.com/ggml-org/llama.cpp/releases) và đặt cạnh `start.sh`. Cả hai cách cài đều tự dùng file này.

## Mở từ thiết bị khác

Trình duyệt chỉ cho dùng micro trên `localhost` hoặc qua HTTPS, nên mở `http://<ip>:8321` từ thiết bị khác sẽ không nói được.

**Đường hầm SSH**, cách đơn giản nhất. Trên máy kia:

```bash
ssh -L 8321:localhost:8321 user@may-cua-ban
```

Rồi mở <http://localhost:8321> trên máy đó.

**Reverse proxy có HTTPS**, cho điện thoại hoặc khi cần địa chỉ cố định. Ví dụ với [Caddy](https://caddyserver.com):

```
engimprove.example.com {
    basic_auth {
        me <chuỗi băm từ: caddy hash-password>
    }
    reverse_proxy 127.0.0.1:8321
}
```

App không có đăng nhập riêng, nên luôn đặt lớp xác thực phía trước. Proxy phải giữ nguyên header `Host` như Caddy, nếu không cuộc trò chuyện bị từ chối. Bản thân app vẫn để ở `127.0.0.1`: đừng đặt `BIND_ADDR` (Docker) hay `APP_HOST` (chạy trực tiếp) thành `0.0.0.0` trên mạng bạn không tin tưởng.

Mỗi lúc chỉ một người nói được.

## Sao lưu và cập nhật

Sao lưu `data/` khi app đã tắt. `models/` thì tải lại được.

```bash
git pull
bash start.sh                    # chạy trực tiếp
docker compose up --build -d     # Docker
```

Thư viện chỉ được cài lại khi `requirements.lock` thay đổi.

## Xử lý sự cố

| Vấn đề | Cách xử lý |
|---|---|
| Alex cướp lời khi bạn ngập ngừng | Tăng `END_SILENCE_MS` lên 900-1200 |
| Tiếng ồn kích hoạt micro | Tăng `VAD_THRESHOLD` lên 0.7 |
| Trả lời chậm | Xem khâu nào lâu nhất trên Dashboard. Đóng bớt chương trình đang dùng CPU |
| Alex quên chuyện đã nói | Tăng `LLM_CTX` lên 8192 |
| Soát lại quá chậm | `REVIEW_THINK_TOKENS=0` |
| Cổng đang bận | Có thể app đang chạy sẵn. Nếu không, đổi `APP_PORT`, hoặc `HOST_PORT` khi dùng Docker |
| Docker không ghi được vào `models` hay `data` | Đặt `PUID` và `PGID` trong `.env` theo chủ sở hữu thư mục |
| Micro không hoạt động | Dùng `localhost` hoặc HTTPS, và cho phép micro trong trình duyệt |
| Một thành phần bị dừng | Đọc log của nó: `llm.log`, `app.log`, `voice.log` hoặc `review.log` |
