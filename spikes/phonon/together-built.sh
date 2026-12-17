#!/usr/bin/env bash
# THROWAWAY SPIKE: one person dictating while the same container speaks without stopping: both sides of the
# built service inside its one limit of 3 CPUs. Needs the image as verbatim:speaktest, running as speaktest.
cd ~/speak-test; K=speak-test-key-not-a-secret; NET=speaktest
run() { docker run --rm --network $NET -v "$PWD:/s:ro" verbatim:speaktest python "$@"; }
cat > say.py <<'PY'
import json, sys, time, urllib.request
T = ["You can leave the bread to cool for about 20 minutes before you slice it.",
     "The meeting has moved to Thursday at 3:30, and the room is the same as last time.",
     "I would start with the oldest photos, since those are the ones you can't replace."]
def say(text, to="mp3"):
    r = urllib.request.Request(f"{sys.argv[1]}/v1/audio/speech", json.dumps({"model": "phonon-31m-en", "input": text, "response_format": to}).encode(), {"Authorization": f"Bearer {sys.argv[2]}"})
    t = time.monotonic()
    with urllib.request.urlopen(r, timeout=60) as a:
        data, first = a.read(1), time.monotonic() - t
        data += a.read()
    return first, time.monotonic() - t, data
if sys.argv[3] == "each":
    for text in T:
        for to in ("mp3", "pcm", "wav"):
            got = sorted(say(text, to)[:2] for _ in range(9))
            secs = len(say(text, "pcm")[2]) / 48_000
            print(f"{to}  {secs:.1f} s of speech: first sound {got[4][0]:.2f} s, whole {sorted(g[1] for g in got)[4]:.2f} s")
else:
    end, took = time.monotonic() + float(sys.argv[3]), []
    while time.monotonic() < end:
        took.append(say(T[len(took) % 3])[1])
    took.sort()
    print(f"SPEAKING {len(took)} sentences, whole p50 {took[len(took) // 2]:.2f} p95 {took[int(len(took) * 0.95)]:.2f}")
PY
hear() { run /s/load.py ws://speaktest:8000 $K /s/live.wav --talkers 1 --seconds 60 | python3 -c "
import sys,json
for l in sys.stdin:
    d=json.loads(l); print('HEARING', {k:d[k] for k in ('finals','final_p50_s','final_p95_s','interim_every_p50_s','words','busy')})"; }
speak() { run /s/say.py http://speaktest:8000 $K "$1"; }
speak each
echo "dictation alone"; hear
echo "speech alone"; speak 60
for n in 1 2; do echo "both, $n"; speak 60 & hear; wait; done
docker stats --no-stream --format '{{.MemUsage}}' speaktest
