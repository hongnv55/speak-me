"""Kiểm thử không cần model: `python -m tests.fakes llm|app|voice`.
Chạy speech-to-speech, Silero, Smart Turn và giao diện thật; Parakeet, Gemma, Kokoro được giả lập."""
import json
import os
import sys
import time

import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.responses import StreamingResponse

from backend import settings

SAID = ["Yesterday I go to the market and buy many fruit.", "I have a plan to go to the beach in this weekend.", "I went hiking last Sunday."]
REPLY = {
    SAID[0]: 'Quick fix: "Yesterday I went to the market and bought a lot of fruit." Nice! What did you get?',
    SAID[1]: 'More natural: "I\'m going to the beach this weekend." Sounds fun! Who is going with you?',
    SAID[2]: "That sounds great! Was it a hard trail?",
}
LOG = os.environ.get("FAKE_LOG", "/tmp/fake_llm.jsonl")


def llm_app() -> FastAPI:
    app = FastAPI()

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/v1/chat/completions")
    async def chat(req: Request):
        body = await req.json()
        with open(LOG, "a") as f:
            f.write(json.dumps(body, ensure_ascii=False) + "\n")
        last = body["messages"][-1]["content"]
        last = last if isinstance(last, str) else " ".join(p.get("text", "") for p in last)
        if body.get("response_format"):
            text = json.dumps({"items": [
                {"original": "go", "corrected": "went", "type": "tense", "explanation_vi": "Có “yesterday” nên động từ chia quá khứ: go → went."},
                {"original": "many fruit", "corrected": "a lot of fruit", "type": "word_choice", "explanation_vi": "“Fruit” ở đây không đếm được nên không dùng “many”."}]}, ensure_ascii=False)
        elif "call has just started" in last:
            text = "Hi there, it's great to meet you! How was your day?"
        else:
            text = next((v for k, v in REPLY.items() if k in last), "Okay! Tell me more?")
        if not body.get("stream"):
            return {"id": "x", "object": "chat.completion", "created": 0, "model": "tutor",
                    "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}]}

        def gen():
            def chunk(delta, end=None):
                return "data: " + json.dumps({"id": "x", "object": "chat.completion.chunk", "created": 0, "model": "tutor",
                                              "choices": [{"index": 0, "delta": delta, "finish_reason": end}]}) + "\n\n"
            for word in text.split(" "):
                time.sleep(0.05)
                yield chunk({"content": word + " "})
            last = json.loads(chunk({}, "stop")[5:])
            last["timings"] = {"cache_n": 380, "prompt_n": 25, "prompt_ms": 640.0, "predicted_n": 32, "predicted_per_second": 9.4}
            yield "data: " + json.dumps(last) + "\n\ndata: [DONE]\n\n"

        return StreamingResponse(gen(), media_type="text/event-stream")

    @app.post("/v1/audio/speech")
    async def speech(req: Request):
        from tests import espeak
        import numpy as np
        from scipy.signal import resample_poly
        raw = np.frombuffer(espeak.pcm((await req.json())["input"]), dtype="<i2").astype(np.float64)
        return Response(resample_poly(raw, 160, 147).clip(-32768, 32767).astype("<i2").tobytes(), media_type="audio/pcm")

    return app


def main(which: str) -> None:
    if which == "llm":
        uvicorn.run(llm_app(), host="127.0.0.1", port=settings.LLM_PORT, log_level="warning")
    elif which == "app":
        from backend import app as web
        script = iter(SAID)

        class Fake:
            def recognize(self, audio, sample_rate):
                return next(script, "I like it.") if abs(audio).max() > 0.01 else ""

        web.recognizer.model = Fake()
        uvicorn.run(web.app, host="127.0.0.1", port=settings.APP_PORT, log_level="info")
    else:
        from backend import voice_server
        real = voice_server.arguments

        def arguments():
            args = real()
            return args[: args.index("--tts")] + [
                "--tts", "openai", "--openai_tts_base_url", f"{settings.LLM_URL}/v1", "--openai_tts_sample_rate", "24000",
                "--smart_turn_model_path", os.environ["SMART_TURN"]]

        voice_server.arguments = arguments
        voice_server.main()


if __name__ == "__main__":
    main(sys.argv[1])
