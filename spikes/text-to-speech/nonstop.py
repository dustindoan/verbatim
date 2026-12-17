# ruff: noqa
# Thrown together for one measurement, and kept as it was run.
"""THROWAWAY SPIKE: speak sentence after sentence without a gap for N seconds; print how it went."""

import json, pathlib, sys, time

label, secs = sys.argv[1], float(sys.argv[2])
sys.argv = ["bench.py", "pocket", "18881", "alba", "_", "0"]
src = (pathlib.Path(__file__).parent / "bench.py").read_text().split('say("Warming up.")')[0]
__file__ = str(pathlib.Path(__file__).parent / "bench.py")
exec(src)
texts = [t for v in S.values() for t in v]
end = time.monotonic() + secs
first, whole, speed = [], [], []
n = 0
while time.monotonic() < end:
    f, t, pcm = say(texts[n % len(texts)])
    n += 1
    first.append(f)
    whole.append(t)
    speed.append(len(pcm) / 48000 / t)
q = lambda xs, p: sorted(xs)[min(len(xs) - 1, int(len(xs) * p))]
print(
    f"{label}: {n} sentences; first p50 {q(first, 0.5):.2f} p95 {q(first, 0.95):.2f}; whole p50 {q(whole, 0.5):.2f} p95 {q(whole, 0.95):.2f}; speed p50 {q(speed, 0.5):.1f}x worst {min(speed):.1f}x"
)
