"""Giọng tổng hợp eSpeak chỉ dùng cho kiểm thử (thay Kokoro và micro)."""
import ctypes
import io
import wave

import espeakng_loader

_lib = ctypes.CDLL(espeakng_loader.get_library_path())
_RATE = _lib.espeak_ng_InitializePath(espeakng_loader.get_data_path().encode()) or 0
RATE = _lib.espeak_Initialize(2, 0, espeakng_loader.get_data_path().encode(), 0)
_lib.espeak_SetVoiceByName(b"en-us")
_buf: list[bytes] = []


@ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_short), ctypes.c_int, ctypes.c_void_p)
def _cb(samples, count, _):
    if samples and count:
        _buf.append(ctypes.string_at(samples, count * 2))
    return 0


_lib.espeak_SetSynthCallback(_cb)


def pcm(text: str) -> bytes:
    _buf.clear()
    data = text.encode()
    _lib.espeak_Synth(data, len(data) + 1, 0, 1, 0, 1, None, None)
    _lib.espeak_Synchronize()
    return b"".join(_buf)


def wav(raw: bytes, rate: int = RATE) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate), w.writeframes(raw)
    return out.getvalue()
