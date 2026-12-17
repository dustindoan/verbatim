# ruff: noqa: E501
"""THROWAWAY SPIKE. Times Phonon inside one Python process, one sentence at a time, with the sentences the Pocket TTS
spike used.  bench.py MODEL_DIR THREADS LABEL [runs]"""

import json
import pathlib
import resource
import sys
import time

import ptts

folder, threads, label, runs = sys.argv[1], int(sys.argv[2]), sys.argv[3], int((sys.argv[4:5] or [3])[0])
ptts.set_num_threads(threads)
t = time.monotonic()
tts = ptts.TTS(folder, lang="en", quant="q8")
load, voice = time.monotonic() - t, tts.voices[0]
t = time.monotonic()
tts.synth("Warming up.", voice=voice)
print(f"{label}: load {load:.1f} s, first words {time.monotonic() - t:.2f} s, {len(tts.voices)} voices")
S = json.loads((pathlib.Path(__file__).parent / "sentences.json").read_text())
med = lambda xs: sorted(xs)[len(xs) // 2]  # noqa: E731
for size, texts in S.items():
    first, whole, audio = [], [], []
    for _ in range(runs):
        for text in texts:
            t, n, f = time.monotonic(), 0, None
            with tts.stream(text, voice=voice) as chunks:
                for c in chunks:
                    f = f or time.monotonic() - t
                    n += len(c)
            first.append(f)
            whole.append(time.monotonic() - t)
            audio.append(n / tts.sample_rate)
    speed = [a / w for a, w in zip(audio, whole, strict=True)]
    print(
        f"{label:24} {size:6} audio {med(audio):5.2f}s  first {med(first):5.2f}  whole p50 {med(whole):5.2f} max {max(whole):5.2f}  speed {med(speed):4.1f}x (worst {min(speed):3.1f}x)"
    )
print(
    f"{label}: peak memory {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // (1024 if sys.platform == 'linux' else 1 << 20)} MB"
)
