"""SPIKE: RealtimeSTT on the NUC, for one person: how soon its final text comes after the voice stops,
how often its grey text updates, what it costs, and what it writes. Runs inside a throwaway container
with RealtimeSTT installed. It feeds the recorder the first 60 s of the synthetic clip in real time,
the same audio as verbatim's single talker in spikes/nuc-capacity. See README.md here.

    python bench.py live.wav out.json
"""

import json
import sys
import threading
import time
import wave
from itertools import pairwise

import numpy as np
from RealtimeSTT import AudioToTextRecorder

SECONDS, TAIL, CHUNK = 60.0, 3.0, 640  # 640 samples = 40 ms, the server's example chunk


def cg(name: str) -> str:
    try:
        return open(f"/sys/fs/cgroup/{name}").read()
    except OSError:
        return ""


def cpu_seconds() -> float:
    for line in cg("cpu.stat").splitlines():
        if line.startswith("usage_usec"):
            return int(line.split()[1]) / 1e6
    return 0.0


def voice_stops(audio: np.ndarray) -> list[float]:
    """Where the voice stops before a pause of at least 0.15 s, by loudness on 20 ms frames: the
    reference both services' finals are timed from."""
    frames = audio[: len(audio) // 320 * 320].astype(np.float64).reshape(-1, 320) / 32768
    loud = np.sqrt((frames**2).mean(axis=1)) > 0.01
    stops, quiet = [], 0
    for i, on in enumerate(loud):
        if on:
            if quiet >= 8 and i - quiet > 0:
                stops.append((i - quiet) * 0.02)
            quiet = 0
        else:
            quiet += 1
    if quiet >= 8:
        stops.append((len(loud) - quiet) * 0.02)
    return stops


def main(wav: str, out: str) -> None:
    with wave.open(wav) as w:
        clip = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    audio = np.concatenate([clip[: int(SECONDS * 16_000)], np.zeros(int(TAIL * 16_000), dtype="<i2")])
    events: list[tuple[str, float, str]] = []
    t0 = [None]

    def now() -> float:
        return time.monotonic() - t0[0] if t0[0] else 0.0

    kwargs = dict(KWARGS)
    kwargs.update(
        use_microphone=False,
        spinner=False,
        enable_realtime_transcription=True,
        on_realtime_transcription_update=lambda text: events.append(("grey", now(), text)),
        on_recording_start=lambda *a: events.append(("start", now(), "")),
        on_recording_stop=lambda *a: events.append(("stop", now(), "")),
    )
    t_load = time.monotonic()
    rec = AudioToTextRecorder(**kwargs)
    load_s = time.monotonic() - t_load
    done = threading.Event()

    def feed() -> None:
        t0[0] = time.monotonic()
        for n, i in enumerate(range(0, len(audio), CHUNK)):
            rec.feed_audio(audio[i : i + CHUNK].tobytes())
            lag = (n + 1) * CHUNK / 16_000 - (time.monotonic() - t0[0])
            if lag > 0:
                time.sleep(lag)
        done.set()

    c0 = cpu_seconds()
    finals = []

    def listen() -> None:  # rec.text() blocks until the next final, so it lives on its own thread
        while True:
            text = rec.text()
            finals.append((now(), text))

    threading.Thread(target=feed, daemon=True).start()
    threading.Thread(target=listen, daemon=True).start()
    done.wait()
    time.sleep(8)  # the last final, after the tail of silence
    wall = now()
    cores = (cpu_seconds() - c0) / wall if wall else 0.0

    stops = voice_stops(audio)
    lags = []
    for t, text in finals:
        before = [s for s in stops if s <= t]
        if text.strip() and before:
            lags.append(t - before[-1])
    greys = [t for kind, t, _ in events if kind == "grey"]
    # Each update was seen to fire its callback twice at once: count only distinct moments.
    gaps = [b - a for a, b in pairwise(greys) if 0.02 < b - a < 5]

    def pct(xs, p):
        return round(float(np.percentile(xs, p)), 2) if xs else None

    result = {
        "load_s": round(load_s, 1),
        "finals": len([f for f in finals if f[1].strip()]),
        "final_from_voice_stop_p50_s": pct(lags, 50),
        "final_from_voice_stop_p95_s": pct(lags, 95),
        "final_from_voice_stop_max_s": round(max(lags), 2) if lags else None,
        "grey_every_p50_s": pct(gaps, 50),
        "grey_every_p95_s": pct(gaps, 95),
        "cores_used": round(cores, 2),
        "memory_peak_gb": round(int(cg("memory.peak") or 0) / 2**30, 2),
        "text": " ".join(f[1].strip() for f in finals if f[1].strip()),
    }
    json.dump(result, open(out, "w"), indent=1)
    print(json.dumps({k: v for k, v in result.items() if k != "text"}))


KWARGS: dict = {}  # filled in below, from the installed version's own signature (see README.md)

if __name__ == "__main__":
    KWARGS.update(json.loads(open(sys.argv[3]).read()) if len(sys.argv) > 3 else {})
    main(sys.argv[1], sys.argv[2])
