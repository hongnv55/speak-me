# Features

**English** | [Tiếng Việt](../vi/features.md) · [README](../../README.md) · [Architecture](architecture.md) · [Deployment](deployment.md)

The interface has four sections: **Nói** (Talk), **Ôn lỗi** (Practice), **Lịch sử** (History) and **Dashboard**.

## Talk

Choose a topic, a level, a correction mode and a voice, then start speaking. Alex greets you and asks the first question.

| Option | Choices |
|---|---|
| Topic | free talk, your day, work and meetings, job interview, travel, food, small talk |
| Level | easy, normal, hard |
| Correction mode | mistakes and unnatural sentences, or mistakes only |
| Voice | four American or four British voices, depending on `KOKORO_LANG` |

You can interrupt Alex by speaking, or type a sentence when you cannot use the microphone.

### How corrections work

| Your sentence | Alex says |
|---|---|
| Has a grammar or word mistake | `Quick fix: "<corrected sentence>"`, then a short reply and a question |
| Correct but unnatural | `More natural: "<better sentence>"`, then a short reply and a question |
| Fine | A short reply and a question, with no correction |

If the model "corrects" a sentence into the same sentence, the app discards that correction. Punctuation, capital letters, fillers and repeated words are ignored, because they come from speech recognition.

### Explanations

For each corrected sentence the screen shows up to three changes explained in Vietnamese, each with a type such as tense, article or preposition. Explanations are written only while the conversation is idle and pause as soon as you speak, so they do not slow Alex down.

## Practice

Every corrected sentence is collected here. Hide the answer, try to say it correctly, play back your own recording, and mark the sentence as learned.

## History

Each session keeps the full conversation, the corrections and your recordings. Deleting a session deletes its recordings too.

**Soát lại buổi này** (review this session) checks every sentence again with a separate model that reasons first. It takes longer and catches things the live tutor may have missed. The model is loaded for the review and unloaded afterwards. It cannot run during a conversation.

## Dashboard

It can stay open while you talk.

| Figure | Meaning |
|---|---|
| Silence | Quiet time the app waits before deciding you have finished |
| Listening | Speech to text |
| Thinking | From the transcript to the first complete sentence of the reply |
| Speaking | Turning that sentence into the first piece of audio |
| Waiting time | The total, from when you stop speaking to when Alex starts |

It also shows tokens per second, context usage, automatic summaries, RAM and CPU per component, and a comparison of the models you have used.

## Limits

- One conversation at a time.
- Small models can miss mistakes or correct a good sentence. Run `bash start.sh test` to measure this on your machine.
- Pronunciation is not scored: the tutor only sees the transcript.
