"""Đo từng khâu của mỗi lượt nói và tình trạng các tiến trình, phục vụ mục Dashboard."""
from __future__ import annotations

import json
import os
import statistics
import time
from collections import deque
from pathlib import Path

import httpx

from . import settings

_TICK = os.sysconf("SC_CLK_TCK")
_PAGE = os.sysconf("SC_PAGE_SIZE")
SILENCE_MS = settings.get_int("END_SILENCE_MS", 600)


def timing_fields(timings: dict | None) -> dict:
    """Rút gọn phần `timings` mà llama.cpp gửi kèm gói cuối."""
    if not timings:
        return {}
    return {
        "prompt_tokens": timings.get("prompt_n", 0) + timings.get("cache_n", 0),
        "cached_tokens": timings.get("cache_n", 0),
        "prompt_ms": round(timings.get("prompt_ms", 0)),
        "out_tokens": timings.get("predicted_n", 0),
        "tps": round(timings.get("predicted_per_second", 0), 1),
    }


class Metrics:
    def __init__(self, db):
        self.db = db
        self.model = settings.PROFILES[settings.LLM_PROFILE]["label"]
        self.stt: deque[dict] = deque(maxlen=8)
        self.chat: dict = {}  # lần gọi LLM hội thoại gần nhất
        self._cpu: dict[int, tuple[float, float]] = {}
        db.run("CREATE TABLE IF NOT EXISTS metrics(id INTEGER PRIMARY KEY, created REAL, kind TEXT, turn_id INTEGER, model TEXT, data TEXT)")

    # ---- ghi ----
    def save(self, kind: str, data: dict, turn_id: int | None = None, model: str | None = None) -> None:
        self.db.run("INSERT INTO metrics(created, kind, turn_id, model, data) VALUES(?,?,?,?,?)",
                    time.time(), kind, turn_id, model or self.model, json.dumps(data))

    def heard(self, key: str, started: float, audio_s: float) -> None:
        self.stt.append({"key": key, "at": started, "ms": round((time.monotonic() - started) * 1000), "audio_s": round(audio_s, 1)})

    def new_turn(self, turn_id: int, key: str) -> dict:
        match = next((s for s in reversed(self.stt) if s["key"] == key), None)
        if match:
            return {"turn_id": turn_id, "at": match["at"], "stt_ms": match["ms"], "speech_s": match["audio_s"], "silence_ms": SILENCE_MS}
        return {"turn_id": turn_id, "at": time.monotonic(), "stt_ms": 0, "speech_s": 0, "silence_ms": 0, "typed": True}

    def finish_turn(self, turn: dict, status: str) -> None:
        if "audio_at" not in turn or "text_at" not in turn:
            return  # bị ngắt trước khi Alex cất tiếng: không có gì để đo
        spoken = turn["silence_ms"] + (turn["audio_at"] - turn["at"]) * 1000
        think = max(0, (turn["text_at"] - turn["at"]) * 1000 - turn["stt_ms"])
        self.save("turn", {
            "speech_s": turn["speech_s"], "typed": turn.get("typed", False), "interrupted": status == "cancelled",
            "silence_ms": turn["silence_ms"], "stt_ms": turn["stt_ms"], "think_ms": round(think),
            "voice_ms": round((turn["audio_at"] - turn["text_at"]) * 1000), "wait_ms": round(spoken),
            "reply_s": round(turn.get("audio_s", 0), 1), **self.chat,
        }, turn["turn_id"])

    # ---- đọc ----
    def rows(self, kind: str, limit: int) -> list[dict]:
        rows = self.db.all("SELECT * FROM metrics WHERE kind=? ORDER BY id DESC LIMIT ?", kind, limit)
        return [{"id": r["id"], "created": r["created"], "model": r["model"], **json.loads(r["data"])} for r in rows][::-1]

    @staticmethod
    def middle(rows: list[dict], key: str) -> float | None:
        values = [r[key] for r in rows if r.get(key)]
        return round(statistics.median(values), 1) if values else None

    def summary(self, rows: list[dict]) -> dict:
        waits = sorted(r["wait_ms"] for r in rows)
        speech = [r for r in rows if r.get("speech_s") and r.get("stt_ms")]
        return {
            "turns": len(rows),
            "wait_ms": self.middle(rows, "wait_ms"),
            "wait_slow_ms": waits[min(len(waits) - 1, int(len(waits) * 0.9))] if waits else None,
            **{k: self.middle(rows, k) for k in ("stt_ms", "think_ms", "voice_ms", "prompt_ms", "tps", "speech_s", "reply_s", "out_tokens", "prompt_tokens")},
            "stt_speed": round(statistics.median(r["speech_s"] * 1000 / r["stt_ms"] for r in speech), 1) if speech else None,
            "cache_pct": round(100 * sum(r.get("cached_tokens", 0) for r in rows) / total) if (total := sum(r.get("prompt_tokens", 0) for r in rows)) else None,
            "interrupted": sum(bool(r.get("interrupted")) for r in rows),
        }

    def processes(self) -> dict[str, dict]:
        found = {"app": os.getpid()}
        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit():
                continue
            try:
                cmd = (entry / "cmdline").read_bytes().split(b"\0")
            except OSError:
                continue
            words = [c.decode(errors="replace") for c in cmd]
            if "backend.voice_server" in words:
                found["voice"] = int(entry.name)
            elif words[0].endswith("llama-server") and "--port" in words:
                port = words[words.index("--port") + 1]
                if port in (str(settings.LLM_PORT), str(settings.REVIEW_PORT)):
                    found["llm" if port == str(settings.LLM_PORT) else "review"] = int(entry.name)
        out, seen = {}, {}
        for name, pid in found.items():
            try:
                stat = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
                ram = int(Path(f"/proc/{pid}/statm").read_text().split()[1]) * _PAGE
            except (OSError, IndexError):
                continue
            now, used = time.monotonic(), (int(stat[11]) + int(stat[12])) / _TICK
            before = self._cpu.get(pid)
            seen[pid] = (now, used)
            cores = (used - before[1]) / (now - before[0]) if before and now - before[0] > 0.2 else None
            out[name] = {"ram_mb": round(ram / 1048576), "cores": round(cores, 1) if cores is not None else None}
        self._cpu = seen
        return out


