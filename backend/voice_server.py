"""Khởi động speech-to-speech với cấu hình của app.

Bản gốc luôn gắn thêm bộ "Voice Rules" vào CUỐI prompt, trong đó có quy tắc chỉ sửa khi được hỏi và trả lời một câu.
Điều đó ngược với gia sư sửa lỗi ngay, lại tốn thêm khoảng 350 token mỗi lần đọc prompt trên CPU, nên ở đây
prompt của app được dùng nguyên văn.
"""
from __future__ import annotations

import os
import sys

from . import settings


def patch() -> None:
    from speech_to_speech.LLM import base_openai_compatible_language_model as base

    def plain_prompt(session_prompt: str, **_) -> str:
        return session_prompt.strip()

    if not hasattr(base, "build_voice_system_prompt"):
        raise SystemExit("Phiên bản speech-to-speech không khớp; hãy chạy: bash start.sh install")
    base.build_voice_system_prompt = plain_prompt

    # CPU chậm hơn mức 20 giây mặc định khi đọc prompt lần đầu.
    original = base.BaseOpenAICompatibleHandler.setup

    def setup(self, *args, **kwargs):
        kwargs["request_timeout_s"] = 120.0
        return original(self, *args, **kwargs)

    base.BaseOpenAICompatibleHandler.setup = setup


def arguments() -> list[str]:
    args = [
        "serve", "--host", "127.0.0.1", "--port", str(settings.S2S_PORT),
        "--no_enable_live_transcription",  # chép lời liên tục khi đang nói sẽ ngốn hết CPU
        "--stt", "openai", "--openai_stt_base_url", f"http://127.0.0.1:{settings.APP_PORT}/v1",
        "--llm_backend", "chat-completions", "--model_name", "tutor",
        "--responses_api_base_url", f"http://127.0.0.1:{settings.APP_PORT}/llm/v1", "--responses_api_api_key", "local",
        # Giữ hết lịch sử ở đây; app tự cắt bớt cho vừa LLM_CTX (xem memory.py).
        "--stream_batch_sentences", "1", "--chat_size", "500", "--no_compact_history",
        "--init_chat_prompt", "You are a friendly English tutor.",
        "--thresh", settings.get("VAD_THRESHOLD", "0.6"), "--min_silence_ms", settings.get("END_SILENCE_MS", "600"),
        "--torch_num_threads", str(settings.TTS_THREADS),
        "--tts", "kokoro", "--kokoro_device", "cpu", "--kokoro_lang_code", settings.KOKORO_LANG,
        "--kokoro_voice", settings.VOICES[0][0], "--kokoro_speed", settings.get("KOKORO_SPEED", "1.0"),
    ]
    return args + os.environ.get("S2S_EXTRA_ARGS", "").split()


def main() -> None:
    patch()
    from speech_to_speech.cli import main as run

    sys.argv = ["speech-to-speech", *arguments()]
    run()


if __name__ == "__main__":
    main()
