#!/usr/bin/env bash
# Speak Me: bash start.sh           cài (lần đầu) rồi chạy
#             bash start.sh install   cài lại thư viện và model
#             bash start.sh deps      chỉ cài thư viện, không tải model (dùng khi build Docker)
#             bash start.sh bench 1 5 6   giả lập 1, 5, 6 người cùng nói (tắt app trước)
#             bash start.sh test      đo chất lượng/tốc độ (khi app đang chạy)
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")"

say()  { printf '\033[1;34m▸ %s\033[0m\n' "$*"; }
die()  { printf '\033[1;31m✗ %s\033[0m\n' "$*" >&2; exit 1; }
conf() { local v="${!1:-}"; [ -n "$v" ] || v="$(grep -E "^$1=" config.env | tail -1 | cut -d= -f2- | sed 's/[[:space:]]*#.*//; s/[[:space:]]*$//')"; echo "${v:-${2:-}}"; }

RUNTIME="$(conf RUNTIME_DIR "$HOME/.local/share/speak-me")"; RUNTIME="${RUNTIME/#\~/$HOME}"
# Tên cũ là EngImprove: chuyển thư mục cài cũ sang tên mới thay vì tải lại, rồi kiểm tra lại thư viện một lần.
if [ "$RUNTIME" = "$HOME/.local/share/speak-me" ] && [ ! -e "$RUNTIME" ] && [ -d "$HOME/.local/share/engimprove" ]; then
  mv "$HOME/.local/share/engimprove" "$RUNTIME" && rm -f "$RUNTIME"/.installed-*
