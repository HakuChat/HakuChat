#!/usr/bin/env sh
# Start Haku Chat on Linux or macOS. Windows: use Start-Haru.ps1.
# ./start.sh restart  restarts only the gateway so code changes take effect.
# Settings (optional): HARU_SPEECH_EXE, HARU_DEVICE (e.g. Vulkan0, CUDA0, Metal), HARU_MODEL, HARU_PHONE_HOST
set -e
cd "$(dirname "$0")"
mkdir -p .haru
SPEECH="${HARU_SPEECH_EXE:-speech}"
DEVICE="${HARU_DEVICE:-Vulkan0}"
MODEL="${HARU_MODEL:-haru-4b:q8_0}"
PY="python3"; [ -x .venv/bin/python ] && PY=".venv/bin/python"

up() { curl -fsS -o /dev/null --max-time 2 "$1"; }

if ! up http://127.0.0.1:8842/health; then
  command -v "$SPEECH" >/dev/null || { echo "speech.cpp not found; set HARU_SPEECH_EXE (see README)"; exit 1; }
  nohup "$SPEECH" serve "$MODEL" --host 127.0.0.1 --port 8842 --device "$DEVICE" \
    --max-seconds 600 --language en > .haru/voice.out 2> .haru/voice.log &
  i=0; until up http://127.0.0.1:8842/health; do i=$((i+1)); [ $i -gt 120 ] && { echo "Voice startup timed out; see .haru/voice.log"; exit 1; }; sleep 1; done
fi
if [ "$1" = "restart" ] && [ -f .haru/app.pid ]; then
  PID="$(cat .haru/app.pid)"
  # Only stop our own gateway (the process that wrote .haru/app.pid and runs server.py).
  if ps -p "$PID" -o args= 2>/dev/null | grep -q "server.py"; then
    kill "$PID"; i=0; while up http://127.0.0.1:8843/ && [ $i -lt 10 ]; do i=$((i+1)); sleep 0.5; done
    echo "Stopped the old app gateway (process $PID)."
  fi
fi
if ! up http://127.0.0.1:8843/; then
  nohup "$PY" server.py > .haru/app.out 2> .haru/app.log &
  i=0; until up http://127.0.0.1:8843/; do i=$((i+1)); [ $i -gt 15 ] && { echo "App startup failed; see .haru/app.log"; exit 1; }; sleep 1; done
fi
echo "Haku Chat is ready on http://127.0.0.1:8843"
