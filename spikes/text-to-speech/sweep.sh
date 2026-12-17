#!/usr/bin/env bash
# THROWAWAY SPIKE: every configuration, one after another, 3 runs each.
cd ~/tts-spike; echo "load before: $(cut -d' ' -f1-3 /proc/loadavg)"
p() { bash pocket.sh "$2" "$3" "$4" ${5:-} && python3 bench.py pocket 18881 alba "$1" 3 tts-spike-pocket; docker stats --no-stream --format '   mem {{.MemUsage}}' tts-spike-pocket; }
p pocket-100m-1t      english 1 2
p pocket-100m-2t      english 2 2
p pocket-100m-3t      english 3 3
p pocket-100m-2t-int8 english 2 2 --quantize
p pocket-18m-2t       english_18m_refl_2026-10 2 2
p pocket-18m-1t       english_18m_refl_2026-10 1 2
p pocket-7m-2t        english_7m_refl_2026-10 2 2
docker rm -f tts-spike-pocket >/dev/null
for c in 2 3; do
  docker rm -f tts-spike-kokoro >/dev/null 2>&1
  docker run -d --name tts-spike-kokoro --cpus $c --memory 3g -e OMP_NUM_THREADS=$c -p 127.0.0.1:18882:8880 ghcr.io/remsky/kokoro-fastapi-cpu:v0.10.0 >/dev/null
  for i in $(seq 120); do curl -fsS -m 2 http://127.0.0.1:18882/health >/dev/null 2>&1 && break; sleep 1; done
  python3 bench.py openai 18882 af_heart kokoro-${c}t 3 tts-spike-kokoro; docker stats --no-stream --format '   mem {{.MemUsage}}' tts-spike-kokoro
done
docker rm -f tts-spike-kokoro >/dev/null
echo "load after: $(cut -d' ' -f1-3 /proc/loadavg)"; echo SWEEP-DONE
