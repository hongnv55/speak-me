"""Máy chủ web: giao diện, proxy realtime tới speech-to-speech, STT, lưu trữ và ôn tập."""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import deque
from contextlib import asynccontextmanager
from urllib.parse import urlparse

import httpx
import websockets
from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import asr, settings, tutor
from .asr import Recognizer
from .db import DB
from .llm import Explainer, Reviewer, healthy
from .memory import Memory
from .metrics import SILENCE_MS, Metrics, folder_mb, llm_info, system, timing_fields

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("speak-me")

# Tên cũ của app là EngImprove: chuyển file dữ liệu cũ sang tên mới, giữ nguyên lịch sử.
if (settings.DATA / "engimprove.db").exists() and not (settings.DATA / "speak-me.db").exists():
    for suffix in ("-wal", "-shm", ""):
        if (settings.DATA / f"engimprove.db{suffix}").exists():
            (settings.DATA / f"engimprove.db{suffix}").rename(settings.DATA / f"speak-me.db{suffix}")
db = DB(settings.DATA / "speak-me.db")
AUDIO = settings.DATA / "audio"
AUDIO.mkdir(parents=True, exist_ok=True)
recognizer = Recognizer()
metrics = Metrics(db)
explainer = Explainer(db, metrics)
memory = Memory(metrics)
reviewer = Reviewer(db)
recent_audio: deque[tuple[str, bytes]] = deque(maxlen=6)


async def _load_asr() -> None:
    try:
        await run_in_threadpool(recognizer.load)
        log.info("Parakeet đã sẵn sàng")
    except Exception as exc:  # noqa: BLE001
        recognizer.error = str(exc)
        log.exception("Không nạp được Parakeet")


@asynccontextmanager
async def lifespan(_: FastAPI):
    tasks = [asyncio.create_task(_load_asr()), asyncio.create_task(explainer.run())]
    app.state.llm = httpx.AsyncClient(base_url=settings.LLM_URL, timeout=httpx.Timeout(300, connect=5))
    yield
    await app.state.llm.aclose()
    for task in [*tasks, reviewer.task]:
        if task:
            task.cancel()
    reviewer.stop_server()


app = FastAPI(title="Speak Me", lifespan=lifespan)


# ---------- STT cho speech-to-speech ----------
@app.post("/v1/audio/transcriptions")
async def transcribe(file: UploadFile = File(...)):
    data, started = await file.read(), time.monotonic()
    try:
        text = await run_in_threadpool(recognizer.transcribe, data)
    except Exception as exc:  # noqa: BLE001
        log.exception("STT lỗi")
        raise HTTPException(500, f"STT lỗi: {exc}") from exc
    if text:
        metrics.heard(tutor.normalize(text), started, (len(data) - 44) / 32000)  # WAV 16 kHz, 16-bit
        if settings.SAVE_AUDIO:
            recent_audio.append((tutor.normalize(text), data))
    return {"text": text}


# ---------- LLM cho speech-to-speech: chuyển tiếp nguyên văn, chỉ đo thời gian ----------
@app.post("/llm/v1/chat/completions")
async def chat(request: Request):
    payload = await request.json()
    if live["count"]:  # bỏ qua lần gọi thử lúc khởi động
        payload["messages"] = memory.build(payload.get("messages") or [])
    payload["id_slot"] = 0  # làn 0 dành riêng cho trò chuyện, làn 1 cho giải thích và tóm tắt
    body = json.dumps(payload).encode()
    record = metrics.chat = {}
    started = time.monotonic()
    upstream = await app.state.llm.send(
        app.state.llm.build_request("POST", "/v1/chat/completions", content=body, headers={"content-type": "application/json"}),
        stream=True)
    kind = upstream.headers.get("content-type", "application/json")
    if upstream.status_code != 200 or "event-stream" not in kind:
        content = await upstream.aread()
        await upstream.aclose()
        return Response(content, upstream.status_code, media_type=kind)

    async def relay():
        try:
            async for line in upstream.aiter_lines():
                if "first_ms" not in record and '"content":"' in line:
                    record["first_ms"] = round((time.monotonic() - started) * 1000)
                if '"timings"' in line and line.startswith("data:"):
                    record.update(timing_fields(json.loads(line[5:]).get("timings")))
                yield line + "\n"
        finally:
            memory.answered(record, explainer.idle)
            await upstream.aclose()  # người học ngắt lời: đóng luôn để llama.cpp ngừng viết

    return StreamingResponse(relay(), media_type=kind)


