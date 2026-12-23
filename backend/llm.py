"""Gọi llama-server: giải thích tiếng Việt lúc rảnh, và soát lại cả buổi bằng model riêng."""
from __future__ import annotations

import asyncio
import json
import logging
import subprocess
import sys
import time
from pathlib import Path

import httpx

from . import settings, tutor
from .metrics import timing_fields

log = logging.getLogger("engimprove.llm")


async def chat_json(url: str, messages: list[dict], schema: dict, *, max_tokens: int, slot: int | None = None,
                    timeout: float = 180, on_timing=None) -> dict:
    body = {
        "model": "tutor",
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.2,
        "stream": True,  # stream để hủy được giữa chừng khi người học bắt đầu nói
        "response_format": {"type": "json_schema", "json_schema": {"name": "result", "schema": schema, "strict": True}},
        "chat_template_kwargs": {"enable_thinking": False},
    }
    if slot is not None:
        body["id_slot"] = slot
    parts: list[str] = []
    async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=5)) as client:
        async with client.stream("POST", f"{url}/v1/chat/completions", json=body) as res:
            if res.status_code != 200:
                raise RuntimeError(f"LLM trả lỗi {res.status_code}: {(await res.aread())[:300]!r}")
            async for line in res.aiter_lines():
                if not line.startswith("data:") or line.strip() == "data: [DONE]":
                    continue
                chunk = json.loads(line[5:])
                if chunk.get("error"):
                    raise RuntimeError(str(chunk["error"])[:300])
                if on_timing and chunk.get("timings"):
                    on_timing(timing_fields(chunk["timings"]))
                for choice in chunk.get("choices") or []:
                    parts.append((choice.get("delta") or {}).get("content") or "")
    text = "".join(parts)
    start = text.find("{")
    if start < 0:
        raise ValueError("LLM không trả về JSON")
    return json.loads(text[start:], strict=False)


async def think(url: str, messages: list[dict], max_tokens: int) -> str:
    """Cho model suy nghĩ tự do, chặn cứng bằng max_tokens, trả về phần ghi chú."""
    async with httpx.AsyncClient(timeout=httpx.Timeout(600, connect=5)) as client:
        res = await client.post(f"{url}/v1/chat/completions", json={
            "model": "tutor", "messages": messages, "max_tokens": max_tokens, "temperature": 0.3,
            "chat_template_kwargs": {"enable_thinking": True}})
        res.raise_for_status()
        message = res.json()["choices"][0]["message"]
    return f"{message.get('reasoning_content') or ''}\n{message.get('content') or ''}".strip()


class Explainer:
    """Hàng đợi giải thích. Nhường CPU cho hội thoại: dừng khi người học nói, chạy tiếp khi rảnh."""

    def __init__(self, db, metrics):
        self.db = db
        self.metrics = metrics
        self.queue: asyncio.Queue = asyncio.Queue()
        self.idle = asyncio.Event()
        self.idle.set()
        self._current: asyncio.Task | None = None

    def set_busy(self, busy: bool) -> None:
        if busy:
            self.idle.clear()
            if self._current and not self._current.done():
                self._current.cancel()
        else:
            self.idle.set()

    def add(self, turn: dict, notify) -> None:
        self.queue.put_nowait((turn, notify, 0))

    async def _explain(self, turn: dict) -> dict:
        started, timing = time.monotonic(), {}
        result = await chat_json(
            settings.LLM_URL, tutor.explain_messages(turn["user_text"], turn["better"], turn["kind"]),
            tutor.EXPLAIN_SCHEMA, max_tokens=420, slot=1, on_timing=timing.update,
        )
        self.metrics.save("explain", {"ms": round((time.monotonic() - started) * 1000), **timing}, turn["id"])
        return result

    async def run(self) -> None:
        while True:
            turn, notify, tries = await self.queue.get()
            await self.idle.wait()
            self._current = asyncio.create_task(self._explain(turn))
            try:
                result = await self._current
                fields = {"explain": result["items"], "explain_status": "done"}
            except asyncio.CancelledError:
                if asyncio.current_task().cancelling():
                    raise
                self.queue.put_nowait((turn, notify, tries))  # bị ngắt vì người học nói: làm lại sau
                continue
            except Exception as exc:  # noqa: BLE001
                log.warning("Giải thích lỗi (lần %d): %s", tries + 1, exc)
                if tries < 1:
                    self.queue.put_nowait((turn, notify, tries + 1))
                    continue
                fields = {"explain_status": "error"}
            await notify(self.db.update_turn(turn["id"], **fields))


def find_gguf(profile: str) -> Path | None:
    """Tìm trong models/<profile>/, hoặc file .gguf người dùng tự thả thẳng vào models/."""
    key = settings.PROFILES[profile]["file"].lower()
    found = [*(settings.MODELS / profile).glob("**/*.gguf"),
             *(p for p in settings.MODELS.glob("*.gguf") if profile in p.name.lower())]
    files = [p for p in found if key in p.name.lower() and "mmproj" not in p.name.lower()]
    return sorted(files)[0] if files else None


def llama_command(model: Path, port: int, *, slots: int, ctx: int, thinking: bool) -> list[str]:
    cmd = [
        str(settings.RUNTIME / "llama" / "llama-server"), "-m", str(model), "--alias", "tutor",
        "--host", "127.0.0.1", "--port", str(port), "-c", str(ctx * slots), "-np", str(slots),
        "-t", str(settings.LLM_THREADS), "--temp", "0.3", "-n", "160",
        "--reasoning", "on" if thinking else "off",
    ]
    return cmd