def system() -> dict:
    mem = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, _, value = line.partition(":")
        mem[key] = int(value.split()[0]) if value.split() else 0
    cpu = next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                if line.startswith("model name")), "")
    swap = mem.get("SwapTotal", 0) - mem.get("SwapFree", 0)
    return {"cpu": cpu, "threads": os.cpu_count(), "load": round(os.getloadavg()[0], 1),
            "ram_total_mb": mem["MemTotal"] // 1024, "ram_free_mb": mem["MemAvailable"] // 1024, "swap_mb": swap // 1024}


async def llm_info() -> dict | None:
    """Thông tin model đang nạp, hỏi thẳng llama-server."""
    try:
        async with httpx.AsyncClient(timeout=1.5) as client:
            props = (await client.get(f"{settings.LLM_URL}/props")).json()
            slots = (await client.get(f"{settings.LLM_URL}/slots")).json()
    except (httpx.HTTPError, ValueError):
        return None
    path = Path(props.get("model_path", ""))
    slots = slots if isinstance(slots, list) else []
    return {
        "file": path.name, "size_mb": round(path.stat().st_size / 1e6) if path.is_file() else None,
        "quant": props.get("model_ftype"), "build": props.get("build_info"),
        "ctx": max((s.get("n_ctx", 0) for s in slots), default=None),
        "ctx_used": max((s.get("n_prompt_tokens", 0) for s in slots), default=None),
        "busy": any(s.get("is_processing") for s in slots),
    }


def folder_mb(path: Path) -> int | None:
    return round(sum(f.stat().st_size for f in path.glob("*.onnx")) / 1e6) if path.is_dir() else None
