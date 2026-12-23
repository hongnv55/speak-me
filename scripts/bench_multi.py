"""Giả lập nhiều người cùng trò chuyện: Parakeet nghe, LLM trả lời, một Kokoro dùng chung đọc. Tắt app trước khi chạy.
   bash start.sh bench 1 5 6        (số người; BENCH_CTX=6000 là ngữ cảnh mỗi người)"""
from __future__ import annotations

import asyncio
import io
import json
import os
import random
import re
import signal
import statistics
import subprocess
import sys
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import httpx  # noqa: E402
import numpy as np  # noqa: E402

from backend import settings, tutor  # noqa: E402
from backend.llm import available_gb, find_gguf, llama_command, wait_healthy  # noqa: E402

USERS = [int(a) for a in sys.argv[1:] if a.isdigit()] or [1, 5, 6]
CTX = settings.get_int("BENCH_CTX", 6000)
SECONDS = settings.get_int("BENCH_SECONDS", 90)
URL = os.environ.get("BENCH_LLM_URL") or f"http://127.0.0.1:{settings.LLM_PORT}"
SILENCE = settings.get_int("END_SILENCE_MS", 600) / 1000
SAID = [
    "Yesterday I go to the office very late because the traffic is crowded.", "My sister she don't like coffee, but I like it so much.",
    "I am working at this company since two thousand twenty.", "I have a plan to visit my hometown in this weekend with my family.",
    "Can you explain me how to order food in a restaurant?", "I enjoy to swim, but the pool near my house is too expensive.",
    "Last month we discussed about the new project with our customer.", "I need an advice about how to speak English more natural.",
]
END = re.compile(r'[.!?]["”]?(?:\s|$)')


class Speech:
    """Một Parakeet và một Kokoro dùng chung, mỗi model xử lý từng câu một."""

    def __init__(self):
        import torch
        from kokoro import KPipeline

        from backend.asr import Recognizer
        torch.set_num_threads(settings.TTS_THREADS)
        self.voice = settings.VOICES[0][0]
        self.pipe = KPipeline(lang_code=settings.KOKORO_LANG, repo_id="hexgrad/Kokoro-82M", device="cpu")
        self.asr = Recognizer()
        self.asr.load()
        self.tts_pool, self.asr_pool = ThreadPoolExecutor(1), ThreadPoolExecutor(1)
        self.busy = self.audio = 0.0

    def _speak(self, text: str) -> np.ndarray:
        start = time.monotonic()
        audio = np.concatenate([np.asarray(a) for _, _, a in self.pipe(text, voice=self.voice)] or [np.zeros(2400, np.float32)])
        self.busy += time.monotonic() - start
        self.audio += len(audio) / 24000
        return audio

    async def speak(self, text: str) -> float:
        return len(await asyncio.get_running_loop().run_in_executor(self.tts_pool, self._speak, text)) / 24000

    async def hear(self, wav: bytes) -> str:
        return await asyncio.get_running_loop().run_in_executor(self.asr_pool, self.asr.transcribe, wav)

    def wav(self, text: str) -> tuple[bytes, float]:
        audio = self._speak(text)
        out = io.BytesIO()
        with wave.open(out, "wb") as f:
            f.setnchannels(1), f.setsampwidth(2), f.setframerate(24000)
            f.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
        return out.getvalue(), len(audio) / 24000


class User:
    def __init__(self, n: int, speech: Speech, clips: list, client: httpx.AsyncClient, results: list):
        self.speech, self.clips, self.client, self.results = speech, clips, client, results
        self.topic = list(tutor.TOPICS)[n % len(tutor.TOPICS)]
        self.history = [{"role": "system", "content": tutor.build_prompt(self.topic)}]
        self.n = n

    async def reply(self, on_sentence) -> dict:
        body = {"model": "tutor", "stream": True, "messages": self.history, "max_tokens": 160,
                "chat_template_kwargs": {"enable_thinking": False}}
        text, sent, timings = "", 0, {}
        async with self.client.stream("POST", f"{URL}/v1/chat/completions", json=body) as res:
            res.raise_for_status()
            async for line in res.aiter_lines():
                if not line.startswith("data:") or "[DONE]" in line:
                    continue
                chunk = json.loads(line[5:])
                timings = chunk.get("timings") or timings
                for choice in chunk.get("choices") or []:
                    text += (choice.get("delta") or {}).get("content") or ""
                while match := END.search(text, sent):
                    if match.end() == len(text) and not text[-1].isspace():
                        break
                    on_sentence(text[sent:match.end()].strip())
                    sent = match.end()
        if text[sent:].strip():
            on_sentence(text[sent:].strip())
        self.history.append({"role": "assistant", "content": text})
        return timings

    async def warm(self) -> None:
        self.history.append({"role": "user", "content": tutor.GREETING})
        await self.reply(lambda _: None)

    async def turn(self) -> float:
        """Một lượt từ lúc VAD chốt câu. Trả về số giây âm thanh Alex nói."""
        clip = random.choice(self.clips)
        start = time.monotonic()
        heard = await self.speech.hear(clip[0])
        self.history.append({"role": "user", "content": heard or "Hello."})
        t_stt = time.monotonic()
        jobs: list[asyncio.Task] = []
        first: dict[str, float] = {}

        async def say(sentence: str, is_first: bool) -> float:
            seconds = await self.speech.speak(sentence)
            if is_first:
                first["audio"] = time.monotonic()
            return seconds

        def on_sentence(sentence: str) -> None:
            first.setdefault("text", time.monotonic())
            jobs.append(asyncio.create_task(say(sentence, not jobs)))

        timings = await self.reply(on_sentence)
        seconds = sum(await asyncio.gather(*jobs))
        if "audio" in first:
            self.results.append({
                "wait": SILENCE + first["audio"] - start, "stt": t_stt - start, "llm": first["text"] - t_stt,
                "tts": first["audio"] - first["text"], "tps": timings.get("predicted_per_second") or 0,
                "prompt": (timings.get("prompt_n") or 0) + (timings.get("cache_n") or 0),
            })
        return seconds

    async def chat(self, until: float) -> None:
        """Nhịp thật: nói, chờ Alex, nghe hết lời, nghĩ vài giây."""
        await asyncio.sleep(random.uniform(0, 8))
        while time.monotonic() < until:
            await asyncio.sleep(random.choice(self.clips)[1] + SILENCE)
            began = time.monotonic()
            seconds = await self.turn()
            left = seconds - max(0, time.monotonic() - began - (self.results[-1]["wait"] if self.results else 0))
            await asyncio.sleep(max(0, left) + random.uniform(2, 5))


