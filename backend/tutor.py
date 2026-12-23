"""Prompt gia sư, tách câu sửa khỏi câu trả lời, và yêu cầu giải thích/soát lỗi."""
from __future__ import annotations

import re

from . import settings

TOPICS = {
    "free": ("Nói tự do", "anything the learner wants: daily life, work, hobbies"),
    "daily": ("Kể về một ngày", "what the learner did today and plans for tomorrow"),
    "work": ("Công việc, họp hành", "work: projects, meetings, colleagues, giving status updates"),
    "interview": ("Phỏng vấn xin việc", "a friendly practice job interview where you are the interviewer"),
    "travel": ("Du lịch", "travel: airports, hotels, asking for directions, past and future trips"),
    "food": ("Nhà hàng, ăn uống", "food and ordering at a restaurant"),
    "smalltalk": ("Bắt chuyện làm quen", "small talk with someone the learner has just met"),
}
LEVELS = {
    "easy": ("Dễ", "Use very simple, common words and short sentences."),
    "normal": ("Vừa", "Use everyday words at a natural level."),
    "hard": ("Khó", "Use natural idioms and richer vocabulary, as with a fluent friend."),
}
MODES = {"all": "Sửa cả câu chưa hay", "errors": "Chỉ sửa câu sai"}


def build_prompt(topic: str = "free", level: str = "normal", mode: str = "all") -> str:
    accent = "British" if settings.KOKORO_LANG == "b" else "American"
    natural_rule = (
        '2. It is correct but a native speaker would not say it that way: start with More natural: "<one better sentence>"\n'
        if mode == "all"
        else "2. It is correct but slightly unnatural: do not correct it.\n"
    )
    natural_example = (
        "Learner: I very like listen music.\n"
        'You: Quick fix: "I really like listening to music." Me too! Who is your favorite singer?\n'
        "Learner: I have a plan to go to the beach in this weekend with my friends.\n"
        'You: More natural: "I\'m going to the beach with my friends this weekend." Sounds fun! Which beach?\n'
        if mode == "all"
        else "Learner: I very like listen music.\n"
        'You: Quick fix: "I really like listening to music." Me too! Who is your favorite singer?\n'
    )
    return f"""You are Alex, a friendly native {accent} English speaker in a voice call with a Vietnamese learner. You correct their English right away, then keep chatting.

First check the learner's latest message:
1. It has a grammar or word mistake: start with Quick fix: "<their full sentence, corrected>"
{natural_rule}3. It is already fine: give no correction. Never invent mistakes and never repeat a sentence unchanged.
After that, react in one short sentence and ask one short question.

Rules:
- Keep the learner's meaning. Always put the corrected sentence in double quotes.
- The message comes from speech recognition: ignore punctuation, capital letters, fillers like "um", and repeated words.
- Plain spoken English only. No lists, emojis, or grammar terms. Do not explain the mistake.
- {LEVELS.get(level, LEVELS["normal"])[1]}
- Topic: {TOPICS.get(topic, TOPICS["free"])[1]}.

Examples:
Learner: Yesterday I go to the market and buy many fruit.
You: Quick fix: "Yesterday I went to the market and bought a lot of fruit." Nice! What did you get?
{natural_example}Learner: I went hiking with my brother last Sunday.
You: That sounds great! Was it a hard trail?"""


GREETING = "(The call has just started. Greet me warmly in one short sentence and ask one easy question about the topic. Do not correct anything.)"

_LABEL = re.compile(r"^\W*(quick\s+fix|more\s+natural)\s*[:,\-–]?\s*", re.I)
_QUOTED = re.compile(r'^["“”](.+?)["“”](?=\s|$|[.,!?])[.,!?]?\s*(.*)$', re.S)
_SENTENCE = re.compile(r"^(.+?[.!?])(?:\s+(.*))?$", re.S)


def normalize(text: str) -> str:
    text = text.lower().replace("’", "'")
    return " ".join(re.sub(r"[^\w\s']", " ", text).split())