# ---------- Trạng thái & cấu hình ----------
@app.get("/api/status")
async def status():
    llm_ok, s2s_ok = await asyncio.gather(
        healthy(f"{settings.LLM_URL}/health"), healthy(f"http://127.0.0.1:{settings.S2S_PORT}/v1/pool"))
    parts = {"stt": recognizer.model is not None, "llm": llm_ok, "voice": s2s_ok}
    return {"ready": all(parts.values()), "parts": parts, "error": recognizer.error, "reviewing": reviewer.running}


@app.get("/api/config")
def config():
    return {
        "model": settings.PROFILES[settings.LLM_PROFILE]["label"],
        "reviewModel": settings.PROFILES[settings.REVIEW_PROFILE]["label"],
        "voices": [{"id": k, "label": v} for k, v in settings.VOICES],
        "topics": [{"id": k, "label": v[0]} for k, v in tutor.TOPICS.items()],
        "levels": [{"id": k, "label": v[0]} for k, v in tutor.LEVELS.items()],
        "modes": [{"id": k, "label": v} for k, v in tutor.MODES.items()],
        "errorTypes": tutor.ERROR_TYPES,
    }


@app.get("/api/dashboard")
async def dashboard():
    llm, state = await asyncio.gather(llm_info(), status())
    turns = metrics.rows("turn", 200)
    explains = metrics.rows("explain", 100)
    compacts = metrics.rows("compact", 100)
    models = sorted({t["model"] for t in turns})
    return {
        "parts": state["parts"], "live": bool(live["count"]), "reviewing": reviewer.running,
        "system": system(), "processes": metrics.processes(), "model": metrics.model, "llm": llm,
        "recent": metrics.summary([t for t in turns if t["model"] == metrics.model][-50:]),
        "models": [{"model": m, **metrics.summary([t for t in turns if t["model"] == m][-50:])} for m in models],
        "explain": {"count": len(explains), "ms": metrics.middle(explains, "ms"), "waiting": explainer.queue.qsize()},
        "compact": {"at": settings.LLM_COMPACT_AT, "count": len(compacts), "running": bool(memory.task and not memory.task.done()),
                    "last": compacts[-1] if compacts else None, "notes": memory.summary},
        "turns": turns[-30:],
        "setup": {
            "silence_ms": SILENCE_MS, "vad_threshold": settings.get("VAD_THRESHOLD", "0.6"), "llm_threads": settings.LLM_THREADS,
            "tts_threads": settings.TTS_THREADS, "stt_threads": min(4, settings.physical_cores()),
            "stt_mb": folder_mb(asr.FOLDER), "speed": settings.get("KOKORO_SPEED", "1.0"),
            "accent": "Anh-Anh" if settings.KOKORO_LANG == "b" else "Anh-Mỹ",
        },
    }


@app.delete("/api/dashboard")
def clear_dashboard():
    db.run("DELETE FROM metrics")
    return {"ok": True}


# ---------- Lịch sử & ôn tập ----------
@app.get("/api/sessions")
def sessions():
    return db.all("""SELECT s.*, COUNT(CASE WHEN t.user_text<>'' THEN 1 END) AS said,
        COUNT(CASE WHEN t.kind='error' THEN 1 END) AS errors, COUNT(CASE WHEN t.kind='natural' THEN 1 END) AS naturals
        FROM sessions s LEFT JOIN turns t ON t.session_id=s.id GROUP BY s.id HAVING said>0 ORDER BY s.id DESC LIMIT 200""")


@app.get("/api/sessions/{sid}")
def session_detail(sid: int):
    session = db.one("SELECT * FROM sessions WHERE id=?", sid)
    if not session:
        raise HTTPException(404, "Không có buổi này")
    return {**session, "turns": db.all("SELECT * FROM turns WHERE session_id=? ORDER BY id", sid)}


@app.delete("/api/sessions/{sid}")
def delete_session(sid: int):
    for turn in db.all("SELECT audio FROM turns WHERE session_id=? AND audio IS NOT NULL", sid):
        (AUDIO / turn["audio"]).unlink(missing_ok=True)
    db.run("DELETE FROM sessions WHERE id=?", sid)
    return {"ok": True}


@app.post("/api/sessions/{sid}/review")
async def review(sid: int):
    if not db.one("SELECT id FROM sessions WHERE id=?", sid):
        raise HTTPException(404, "Không có buổi này")
    if live["count"]:
        raise HTTPException(409, "Hãy kết thúc buổi nói trước khi soát lại.")
    if reviewer.running:
        raise HTTPException(409, "Đang soát một buổi khác.")
    reviewer.start(sid)
    return {"ok": True}


@app.get("/api/mistakes")
def mistakes():
    return db.all("SELECT * FROM turns WHERE kind IS NOT NULL ORDER BY mastered, id DESC LIMIT 500")


