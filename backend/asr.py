"""Parakeet TDT 0.6B v3 INT8 (ONNX) chạy CPU, dùng cho endpoint /v1/audio/transcriptions."""
from __future__ import annotations

import io
import threading
import wave

import numpy as np

from . import settings

MODEL_NAME = "nemo-parakeet-tdt-0.6b-v3"
REPO = "istupakov/parakeet-tdt-0.6b-v3-onnx"
FILES = ("config.json", "vocab.txt", "nemo128.onnx", "decoder_joint-model.int8.onnx", "encoder-model.int8.onnx")
FOLDER = settings.MODELS / "parakeet-v3-int8"


def load_model():
    import onnx_asr
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = min(4, settings.physical_cores())
    return onnx_asr.load_model(
        MODEL_NAME, FOLDER, quantization="int8", sess_options=options, providers=["CPUExecutionProvider"]
    )


def read_wav(data: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(data)) as wav:
        if wav.getsampwidth() != 2:
            raise ValueError("chỉ hỗ trợ WAV PCM 16-bit")
        pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32) / 32768
        if wav.getnchannels() > 1:
            pcm = pcm.reshape(-1, wav.getnchannels()).mean(axis=1)
        return pcm, wav.getframerate()


class Recognizer:
    def __init__(self):
        self.model = None
        self.error: str | None = None
        self._lock = threading.Lock()

    def load(self) -> None:
        with self._lock:
            if self.model is None:
                self.model = load_model()

    def transcribe(self, wav_bytes: bytes) -> str:
        self.load()
        audio, rate = read_wav(wav_bytes)
        if len(audio) < rate // 10:
            return ""
        with self._lock:
            text = self.model.recognize(audio, sample_rate=rate)
        return str(text or "").strip()
