"""Đọc config.env và quy về một chỗ. Biến môi trường cùng tên được ưu tiên."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load() -> dict[str, str]:
    values: dict[str, str] = {}
    path = ROOT / "config.env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            values[key.strip()] = value.split(" #")[0].strip().strip("\"'")
    return values


_FILE = _load()


def get(key: str, default: str = "") -> str:
    return os.environ.get(key) or _FILE.get(key) or default


def get_int(key: str, default: int) -> int:
    try:
        return int(get(key, str(default)))
    except ValueError:
        return default


def physical_cores() -> int:
    seen = set()
    try:
        phys = core = None
        for line in Path("/proc/cpuinfo").read_text().splitlines() + [""]:
            if line.startswith("physical id"):
                phys = line.split(":")[1].strip()
            elif line.startswith("core id"):
                core = line.split(":")[1].strip()
            elif not line.strip() and core is not None:
                seen.add((phys, core))
                phys = core = None
    except OSError:
        pass
    return len(seen) or max(1, (os.cpu_count() or 2) // 2)


RUNTIME = Path(get("RUNTIME_DIR") or Path.home() / ".local/share/engimprove").expanduser()
MODELS = ROOT / Path(get("MODELS_DIR") or "models").expanduser()  # đường dẫn tuyệt đối thì giữ nguyên
DATA = Path(get("DATA_DIR") or ROOT / "data")

APP_PORT = get_int("APP_PORT", 8321)
S2S_PORT = get_int("S2S_PORT", 8322)
LLM_PORT = get_int("LLM_PORT", 8323)
REVIEW_PORT = get_int("REVIEW_PORT", 8324)
LLM_URL = f"http://127.0.0.1:{LLM_PORT}"
S2S_WS = f"ws://127.0.0.1:{S2S_PORT}/v1/realtime"

PROFILES = {
    "gemma": {
        "label": "Gemma 4 E2B",
        "repo": get("GEMMA_REPO", "unsloth/gemma-4-E2B-it-GGUF"),
        "file": get("GEMMA_FILE", "UD-Q4_K_XL"),
    },
    "qwen": {
        "label": "Qwen3.5 4B",
        "repo": get("QWEN_REPO", "bartowski/Qwen_Qwen3.5-4B-GGUF"),
        "file": get("QWEN_FILE", "Q4_K_M"),
    },
}
LLM_PROFILE = get("LLM_PROFILE", "gemma").lower()
REVIEW_PROFILE = get("REVIEW_PROFILE", "qwen").lower()
for _name in (LLM_PROFILE, REVIEW_PROFILE):
    if _name not in PROFILES:
        raise SystemExit(f"config.env: không có model '{_name}'. Chọn: {', '.join(PROFILES)}")

LLM_CTX = max(2048, get_int("LLM_CTX", 4096))
LLM_COMPACT_AT = min(95, max(0, get_int("LLM_COMPACT_AT", 90)))
LLM_THREADS = get_int("LLM_THREADS", 0) or physical_cores()
TTS_THREADS = get_int("TTS_THREADS", 0) or max(2, min(4, physical_cores()))

KOKORO_LANG = "b" if get("KOKORO_LANG", "a").lower() == "b" else "a"
VOICES = {
    "a": [
        ("af_heart", "Heart (nữ, Mỹ)"),
        ("af_bella", "Bella (nữ, Mỹ)"),
        ("am_michael", "Michael (nam, Mỹ)"),
        ("am_fenrir", "Fenrir (nam, Mỹ)"),
    ],
    "b": [
        ("bf_emma", "Emma (nữ, Anh)"),
        ("bf_isabella", "Isabella (nữ, Anh)"),
        ("bm_george", "George (nam, Anh)"),
        ("bm_fable", "Fable (nam, Anh)"),
    ],
}[KOKORO_LANG]
SAVE_AUDIO = get("SAVE_AUDIO", "1") == "1"