def show(name: str, n: int, rows: list[dict], low_ram: float) -> None:
    if not rows:
        print(f"{n:>5}  {name:<14} không có lượt nào hoàn thành")
        return
    mid = lambda k: statistics.median(r[k] for r in rows)  # noqa: E731
    waits = sorted(r["wait"] for r in rows)
    slow = waits[min(len(waits) - 1, int(len(waits) * 0.9))]
    print(f"{n:>5}  {name:<14}{len(rows):>5}{mid('wait'):>8.1f}{slow:>8.1f}{mid('stt'):>8.2f}{mid('llm'):>8.2f}{mid('tts'):>8.2f}"
          f"{mid('tps'):>9.1f}{mid('prompt'):>8.0f}{low_ram:>9.1f}", flush=True)


async def scenario(n: int, speech: Speech, clips: list, client: httpx.AsyncClient) -> None:
    rows: list[dict] = []
    users = [User(i, speech, clips, client, rows) for i in range(n)]
    for user in users:
        await user.warm()
    low = [available_gb()]

    async def watch():
        while True:
            low[0] = min(low[0], available_gb())
            await asyncio.sleep(1)

    watcher = asyncio.create_task(watch())
    for _ in range(3):
        await asyncio.gather(*(u.turn() for u in users))
    show("nói trùng lúc", n, rows, low[0])
    rows.clear()
    speech.busy = speech.audio = 0
    until = time.monotonic() + SECONDS
    await asyncio.gather(*(u.chat(until) for u in users))
    show("trò chuyện", n, rows, low[0])
    if speech.audio:
        print(f"       Kokoro: {speech.busy / speech.audio:.2f}s xử lý cho 1s âm thanh, bận {100 * speech.busy / SECONDS:.0f}% thời gian", flush=True)
    watcher.cancel()


async def main() -> None:
    random.seed(7)
    slots = max(USERS)
    model = find_gguf(settings.LLM_PROFILE)
    if not model:
        raise SystemExit("Chưa có file model. Chạy bash start.sh trước.")
    print(f"Model: {model.name} | {slots} làn x {CTX} token | LLM {settings.LLM_THREADS} luồng, Kokoro {settings.TTS_THREADS} luồng")
    print("Đang nạp Parakeet và Kokoro...", flush=True)
    speech = Speech()
    clips = [speech.wav(text) for text in SAID]
    proc = None
    if "BENCH_LLM_URL" not in os.environ:
        log = open(settings.RUNTIME / "logs" / "bench.log", "w")
        proc = subprocess.Popen(llama_command(model, settings.LLM_PORT, slots=slots, ctx=CTX, thinking=False), stdout=log, stderr=log)
    try:
        if proc:
            await wait_healthy(URL, proc, 240)
        print(f"\n{'Người':>5}  {'Kiểu':<14}{'Lượt':>5}{'Chờ':>8}{'Chậm':>8}{'Nghe':>8}{'Nghĩ':>8}{'Đọc':>8}{'Tok/s':>9}{'Prompt':>8}{'RAM trống':>10}")
        async with httpx.AsyncClient(timeout=300, limits=httpx.Limits(max_connections=64)) as client:
            for n in USERS:
                await scenario(n, speech, clips, client)
    finally:
        if proc:
            proc.terminate()
            proc.wait()
    print("\nChờ = từ lúc ngừng nói đến lúc Alex cất tiếng (giây, số giữa). Chậm = 9/10 lượt nhanh hơn mức này.")
    print("Nghe, Nghĩ, Đọc = từng khâu cho câu đầu, tính cả lúc xếp hàng. Tok/s = tốc độ viết cho mỗi người.")
    print("Chờ dưới 3 giây: thoải mái. 3-5 giây: tạm được. Trên 5 giây: quá tải. Chưa tính phần viết giải thích tiếng Việt.")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))  # vẫn tắt llama-server khi bị dừng ngang
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nĐã dừng.")
