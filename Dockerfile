# Speak Me: one image that runs the whole pipeline on CPU.
# Models and personal data are NOT baked in; they are mounted by docker-compose.yml.
FROM ubuntu:24.04

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl libgomp1 libssl3t64 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV RUNTIME_DIR=/opt/speak-me \
    UV_PYTHON_INSTALL_DIR=/opt/speak-me/python \
    UV_NO_CACHE=1

# Dependencies first, so editing the source code does not reinstall them.
# A llama-*-bin-ubuntu-x64.tar.gz placed next to this file is used instead of downloading llama.cpp.
COPY start.sh requirements.lock config.env llama-*-bin-ubuntu-x64.tar.g[z] ./
COPY scripts/overrides.txt scripts/
RUN bash start.sh deps && chmod 1777 /opt/speak-me/logs
# speech_to_speech forces TORCHINDUCTOR_CACHE_DIR to <its package>/tmp on import (no override possible),
# and the container runs as a non-root PUID, so that folder must exist and be writable by anyone.
RUN mkdir -m 1777 "$(/opt/speak-me/venv/bin/python -c 'import importlib.util, os; print(os.path.dirname(importlib.util.find_spec("speech_to_speech").origin))')/tmp"

COPY backend/ backend/
COPY scripts/ scripts/
COPY third_party/ third_party/
COPY frontend/dist/ frontend/dist/

# Inside the container the web server must listen on every interface;
# docker-compose.yml decides who can reach it from outside.
ENV HOME=/tmp \
    USER=speak-me \
    MODELS_DIR=/app/models \
    DATA_DIR=/app/data \
    APP_HOST=0.0.0.0 \
    APP_PORT=8321 \
    NO_BROWSER=1

EXPOSE 8321
CMD ["bash", "start.sh"]
