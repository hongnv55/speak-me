#!/usr/bin/env bash
# Chạy cả cụm với model giả lập. PY=python của venv, SMART_TURN=đường dẫn file .onnx
cd "$(dirname "$0")/.."; export NLTK_DATA=${NLTK_DATA:-$HOME/.local/share/engimprove/nltk} TORCH_HOME=${TORCH_HOME:-$HOME/.local/share/engimprove/torch}; export DATA_DIR=${DATA_DIR:-/tmp/engtest} NO_BROWSER=1; rm -rf "$DATA_DIR" /tmp/fake_llm.jsonl
"$PY" -m tests.fakes llm >/tmp/t_llm.log 2>&1 & "$PY" -m tests.fakes app >/tmp/t_app.log 2>&1 &
sleep 4; "$PY" -m tests.fakes voice >/tmp/t_voice.log 2>&1 &
wait
