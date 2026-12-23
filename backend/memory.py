"""Trí nhớ của cuộc trò chuyện: theo dõi ngữ cảnh và tự tóm tắt các lượt cũ khi gần đầy.

speech-to-speech luôn gửi toàn bộ lịch sử. Ở đây thay `skip` lượt đầu bằng một đoạn tóm tắt gắn vào cuối system prompt.
"""
from __future__ import annotations

import asyncio
import logging
import time

import httpx

from . import settings

log = logging.getLogger("engimprove.memory")

KEEP = 8  # số lượt gần nhất luôn giữ nguyên văn
CHUNK = 10  # mỗi lần đưa cho LLM tóm tắt bấy nhiêu lượt, để không chiếm CPU quá lâu
RESERVE = 200  # chỗ cho câu trả lời đang viết
MARGIN = 250  # khoảng 3-4 lượt, đủ để tóm tắt xong trước khi thật sự đầy

_PROMPT = (
    "You keep short memory notes for an English tutor called Alex. Merge the old notes with the new part of the call. "
    "Keep: facts about the learner (name, job, family, plans, likes), what was talked about, and English mistakes the "
    "learner repeats. Drop greetings and small details. Write plain English, at most 80 words, no headings."
)


def _cost(messages: list[dict]) -> float:
    return sum(len(str(m.get("content") or "")) / 4 + 6 for m in messages)


class Memory:
    def __init__(self, metrics):
        self.metrics = metrics
        self.task: asyncio.Task | None = None
        self.reset()

    def reset(self) -> None:
        if self.task and not self.task.done():
            self.task.cancel()
        self.task = None
        self.skip = 0
        self.summary = ""
        self.ratio = 1.0  # token thật / token ước lượng, tự hiệu chỉnh sau mỗi câu
        self.history: list[dict] = []
        self.sent: list[dict] = []
        self.used = 0

    # ---- dựng prompt ----
    def _layout(self, skip: int, summary: str) -> list[dict]:
        messages = self.history
        head = messages[:1] if messages and messages[0].get("role") in ("system", "developer") else []
        body = messages[len(head):]
        starts = [i for i, m in enumerate(body) if m.get("role") == "user"]
        if skip and skip < len(starts):
            body = body[starts[skip]:]
        if summary and head:
            head = [{**head[0], "content": f"{head[0].get('content')}\n\nNotes from earlier in this call:\n{summary}"}]
        return head + body

    def _turns(self) -> list[list[dict]]:
        turns: list[list[dict]] = []
        for m in self.history:
            if m.get("role") == "user":
                turns.append([m])
            elif turns:
                turns[-1].append(m)
        return turns

    def build(self, messages: list[dict]) -> list[dict]:
        self.history = messages
        count = sum(m.get("role") == "user" for m in messages)
        out = self._layout(self.skip, self.summary)
        # Dự phòng: chưa kịp tóm tắt mà đã đầy thì bỏ 8 lượt cũ nhất, để cuộc trò chuyện không bị đứt.
        while _cost(out) * self.ratio > settings.LLM_CTX - RESERVE and self.skip + 8 < count:
            self.skip += 8
            out = self._layout(self.skip, self.summary)
        self.sent = out
        return out

    # ---- tóm tắt ----
    def answered(self, timing: dict, idle: asyncio.Event) -> None:
        prompt = timing.get("prompt_tokens") or 0
        if not prompt:
            return
        self.ratio = prompt / max(1.0, _cost(self.sent))
        self.used = prompt + (timing.get("out_tokens") or 0)
        limit = min(settings.LLM_CTX * settings.LLM_COMPACT_AT / 100, settings.LLM_CTX - RESERVE - MARGIN)
        if settings.LLM_COMPACT_AT and self.used >= limit and not (self.task and not self.task.done()):
            self.task = asyncio.create_task(self._guard(idle))

    async def _guard(self, idle: asyncio.Event) -> None:
        try:
            await self._compact(idle)
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            log.warning("Tóm tắt lỗi, sẽ thử lại ở lượt sau: %s", exc)

    async def _ask(self, client: httpx.AsyncClient, slot: int, messages: list[dict], max_tokens: int) -> str:
        res = await client.post(f"{settings.LLM_URL}/v1/chat/completions", json={
            "model": "tutor", "messages": messages, "max_tokens": max_tokens, "temperature": 0.2, "id_slot": slot,
            "chat_template_kwargs": {"enable_thinking": False}})
        res.raise_for_status()
        return (res.json()["choices"][0]["message"].get("content") or "").strip()

    async def _compact(self, idle: asyncio.Event) -> None:
        started, before = time.monotonic(), self.used
        turns = self._turns()
        first, last = self.skip, len(turns) - KEEP
        if last - first < 2:
            return
        summary = self.summary
        async with httpx.AsyncClient(timeout=httpx.Timeout(300, connect=5)) as client:
            for at in range(first, last, CHUNK):
                part = turns[at:min(at + CHUNK, last)]
                lines = [f"{'Learner' if m['role'] == 'user' else 'Alex'}: {m.get('content')}"
                         for turn in part for m in turn if not str(m.get("content")).startswith("(The call")]
                text = await self._ask(client, 1, [
                    {"role": "system", "content": _PROMPT},
                    {"role": "user", "content": f"Old notes: {summary or '(none)'}\n\nNew part of the call:\n" + "\n".join(lines)}], 130)
                if not text:
                    raise ValueError("tóm tắt rỗng")
                summary = text
            # Đổi prompt đúng lúc rảnh rồi cho LLM đọc trước, để câu tiếp theo không phải chờ đọc lại.
            await idle.wait()
            self.skip, self.summary = max(last, self.skip), summary
            layout = self._layout(self.skip, self.summary)
            end = max(i for i, m in enumerate(layout) if m.get("role") == "user")
            await self._ask(client, 0, layout[: end + 1], 1)
        after = round(_cost(layout) * self.ratio)
        log.warning("Đã tóm tắt %d lượt: %d còn khoảng %d token", last - first, before, after)
        self.metrics.save("compact", {"ms": round((time.monotonic() - started) * 1000), "turns": last - first, "before": before, "after": after})