fi
MODELS="$(conf MODELS_DIR "$PWD/models")"; MODELS="${MODELS/#\~/$HOME}"; [[ "$MODELS" = /* ]] || MODELS="$PWD/$MODELS"
export RUNTIME_DIR="$RUNTIME" MODELS_DIR="$MODELS" HF_HOME="$MODELS/hf" TORCH_HOME="$MODELS/torch" NLTK_DATA="$MODELS/nltk"
export UV_LINK_MODE=copy HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 TOKENIZERS_PARALLELISM=false
unset PYTHONPATH PYTHONHOME VIRTUAL_ENV
PY="$RUNTIME/venv/bin/python"
LOGS="$RUNTIME/logs"
mkdir -p "$RUNTIME" "$LOGS" || die "Không tạo được thư mục $RUNTIME"
mkdir -p "$MODELS" && [ -w "$MODELS" ] || die "Không ghi được vào thư mục model: $MODELS"
MARK="$RUNTIME/.installed-$(sha256sum requirements.lock | cut -c1-12)"
MODELS_MARK="$MODELS/.ready"

install_llama() {
  if [ -x "$RUNTIME/llama/llama-server" ] && "$RUNTIME/llama/llama-server" --version >/dev/null 2>&1; then return; fi
  say "Tải llama.cpp (bản CPU dựng sẵn)"
  local url="" tmp="$RUNTIME/llama.tmp"
  rm -rf "$tmp" "$RUNTIME/llama"; mkdir -p "$tmp"
  # Tự tải bằng trình duyệt: đặt file llama-*-bin-ubuntu-x64.tar.gz vào thư mục speak-me (hoặc models/)
  local archive; archive="$(ls -t llama-*-bin-ubuntu-x64.tar.gz "$MODELS"/llama-*-bin-ubuntu-x64.tar.gz 2>/dev/null | head -1)"
  [ -z "$archive" ] || { say "Dùng file có sẵn: $archive"; url="file://$(readlink -f "$archive" | sed 's/ /%20/g')"; }
  [ -n "${url:-}" ] || url="$(curl -fsSL 'https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=10' \
        | grep -oE '"browser_download_url": *"[^"]+/llama-[^"/]+-bin-ubuntu-x64\.tar\.gz"' | head -1 | cut -d'"' -f4)"
  if [ -n "$url" ] && curl -fL --retry 3 --progress-bar "$url" | tar -xz -C "$tmp"; then
    local bin; bin="$(find "$tmp" -name llama-server -type f | head -1)"
    if [ -n "$bin" ]; then
      mv "$(dirname "$bin")" "$RUNTIME/llama"; chmod +x "$RUNTIME/llama/llama-server"
      if "$RUNTIME/llama/llama-server" --version >/dev/null 2>&1; then rm -rf "$tmp"; return; fi
    fi
  fi
  say "Bản dựng sẵn không chạy được trên máy này, chuyển sang tự biên dịch (10-20 phút)"
  command -v git >/dev/null && command -v g++ >/dev/null || die "Cần trình biên dịch. Chạy: sudo apt install -y git build-essential   rồi chạy lại."
  rm -rf "$tmp" "$RUNTIME/llama"
  git clone --depth 1 https://github.com/ggml-org/llama.cpp "$tmp" || die "Không tải được mã nguồn llama.cpp"
  "$UV" tool run cmake -S "$tmp" -B "$tmp/build" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DLLAMA_OPENSSL=OFF \
    && "$UV" tool run cmake --build "$tmp/build" --target llama-server -j"$(nproc)" || die "Biên dịch llama.cpp thất bại"
  mkdir -p "$RUNTIME/llama" && cp "$tmp/build/bin/llama-server" "$RUNTIME/llama/" && rm -rf "$tmp"
}

free_gb() { df -Pk "$1" | awk 'NR==2{print int($4/1024/1024)}'; }

fetch_models() {
  [ -n "$(find "$MODELS" -name '*.gguf' -print -quit)" ] || [ "$(free_gb "$MODELS")" -ge 5 ] \
    || die "Ổ chứa $MODELS chỉ còn $(free_gb "$MODELS") GB, cần khoảng 5 GB cho model."
  say "Tải model vào $MODELS (khoảng 4,5 GB, chỉ lần đầu)"
  "$PY" scripts/fetch_models.py || exit 1
  touch "$MODELS_MARK"
}

install_all() {
  [ "$(uname -s)-$(uname -m)" = "Linux-x86_64" ] || die "Bản này dành cho Linux x86_64."
  command -v curl >/dev/null || die "Thiếu curl. Chạy: sudo apt install -y curl"
  [ -x "$PY" ] || [ "$(free_gb "$RUNTIME")" -ge 4 ] || die "Ổ chứa $RUNTIME chỉ còn $(free_gb "$RUNTIME") GB, cần khoảng 4 GB cho thư viện. Đổi RUNTIME_DIR trong config.env."
  UV="$(command -v uv || true)"
  if [ -z "$UV" ] || ! "$UV" pip install --help 2>/dev/null | grep -q torch-backend; then
    UV="$RUNTIME/bin/uv"
    if [ ! -x "$UV" ]; then
      say "Tải uv (trình cài Python)"
      curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$RUNTIME/bin" UV_NO_MODIFY_PATH=1 sh || die "Không tải được uv"
    fi
  fi
  say "Cài thư viện Python (khoảng 1,5 GB)"
  "$UV" venv -q --allow-existing --python 3.12 "$RUNTIME/venv" || die "Không tạo được môi trường Python"
  if ! "$UV" pip install -p "$PY" --no-deps --torch-backend cpu -r requirements.lock; then
    say "Không cài được bản CPU gọn nhẹ, chuyển sang nguồn PyPI (nặng hơn khoảng 3 GB)"
    "$UV" pip install -p "$PY" --override scripts/overrides.txt \
      "speech-to-speech[kokoro]==1.1.0" "onnx-asr[cpu,hub]" python-multipart "$(grep -oE 'https://.*spacy.*whl' requirements.lock)" \
      || die "Cài thư viện thất bại"
  fi
  "$PY" -c "import torch, kokoro, onnx_asr, speech_to_speech" || die "Thư viện cài chưa đủ. Chạy lại: bash start.sh install"
  install_llama
  touch "$MARK"
}

case "${1:-run}" in
  install) rm -f "$MARK" "$MODELS_MARK"; install_all; fetch_models; say "Cài xong. Chạy: bash start.sh"; exit 0 ;;
  deps)    install_all; exit 0 ;;
  test)    [ -x "$PY" ] || die "Chưa cài. Chạy: bash start.sh"; HF_HUB_OFFLINE=1 exec "$PY" scripts/bench.py ;;
  bench)   [ -x "$PY" ] || die "Chưa cài. Chạy: bash start.sh"
           if (exec 3<>"/dev/tcp/127.0.0.1/$(conf LLM_PORT 8323)") 2>/dev/null; then die "App đang chạy. Nhấn Ctrl+C ở cửa sổ đó trước, để số đo không bị lẫn."; fi
           shift; HF_HUB_OFFLINE=1 exec "$PY" -W ignore scripts/bench_multi.py "$@" ;;
  run)     ;;
  *)       die "Lệnh không hợp lệ. Dùng: bash start.sh [install|deps|test|bench]" ;;
esac

[ -f "$MARK" ] || install_all
[ -f "$MODELS_MARK" ] || fetch_models

APP_PORT="$(conf APP_PORT 8321)"; URL="http://localhost:$APP_PORT"
for p in "$APP_PORT" "$(conf S2S_PORT 8322)" "$(conf LLM_PORT 8323)"; do
  if (exec 3<>"/dev/tcp/127.0.0.1/$p") 2>/dev/null; then die "Cổng $p đang bận (app có thể đang chạy sẵn: $URL). Tắt nó hoặc đổi cổng trong config.env."; fi
done

# Đổi LLM_PROFILE trong config.env thì tự tải model mới tương ứng.
LLM_CMD="$("$PY" - <<'PY'
import shlex, sys
from backend import settings
from backend.llm import find_gguf, llama_command
model = find_gguf(settings.LLM_PROFILE)
if model: print(shlex.join(llama_command(model, settings.LLM_PORT, slots=2, ctx=settings.LLM_CTX, thinking=False)))
PY
)" || die "config.env có giá trị sai (xem dòng trên)."
if [ -z "$LLM_CMD" ]; then
  say "Tải model LLM đã chọn trong config.env"
  "$PY" scripts/fetch_models.py --llm "$(conf LLM_PROFILE gemma | tr '[:upper:]' '[:lower:]')" || exit 1
  exec bash "$0" run
fi

PIDS=()
cleanup() {
  trap '' INT TERM; trap - EXIT; echo; say "Đang tắt"
  kill "${PIDS[@]}" 2>/dev/null
  for _ in 1 2 3 4 5 6; do kill -0 "${PIDS[@]}" 2>/dev/null || break; sleep 0.5; done
  kill -9 "${PIDS[@]}" 2>/dev/null; wait 2>/dev/null
}
trap cleanup EXIT; trap 'exit 0' INT TERM

wait_for() { # tên, url, pid, file log, số giây
  for _ in $(seq "$5"); do
    curl -fs -m 2 -o /dev/null "$2" && return
    kill -0 "$3" 2>/dev/null || { tail -n 25 "$4"; die "$1 không khởi động được. Log đầy đủ: $4"; }
    sleep 1
  done
  tail -n 25 "$4"; die "$1 khởi động quá lâu. Log: $4"
}

export HF_HUB_OFFLINE=1
say "Khởi động LLM"
eval "exec $LLM_CMD" >"$LOGS/llm.log" 2>&1 & PIDS+=($!); LLM_PID=$!
say "Khởi động web và Parakeet"
"$PY" -m uvicorn backend.app:app --host "$(conf APP_HOST 127.0.0.1)" --port "$APP_PORT" --log-level warning >"$LOGS/app.log" 2>&1 & PIDS+=($!); APP_PID=$!
wait_for "Web" "http://127.0.0.1:$APP_PORT/api/config" "$APP_PID" "$LOGS/app.log" 60
wait_for "LLM" "http://127.0.0.1:$(conf LLM_PORT 8323)/health" "$LLM_PID" "$LOGS/llm.log" 240
say "Khởi động speech-to-speech (Silero, Smart Turn, Kokoro)"
"$PY" -m backend.voice_server >"$LOGS/voice.log" 2>&1 & PIDS+=($!); S2S_PID=$!
wait_for "speech-to-speech" "http://127.0.0.1:$(conf S2S_PORT 8322)/v1/pool" "$S2S_PID" "$LOGS/voice.log" 300

printf '\n\033[1;32m✓ Sẵn sàng: %s\033[0m\n  Nhấn Ctrl+C để tắt. Log: %s\n\n' "$URL" "$LOGS"
[ -n "${NO_BROWSER:-}" ] || (xdg-open "$URL" >/dev/null 2>&1 &)
wait -n "${PIDS[@]}"
die "Một thành phần đã dừng. Xem log trong $LOGS"