def available_gb() -> float:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable"):
            return int(line.split()[1]) / 1024 / 1024
    return 99.0


class Reviewer:
    """Bật model soát lỗi khi cần, chấm từng câu rồi tắt để trả RAM."""

    def __init__(self, db):
        self.db = db
        self.task: asyncio.Task | None = None
        self.proc: subprocess.Popen | None = None

    @property
    def running(self) -> bool:
        return bool(self.task and not self.task.done())

    def start(self, session_id: int) -> None:
        self.db.run("UPDATE sessions SET review_status='running', review_note='Đang chuẩn bị' WHERE id=?", session_id)
        self.task = asyncio.create_task(self._guard(session_id))

    def _note(self, session_id: int, note: str) -> None:
        self.db.run("UPDATE sessions SET review_note=? WHERE id=?", note, session_id)

    async def _guard(self, session_id: int) -> None:
        try:
            await self._review(session_id)
            self.db.run("UPDATE sessions SET review_status='done', review_note='' WHERE id=?", session_id)
        except asyncio.CancelledError:
            self.db.run("UPDATE sessions SET review_status='none', review_note='' WHERE id=?", session_id)
            raise
        except Exception as exc:  # noqa: BLE001
            log.exception("Soát lại lỗi")
            self.db.run("UPDATE sessions SET review_status='error', review_note=? WHERE id=?", str(exc)[:300], session_id)
        finally:
            self.stop_server()

    async def _ensure_model(self, session_id: int) -> Path:
        profile = settings.REVIEW_PROFILE
        model = find_gguf(profile)
        if model:
            return model
        self._note(session_id, f"Đang tải {settings.PROFILES[profile]['label']} lần đầu (khoảng 3 GB)")
        proc = await asyncio.create_subprocess_exec(
            sys.executable, str(settings.ROOT / "scripts/fetch_models.py"), "--llm", profile, cwd=settings.ROOT)
        try:
            code = await proc.wait()
        except asyncio.CancelledError:
            proc.terminate()
            raise
        model = find_gguf(profile)
        if code or not model:
            raise RuntimeError("Tải model soát lỗi thất bại. Kiểm tra mạng rồi bấm lại.")
        return model

    async def _review(self, session_id: int) -> None:
        turns = [t for t in self.db.all("SELECT * FROM turns WHERE session_id=? ORDER BY id", session_id)]
        todo = [(i, t) for i, t in enumerate(turns) if t["user_text"]]
        if not todo:
            raise RuntimeError("Buổi này chưa có câu nào của bạn.")
        model = await self._ensure_model(session_id)
        need = model.stat().st_size / 1024**3 + 1.0
        if available_gb() < need:
            raise RuntimeError(f"Cần khoảng {need:.1f} GB RAM trống, hiện còn {available_gb():.1f} GB. Hãy đóng bớt ứng dụng rồi bấm lại.")
        self._note(session_id, "Đang nạp model")
        logfile = open(settings.RUNTIME / "logs" / "review.log", "w")
        self.proc = subprocess.Popen(llama_command(model, settings.REVIEW_PORT, slots=1, ctx=4096, thinking=True),
                                     stdout=logfile, stderr=subprocess.STDOUT)
        url = f"http://127.0.0.1:{settings.REVIEW_PORT}"
        await wait_healthy(url, self.proc, 180)
        failed = 0
        for n, (i, turn) in enumerate(todo, 1):
            self._note(session_id, f"Đang soát câu {n}/{len(todo)}")
            previous = turns[i - 1]["reply"] if i else ""
            try:
                messages = tutor.review_messages(turn["user_text"], previous)
                budget = settings.get_int("REVIEW_THINK_TOKENS", 256)
                if budget > 0:
                    notes = await think(url, messages, budget)
                    messages[-1]["content"] += f"\n\nYour own notes so far (may be cut off):\n{notes}\n\nNow give the final JSON."
                result = await chat_json(url, messages, tutor.REVIEW_SCHEMA, max_tokens=700, timeout=600)
            except (ValueError, httpx.HTTPError) as exc:
                log.warning("Không soát được câu %s: %s", turn["id"], exc)
                failed += 1
                continue
            if result["verdict"] != "ok" and tutor.normalize(result["better"]) == tutor.normalize(turn["user_text"]):
                result = {"verdict": "ok", "better": turn["user_text"], "items": []}
            self.db.update_turn(turn["id"], review=result)
        if failed == len(todo):
            raise RuntimeError("Model không trả về kết quả hợp lệ. Xem logs/review.log.")

    def stop_server(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None


async def healthy(url: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=2) as client:
            return (await client.get(url)).status_code == 200
    except httpx.HTTPError:
        return False


async def wait_healthy(url: str, proc: subprocess.Popen, seconds: int) -> None:
    for _ in range(seconds * 2):
        if proc.poll() is not None:
            raise RuntimeError("Model soát lỗi không khởi động được. Xem logs/review.log.")
        if await healthy(f"{url}/health"):
            return
        await asyncio.sleep(0.5)
    raise RuntimeError("Nạp model soát lỗi quá lâu.")
