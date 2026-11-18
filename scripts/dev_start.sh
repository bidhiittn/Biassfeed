#!/usr/bin/env bash
# Start BiasFeed once per Codespace session and keep it up (restarts on crash). Port 8000 is forwarded and the preview opens automatically.
cd "$(dirname "$0")/.." || exit 1
if (exec 3<>/dev/tcp/127.0.0.1/8000) 2>/dev/null; then echo "BiasFeed already running on :8000"; exit 0; fi
export PYTHONPATH="$PWD/src:${PYTHONPATH:-}"
setsid nohup bash -c 'while true; do python -m biasfeed.serve 8000; echo "server exited, restarting in 2s"; sleep 2; done' > /tmp/biasfeed.log 2>&1 < /dev/null &
echo "BiasFeed starting on :8000 (log: /tmp/biasfeed.log)"
