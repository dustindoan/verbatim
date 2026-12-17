#!/usr/bin/env bash
# THROWAWAY SPIKE. usage: pocket.sh <language> <threads> <cpus> [--quantize]
set -euo pipefail; cd ~/tts-spike
docker rm -f tts-spike-pocket >/dev/null 2>&1 || true
docker run -d --name tts-spike-pocket --cpus "$3" --memory 2g -e RAYON_NUM_THREADS="$2" -e HF_HOME=/hf \
  -v "$PWD/bin:/b:ro" -v "$PWD/hf:/hf" -v /etc/ssl/certs:/etc/ssl/certs:ro -p 127.0.0.1:18881:8000 \
  debian:trixie-slim /b/pocket-tts serve --host 0.0.0.0 --port 8000 --language "$1" ${4:-} >/dev/null
for i in $(seq 120); do curl -fsS -m 2 http://127.0.0.1:18881/health >/dev/null 2>&1 && exit 0; sleep 1; done
docker logs --tail 20 tts-spike-pocket; exit 1
