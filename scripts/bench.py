"""Đo chất lượng và tốc độ trên chính máy này. App phải đang chạy: bash start.sh  (cửa sổ khác) bash start.sh test"""
from __future__ import annotations

import io
import json
import sys
import time
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import httpx  # noqa: E402

from backend import settings, tutor  # noqa: E402

ERRORS = [
    ("Yesterday I go to the office late.", "went"), ("She don't like coffee.", "doesn't"),
    ("I am agree with you.", "i agree"), ("He have two childs.", "children"),
    ("I very like this song.", "really like"), ("There is many people in the room.", "there are"),
    ("I have went to Japan last year.", "went to japan"), ("My sister is more taller than me.", "taller"),
    ("I look forward to meet you.", "meeting"), ("He suggested me to take a taxi.", "suggested"),
    ("I am working here since 2020.", "have been working"), ("We discussed about the plan.", "discussed the plan"),
    ("She is good in math.", "good at"), ("I need an advice.", "advice"),
    ("If I will have time, I call you.", "if i have time"), ("The informations are wrong.", "information is"),
    ("I didn't went to school.", "didn't go"), ("Can you explain me this?", "explain this to me"),
    ("I enjoy to swim.", "enjoy swimming"), ("My father he is a doctor.", "my father is"),
]
UNNATURAL = [
    "I have a plan to go to the beach in the weekend with my friends.", "Please help me to open the light.",
    "Today my body is very tired.", "I want to ask you one question about the price money.",
    "The traffic is very crowded today.", "I ate breakfast already at home this morning.",
    "My English is not good so please sympathize.", "I will go to my hometown for playing.",
    "My job makes me very pressure.", "I often go to drink coffee with my company's friends.",
]
GOOD = [
    "I went to the gym this morning.", "What do you usually do on weekends?", "I've been learning English for two years.",
    "My brother works at a bank.", "It was raining, so I stayed home.", "I'm looking for a new apartment.",
    "That sounds like a great idea.", "I had noodles for lunch.", "She's better at cooking than I am.",
    "Could you say that again, please?",
]


def ask(text: str) -> tuple[str, float, float]:
    body = {"model": "tutor", "stream": True, "messages": [{"role": "system", "content": tutor.build_prompt()},
            {"role": "user", "content": text}], "chat_template_kwargs": {"enable_thinking": False}}
    start, first, out = time.time(), None, ""
    with httpx.stream("POST", f"{settings.LLM_URL}/v1/chat/completions", json=body, timeout=180) as res:
        res.raise_for_status()
        for line in res.iter_lines():
            if line.startswith("data:") and "[DONE]" not in line:
                for choice in json.loads(line[5:]).get("choices", []):
                    out += choice["delta"].get("content") or ""
                    if first is None and any(c in out for c in ".?!"):
                        first = time.time() - start
    return out, first or time.time() - start, time.time() - start


def llm_test() -> None:
    print(f"\n== Sửa lỗi bằng {settings.PROFILES[settings.LLM_PROFILE]['label']} ==")
    ask("Hello.")  # nạp prompt vào bộ nhớ đệm
    delays, caught, correct, natural, false = [], 0, 0, 0, 0
    for text, expected in ERRORS:
        reply, first, _ = ask(text)
        delays.append(first)
        parsed = tutor.parse_reply(reply, text)
        ok = bool(parsed["better"]) and expected in tutor.normalize(parsed["better"])
        caught += bool(parsed["kind"])
        correct += ok
        print(f" {'✓' if ok else '✗'} {text}  →  {parsed['better'] or '(không sửa)'}")
    for text in UNNATURAL:
        parsed = tutor.parse_reply(ask(text)[0], text)
        natural += bool(parsed["kind"])
        print(f" {'✓' if parsed['kind'] else '✗'} {text}  →  {parsed['better'] or '(không sửa)'}")
    for text in GOOD:
        parsed = tutor.parse_reply(ask(text)[0], text)
        false += bool(parsed["kind"])
        print(f" {'✗ sửa nhầm' if parsed['kind'] else '✓'} {text}" + (f"  →  {parsed['better']}" if parsed["kind"] else ""))
    delays.sort()
    print(f"\nBắt được lỗi: {caught}/20   Sửa đúng: {correct}/20 (mục tiêu ≥ 16)\nNhận ra câu chưa hay: {natural}/10"
          f"\nSửa nhầm câu đã tốt: {false}/10 (mục tiêu ≤ 1)\nLLM ra câu đầu tiên: trung vị {delays[10]:.1f}s, chậm nhất {delays[-1]:.1f}s")
    if correct < 16 or false > 1:
        print("→ Chưa đạt. Nên thử LLM_PROFILE=qwen trong config.env rồi đo lại.")


def speech_test() -> None:
    print("\n== Kokoro đọc câu sai → Parakeet nghe lại (có giữ nguyên lỗi không?) ==")
    import numpy as np
    import torch
    from kokoro import KPipeline
    torch.set_num_threads(settings.TTS_THREADS)
    pipe = KPipeline(lang_code=settings.KOKORO_LANG, repo_id="hexgrad/Kokoro-82M", device="cpu")
    kept, tts_time, stt_time, seconds = 0, 0.0, 0.0, 0.0
    for text, _ in ERRORS:
        t = time.time()
        audio = np.concatenate([np.asarray(a) for _, _, a in pipe(text, voice=settings.VOICES[0][0])])
        tts_time += time.time() - t
        seconds += len(audio) / 24000
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setnchannels(1), wav.setsampwidth(2), wav.setframerate(24000)
            wav.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
        t = time.time()
        heard = httpx.post(f"http://127.0.0.1:{settings.APP_PORT}/v1/audio/transcriptions",
                           files={"file": ("a.wav", buf.getvalue(), "audio/wav")}, timeout=120).json()["text"]
        stt_time += time.time() - t
        same = tutor.normalize(heard) == tutor.normalize(text)
        kept += same
        print(f" {'✓' if same else '✗'} {text}" + ("" if same else f"  nghe thành: {heard}"))
    print(f"\nGiữ nguyên câu sai: {kept}/20 (mục tiêu ≥ 16)\nKokoro: {tts_time / seconds:.2f}s xử lý cho 1s âm thanh (cần < 1)"
          f"\nParakeet: {stt_time / 20:.2f}s mỗi câu")


if __name__ == "__main__":
    try:
        httpx.get(f"{settings.LLM_URL}/health", timeout=3).raise_for_status()
    except httpx.HTTPError:
        raise SystemExit("App chưa chạy. Mở một cửa sổ khác chạy: bash start.sh")
    speech_test()
    llm_test()
