#!/usr/bin/env bash
# THROWAWAY SPIKE: one person dictating while the same container speaks without stopping: both sides of the
# built service inside its one limit of 3 CPUs. Needs the image as verbatim:speaktest, running as speaktest.
cd ~/speak-test; K=speak-test-key-not-a-secret; NET=speaktest
run() { docker run --rm --network $NET -v "$PWD:/s:ro" verbatim:speaktest python "$@"; }
cat > nonstop-built.py <<'PY'
import sys, time, httpx
T = ["You can leave the bread to cool for about 20 minutes before you slice it.",
     "The meeting has moved to Thursday at 3:30, and the room is the same as last time.",
     "I would start with the oldest photos, since those are the ones you can't replace."]
end, took = time.monotonic() + float(sys.argv[3]), []
with httpx.Client(headers={"Authorization": f"Bearer {sys.argv[2]}"}, timeout=60) as http:
    while time.monotonic() < end:
        t = time.monotonic()
        http.post(f"{sys.argv[1]}/v1/audio/speech", json={"model": "pocket-tts", "input": T[len(took) % 3]}).raise_for_status()
        took.append(time.monotonic() - t)
took.sort()
print(f"SPEAKING {len(took)} sentences, whole p50 {took[len(took) // 2]:.2f} p95 {took[int(len(took) * 0.95)]:.2f}")
PY
hear() { run /s/load.py ws://speaktest:8000 $K /s/live.wav --talkers 1 --seconds 60 | python3 -c "
import sys,json
for l in sys.stdin:
    d=json.loads(l); print('HEARING', {k:d[k] for k in ('finals','final_p50_s','final_p95_s','interim_every_p50_s','words','busy')})"; }
speak() { run /s/nonstop-built.py http://speaktest:8000 $K 60; }
echo "dictation alone"; hear
echo "speech alone"; speak
for n in 1 2; do echo "both, $n"; speak & hear; wait; done
docker stats --no-stream --format '{{.MemUsage}}' speaktest
