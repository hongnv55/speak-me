"""Tải model về máy. Chạy lại được nhiều lần: phần đã có sẽ bỏ qua."""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.pop("HF_HUB_OFFLINE", None)
from backend import settings  # noqa: E402


def hub_file(repo, name):
    """File đã có trong models/hf thì dùng luôn, không cần mạng."""
    from huggingface_hub import hf_hub_download
    from huggingface_hub.errors import LocalEntryNotFoundError
    try:
        return hf_hub_download(repo, name, local_files_only=True)
    except LocalEntryNotFoundError:
        return hf_hub_download(repo, name)


def step(name, func):
    for attempt in range(1, 4):
        try:
            print(f"  → {name}", flush=True)
            func()
            return
        except KeyboardInterrupt:
            raise
        except Exception as exc:  # noqa: BLE001
            print(f"    lỗi (lần {attempt}/3): {str(exc)[:400]}", flush=True)
            time.sleep(3 * attempt)
    raise SystemExit(f"Không tải được: {name}. Kiểm tra mạng rồi chạy lại, phần đã tải sẽ được giữ.")


def fetch_llm(profile: str):
    from huggingface_hub import HfApi, hf_hub_download

    from backend.llm import find_gguf

    if find_gguf(profile):
        return
    spec = settings.PROFILES[profile]
    files = [f for f in HfApi().list_repo_files(spec["repo"])
             if f.lower().endswith(".gguf") and "mmproj" not in f.lower() and spec["file"].lower() in f.lower()]
    if not files:
        raise RuntimeError(f"Kho {spec['repo']} không có file chứa '{spec['file']}'. Sửa lại trong config.env.")
    hf_hub_download(spec["repo"], sorted(files, key=len)[0], local_dir=settings.MODELS / profile)


def fetch_speech():
    from huggingface_hub import hf_hub_download

    def kokoro():
        for name in ("config.json", "kokoro-v1_0.pth", *(f"voices/{v}.pt" for v, _ in settings.VOICES)):
            hub_file("hexgrad/Kokoro-82M", name)

    def parakeet():
        from backend import asr
        for name in asr.FILES:
            if not (asr.FOLDER / name).is_file():
                hf_hub_download(asr.REPO, name, local_dir=asr.FOLDER)
        asr.load_model()  # nạp thử để chắc chắn file không hỏng

    def silero():
        import torch
        torch.hub.load("snakers4/silero-vad:master", "silero_vad", trust_repo=True, skip_validation=True)

    def smart_turn():
        from speech_to_speech.VAD import smart_turn as st
        hub_file(st.MODEL_REPO_ID, st.MODEL_FILENAME)

    def nltk_data():
        # Máy đi qua proxy công ty: nltk mặc định từ chối, trong khi địa chỉ tải ở đây là cố định.
        os.environ.setdefault("NLTK_ALLOW_PROXIED_URLOPEN", "1")
        import nltk
        for folder, name in (("tokenizers", "punkt_tab"), ("taggers", "averaged_perceptron_tagger_eng")):
            try:
                nltk.data.find(f"{folder}/{name}/")
                continue
            except LookupError:
                pass
            if not nltk.download(name, download_dir=os.environ.get("NLTK_DATA"), quiet=True):
                raise RuntimeError(f"nltk {name}")

    step("Silero VAD (phát hiện tiếng nói)", silero)
    step("Smart Turn (nhận biết nói xong câu)", smart_turn)
    step("Dữ liệu tách câu", nltk_data)
    step("Kokoro-82M (giọng đọc, ~330 MB)", kokoro)
    step("Parakeet v3 INT8 (nghe, ~670 MB)", parakeet)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--llm", choices=list(settings.PROFILES))
    args = parser.parse_args()
    if not args.llm:
        fetch_speech()
    profile = args.llm or settings.LLM_PROFILE
    step(f"{settings.PROFILES[profile]['label']} (LLM, ~3 GB)", lambda: fetch_llm(profile))