def parse_reply(assistant: str, user: str = "") -> dict:
    """Tách "Quick fix: "..." trả lời" thành loại lỗi, câu đúng và phần trò chuyện."""
    text = (assistant or "").strip()
    label = _LABEL.match(text)
    if not label:
        return {"kind": None, "better": None, "reply": text}
    kind = "error" if label.group(1).lower().startswith("quick") else "natural"
    rest = text[label.end():].strip()
    if rest[:1] in '"“”' and rest and not re.search(r'["“”]', rest[1:]):
        # Bị ngắt lời giữa câu sửa: câu chưa trọn vẹn nên không ghi thành lỗi.
        return {"kind": None, "better": None, "reply": text}
    match = _QUOTED.match(rest) or _SENTENCE.match(rest)
    better, reply = (match.group(1), match.group(2) or "") if match else (rest, "")
    better, reply = better.strip().strip('"“”').strip(), reply.strip()
    # Model nhỏ đôi khi "sửa" thành y nguyên câu cũ: coi như không có lỗi.
    if not better or (user and normalize(better) == normalize(user)):
        return {"kind": None, "better": None, "reply": reply or text}
    return {"kind": kind, "better": better, "reply": reply}


ERROR_TYPES = {
    "tense": "Thì của động từ",
    "agreement": "Chủ ngữ - động từ",
    "article": "Mạo từ a/an/the",
    "preposition": "Giới từ",
    "plural": "Số ít / số nhiều",
    "verb_form": "Dạng động từ",
    "word_choice": "Chọn từ",
    "word_order": "Trật tự từ",
    "missing_word": "Thiếu từ",
    "natural": "Cách nói tự nhiên",
    "other": "Khác",
}

_ITEM = {
    "type": "object",
    "properties": {
        "original": {"type": "string", "maxLength": 80},
        "corrected": {"type": "string", "maxLength": 80},
        "type": {"type": "string", "enum": list(ERROR_TYPES)},
        "explanation_vi": {"type": "string", "maxLength": 220},
    },
    "required": ["original", "corrected", "type", "explanation_vi"],
    "additionalProperties": False,
}
EXPLAIN_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": _ITEM, "minItems": 1, "maxItems": 3}},
    "required": ["items"],
    "additionalProperties": False,
}
REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["ok", "error", "natural"]},
        "better": {"type": "string", "maxLength": 300},
        "items": {"type": "array", "items": _ITEM, "maxItems": 4},
    },
    "required": ["verdict", "better", "items"],
    "additionalProperties": False,
}


def explain_messages(user: str, better: str, kind: str) -> list[dict]:
    what = "có lỗi" if kind == "error" else "đúng nhưng chưa tự nhiên"
    return [
        {
            "role": "system",
            "content": (
                "Bạn là giáo viên tiếng Anh cho người Việt. So sánh câu gốc với câu sửa và giải thích từng thay đổi "
                "bằng TIẾNG VIỆT, mỗi thay đổi một câu ngắn, dễ hiểu. original và corrected chỉ chứa vài từ tiếng Anh "
                "bị đổi, không chép cả câu. Tối đa 3 thay đổi quan trọng nhất. Trả về JSON.\n"
                'Ví dụ: {"items":[{"original":"go","corrected":"went","type":"tense",'
                '"explanation_vi":"Có \\"yesterday\\" nên dùng quá khứ: go → went."}]}'
            ),
        },
        {"role": "user", "content": f"Câu gốc ({what}): {user}\nCâu sửa: {better}"},
    ]


def review_messages(user: str, previous: str) -> list[dict]:
    return [
        {
            "role": "system",
            "content": (
                "You are a careful English teacher for Vietnamese learners. Judge ONE spoken sentence, transcribed by "
                "speech recognition, so ignore punctuation, capitalization, fillers and repetitions.\n"
                "verdict: ok = correct and natural; error = real grammar or word mistake; natural = correct but a "
                "native speaker would say it differently.\n"
                "better: the best full sentence (repeat the original if ok). items: each change, with explanation_vi "
                "written in Vietnamese (empty list if ok). Do not invent mistakes. Return JSON."
            ),
        },
        {"role": "user", "content": f"Partner said: {previous or '(start)'}\nLearner said: {user}"},
    ]