@app.post("/api/turns/{tid}/mastered/{value}")
def mastered(tid: int, value: int):
    turn = db.update_turn(tid, mastered=1 if value else 0)
    if not turn:
        raise HTTPException(404)
    return turn


@app.get("/api/audio/{name}")
def audio(name: str):
    path = AUDIO / name
    if path.parent != AUDIO or path.suffix != ".wav" or not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type="audio/wav")


# ---------- Hội thoại realtime ----------
live = {"count": 0}


class Conversation:
    """Đứng giữa trình duyệt và speech-to-speech: chuyển tiếp sự kiện, ghi lại lượt nói và câu sửa."""

    def __init__(self, browser: WebSocket, upstream, session_id: int):
        self.browser, self.upstream, self.session_id = browser, upstream, session_id
        self.turn_id: int | None = None
        self.timing: dict | None = None  # lượt đang được đo
        self._send_lock = asyncio.Lock()
        self.quiet = asyncio.Event()  # bật khi không có câu trả lời nào đang chạy
        self.quiet.set()

    @staticmethod
    def audio_seconds(raw: str) -> float:
        start = raw.find('"delta":"') + 9
        return (raw.find('"', start) - start) * 0.75 / 48000  # base64 của PCM 24 kHz, 16-bit

    async def to_browser(self, event: dict | str) -> None:
        async with self._send_lock:
            await self.browser.send_text(event if isinstance(event, str) else json.dumps(event, ensure_ascii=False))

    async def notify(self, turn: dict | None) -> None:
        if turn:
            try:
                await self.to_browser({"type": "tutor.turn", "turn": turn})
            except (RuntimeError, WebSocketDisconnect):
                pass  # người dùng đã đóng trang; kết quả vẫn nằm trong DB

    async def interrupt(self) -> None:
        if not self.quiet.is_set():
            await self.upstream.send(json.dumps({"type": "response.cancel"}))
            try:
                await asyncio.wait_for(self.quiet.wait(), 5)
            except asyncio.TimeoutError:
                log.warning("Câu trả lời cũ chưa dừng hẳn")

    async def say(self, text: str) -> None:
        await self.upstream.send(json.dumps({"type": "conversation.item.create", "item": {
            "type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]}}))
        await self.upstream.send(json.dumps({"type": "response.create"}))

    async def user_said(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        self.turn_id = db.add_turn(self.session_id, text)
        key = tutor.normalize(text)
        self.timing = metrics.new_turn(self.turn_id, key)
        for heard, wav in reversed(recent_audio):
            if heard == key:
                name = f"{self.turn_id}.wav"
                await run_in_threadpool((AUDIO / name).write_bytes, wav)
                db.update_turn(self.turn_id, audio=name)
                break
        await self.notify(db.one("SELECT * FROM turns WHERE id=?", self.turn_id))

    async def assistant_said(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        if self.turn_id is None:  # lời chào mở đầu
            self.turn_id = db.add_turn(self.session_id, "")
        turn = db.one("SELECT * FROM turns WHERE id=?", self.turn_id)
        parsed = tutor.parse_reply(text, turn["user_text"])
        if not turn["user_text"]:
            parsed = {"kind": None, "better": None, "reply": text}
        turn = db.update_turn(self.turn_id, assistant_text=text, explain_status="pending" if parsed["kind"] else "none", **parsed)
        self.turn_id = None
        await self.notify(turn)
        if turn["kind"]:
            explainer.add(turn, self.notify)

    async def from_browser(self) -> None:
        while True:
            raw = await self.browser.receive_text()
            if raw.startswith('{"type":"tutor.text"'):
                text = str(json.loads(raw).get("text", ""))[:500].strip()
                if text:
                    await self.interrupt()
                    explainer.set_busy(True)
                    await self.user_said(text)
                    await self.say(text)
                continue
            await self.upstream.send(raw)

    async def from_upstream(self) -> None:
        async for raw in self.upstream:
            # Gói âm thanh chiếm đa số: chuyển thẳng, không cần giải mã.
            if '"response.output_audio.delta"' in raw[-200:] or '"response.output_audio.delta"' in raw[:200]:
                if self.timing:
                    self.timing.setdefault("audio_at", time.monotonic())
                    self.timing["audio_s"] = self.timing.get("audio_s", 0) + self.audio_seconds(raw)
                await self.to_browser(raw)
                continue
            event = json.loads(raw)
            kind = event.get("type")
            if kind == "response.created":
                self.quiet.clear()
                explainer.set_busy(True)
            elif kind == "response.output_audio_transcript.delta" and self.timing:
                self.timing.setdefault("text_at", time.monotonic())
            elif kind == "input_audio_buffer.speech_started":
                explainer.set_busy(True)
            elif kind == "conversation.item.input_audio_transcription.completed":
                if not (event.get("transcript") or "").strip():
                    explainer.set_busy(False)
                await self.user_said(event.get("transcript") or "")
            await self.to_browser(raw)
            if kind == "response.output_audio_transcript.done":
                await self.assistant_said(event.get("transcript") or "")
            elif kind == "response.done":
                self.quiet.set()
                if self.timing:
                    metrics.finish_turn(self.timing, (event.get("response") or {}).get("status", ""))
                    self.timing = None
                # Bị ngắt vì người học đang nói thì CPU vẫn bận.
                if (event.get("response") or {}).get("status") != "cancelled":
                    explainer.set_busy(False)
            elif kind == "error":
                explainer.set_busy(False)


def session_update(topic: str, level: str, mode: str, voice: str) -> dict:
    pcm = {"type": "audio/pcm", "rate": 24000}
    return {"type": "session.update", "session": {
        "type": "realtime",
        "instructions": tutor.build_prompt(topic, level, mode),
        "audio": {"input": {"format": pcm}, "output": {"format": pcm, "voice": voice}},
    }}


async def connect_voice():
    """Buổi trước có thể còn đang đọc nốt câu cuối nên chỗ chưa trống ngay; thử lại trong 40 giây."""
    deadline = time.monotonic() + 40
    while True:
        upstream = await websockets.connect(settings.S2S_WS, max_size=None, open_timeout=10, ping_timeout=None)
        first = json.loads(await asyncio.wait_for(upstream.recv(), 15))
        if first.get("type") != "error":
            return upstream
        await upstream.close()
        if time.monotonic() > deadline:
            raise OSError("bộ xử lý giọng nói vẫn bận")
        await asyncio.sleep(1)


@app.websocket("/ws/talk")
async def talk(ws: WebSocket, topic: str = "free", level: str = "normal", mode: str = "all", voice: str = ""):
    # Chặn trang web lạ mở kết nối vào máy chủ chạy trên máy này.
    origin = ws.headers.get("origin")
    if origin and urlparse(origin).netloc != ws.headers.get("host"):
        await ws.close(code=1008)
        return
    await ws.accept()
    topic = topic if topic in tutor.TOPICS else "free"
    level = level if level in tutor.LEVELS else "normal"
    mode = mode if mode in tutor.MODES else "all"
    voices = [v for v, _ in settings.VOICES]
    voice = voice if voice in voices else voices[0]
    if reviewer.running:
        await ws.send_json({"type": "tutor.fatal", "message": "Đang soát lại một buổi. Đợi xong rồi hãy nói tiếp để máy không bị quá tải."})
        await ws.close()
        return
    if live["count"]:
        await ws.send_json({"type": "tutor.fatal", "message": "Đang có một buổi nói khác mở ở tab khác. Hãy đóng tab đó trước."})
        await ws.close()
        return
    sid = None
    live["count"] += 1
    try:
        async with await connect_voice() as upstream:
            sid = db.run("INSERT INTO sessions(started, topic, level, mode, model) VALUES(?,?,?,?,?)",
                         time.time(), topic, level, mode, settings.PROFILES[settings.LLM_PROFILE]["label"])
            memory.reset()
            conv = Conversation(ws, upstream, sid)
            await conv.to_browser({"type": "tutor.session", "id": sid})
            await upstream.send(json.dumps(session_update(topic, level, mode, voice)))
            explainer.set_busy(True)
            await conv.say(tutor.GREETING)
            pumps = [asyncio.create_task(conv.from_browser()), asyncio.create_task(conv.from_upstream())]
            done, pending = await asyncio.wait(pumps, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            for task in done:
                if (exc := task.exception()) and not isinstance(exc, (WebSocketDisconnect, websockets.ConnectionClosed)):
                    raise exc
            if pumps[1] in done:
                await conv.to_browser({"type": "tutor.fatal", "message": "Bộ xử lý giọng nói đã dừng. Chạy lại start.sh."})
    except (OSError, asyncio.TimeoutError, websockets.WebSocketException) as exc:
        log.warning("Không nối được speech-to-speech: %s", exc)
        await ws.send_json({"type": "tutor.fatal", "message": "Chưa nối được bộ xử lý giọng nói. Đợi vài giây rồi thử lại."})
    finally:
        live["count"] -= 1
        memory.reset()
        explainer.set_busy(False)
        if sid:
            db.run("UPDATE sessions SET ended=? WHERE id=?", time.time(), sid)
        try:
            await ws.close()
        except (RuntimeError, WebSocketDisconnect):
            pass


app.mount("/", StaticFiles(directory=settings.ROOT / "frontend/dist", html=True, check_dir=False), name="web")
