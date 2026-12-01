# ruff: noqa: E741
"""SPIKE: a streaming model's grey text as someone talks, in real time. Logs every change of text.
python grey.py MODELDIR clip.wav out.json --threads 1 --talkers 1"""

import argparse
import json
import os
import resource
import threading
import time
import wave

import numpy as np
import sherpa_onnx

ap = argparse.ArgumentParser()
ap.add_argument("model")
ap.add_argument("wav")
ap.add_argument("out")
ap.add_argument("--threads", type=int, default=1)
ap.add_argument("--talkers", type=int, default=1)
a = ap.parse_args()


def f(s):
    return next(os.path.join(a.model, x) for x in sorted(os.listdir(a.model)) if x.startswith(s))


t = time.monotonic()
rec = sherpa_onnx.OnlineRecognizer.from_transducer(
    tokens=f("tokens"),
    encoder=f("encoder"),
    decoder=f("decoder"),
    joiner=f("joiner"),
    num_threads=a.threads,
    provider="cpu",
    sample_rate=16000,
    feature_dim=80,
    decoding_method="greedy_search",
    model_type="nemo_transducer",
)
load = time.monotonic() - t
w = wave.open(a.wav)
pcm = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
pcm = np.concatenate([pcm, np.zeros(3 * 16000, np.float32)])
STEP = 640
out = [None] * a.talkers
cpu0 = resource.getrusage(resource.RUSAGE_SELF)


def talk(k):
    s = rec.create_stream()
    ev = []
    last = None
    late = 0.0
    off = k * 7.3 % 60
    audio = np.roll(pcm[: -3 * 16000], -int(off * 16000)) if k else pcm
    t0 = time.monotonic() + 0.05 * k
    time.sleep(max(0, t0 - time.monotonic()))
    for n, i in enumerate(range(0, len(audio), STEP)):
        s.accept_waveform(16000, audio[i : i + STEP])
        while rec.is_ready(s):
            rec.decode_stream(s)
        r = rec.get_result_all(s) if hasattr(rec, "get_result_all") else rec.get_result(s)
        x = r if isinstance(r, str) else r.text
        if x != last:
            tk = (
                []
                if isinstance(r, str)
                else [(round(float(b), 2), str(a)) for a, b in zip(r.tokens, r.timestamps, strict=False)]
            )
            ev.append((round(time.monotonic() - t0, 3), "grey", "s", x, tk))
            last = x
        lag = (n + 1) * STEP / 16000 - (time.monotonic() - t0)
        if lag > 0:
            time.sleep(lag)
        else:
            late = max(late, -lag)
    out[k] = {"events": ev, "late": late, "secs": len(audio) / 16000}


th = [threading.Thread(target=talk, args=(k,)) for k in range(a.talkers)]
t1 = time.monotonic()
[x.start() for x in th]
[x.join() for x in th]
wall = time.monotonic() - t1
ru = resource.getrusage(resource.RUSAGE_SELF)
cpu = (ru.ru_utime + ru.ru_stime) - (cpu0.ru_utime + cpu0.ru_stime)
hwm = (
    next(int(l.split()[1]) / 1024 for l in open("/proc/self/status") if l.startswith("VmHWM"))
    if os.path.exists("/proc/self/status")
    else ru.ru_maxrss / 2**20
)
json.dump(
    {
        "model": a.model,
        "threads": a.threads,
        "talkers": a.talkers,
        "load_s": load,
        "cores": cpu / wall,
        "rss_mb": hwm,
        "wall": wall,
        "runs": out,
    },
    open(a.out, "w"),
)
print(
    os.path.basename(a.model)[-34:],
    "talkers",
    a.talkers,
    "threads",
    a.threads,
    "load",
    round(load, 1),
    "cores",
    round(cpu / wall, 2),
    "rss",
    round(hwm),
    "MB worst lateness",
    round(max(x["late"] for x in out), 2),
    "s, updates",
    [len(x["events"]) for x in out],
)
