"""SPIKE: k people dictating into a running verbatim at once, each streaming the same clip from its
own point in real time, without stopping. One JSON line per k: how soon words settle after a pause,
how often grey text updates, and how much of the text is lost or changed under load. It answers a
question; it is not a test. See README.md here.

    python load.py ws://127.0.0.1:18080 KEY live.wav --talkers 1,2,3,4,6 --seconds 60
"""

import argparse
import asyncio
import base64
import json
import time
import wave

import numpy as np
import websockets

CHUNK = 0.1  # seconds of audio per append, as a browser mic would send
# "Final" is counted from when the voice stopped (the cut). The 27th counted from pause detection, 0.5 s
# later: add that to its figures to compare. The first two tables in README.md used that measure.


def cpu_seconds(cgroup: str | None) -> float | None:
    """The service container's CPU time so far, from its cgroup (mounted read-only into this one)."""
    if not cgroup:
        return None
    for line in open(f"{cgroup}/cpu.stat"):
        if line.startswith("usage_usec"):
            return int(line.split()[1]) / 1e6
    return None


def pct(xs: list[float], p: float) -> float | None:
    return round(float(np.percentile(xs, p)), 2) if xs else None


async def talker(url: str, key: str, clip: np.ndarray, offset: float, seconds: float, stagger: float) -> dict:
    await asyncio.sleep(stagger)
    start = int(offset * 16_000) % len(clip)
    audio = np.roll(clip, -start)[: int(seconds * 16_000)]
    pcm = audio.astype("<i2").tobytes() + b"\0" * 16_000 * 2 * 2  # 2 s of silence to let the end settle
    events: list[tuple[float, dict]] = []
    async with websockets.connect(
        f"{url}/v1/realtime?intent=transcription&model=parakeet-tdt-0.6b-v2",
        additional_headers={"Authorization": f"Bearer {key}"},
        max_size=1 << 22,
    ) as ws:
        first = json.loads(await ws.recv())
        if first["type"] == "error":
            return {"busy": True}
        await ws.send(
            json.dumps({"type": "session.update", "session": {"audio": {"input": {"format": {"rate": 16_000}}}}})
        )
        t0 = time.monotonic()

        async def read() -> None:
            try:
                async for raw in ws:
                    events.append((time.monotonic() - t0, json.loads(raw)))
            except websockets.ConnectionClosed:
                pass

        reader = asyncio.create_task(read())
        step = int(16_000 * 2 * CHUNK)
        for n, i in enumerate(range(0, len(pcm), step)):
            await ws.send(
                json.dumps({"type": "input_audio_buffer.append", "audio": base64.b64encode(pcm[i : i + step]).decode()})
            )
            lag = (n + 1) * CHUNK - (time.monotonic() - t0)
            if lag > 0:
                await asyncio.sleep(lag)
        sent = time.monotonic() - t0
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            started = {e["item_id"] for _, e in events if e["type"] == "input_audio_buffer.speech_started"}
            done = {e["item_id"] for _, e in events if e["type"].endswith("transcription.completed")}
            if started <= done:
                break
            await asyncio.sleep(0.1)
        drain = time.monotonic() - t0 - sent
        reader.cancel()

    cut_at = {
        e["item_id"]: e["audio_end_ms"] / 1000 for _, e in events if e["type"] == "input_audio_buffer.speech_stopped"
    }
    finals, final_at, gaps, text = [], [], [], []
    last_interim: dict[str, float] = {}
    for t, e in events:
        if e["type"].endswith("transcription.interim"):
            if e["item_id"] in last_interim:
                gaps.append(t - last_interim[e["item_id"]])
            last_interim[e["item_id"]] = t
        elif e["type"].endswith("transcription.completed"):
            text.append(e["transcript"])
            if e["item_id"] in cut_at:
                finals.append(t - cut_at[e["item_id"]])
                final_at.append(t)
    return {"busy": False, "finals": finals, "final_at": final_at, "gaps": gaps, "text": " ".join(text), "drain": drain}


async def run(url: str, key: str, clip: np.ndarray, k: int, seconds: float) -> dict:
    results = await asyncio.gather(
        *(talker(url, key, clip, offset=i * 13.7, seconds=seconds, stagger=i * 0.37) for i in range(k))
    )
    ok = [r for r in results if not r["busy"]]
    finals = [x for r in ok for x in r["finals"]]
    last_third = [x for r in ok for x, at in zip(r["finals"], r["final_at"], strict=True) if at > 2 * seconds / 3]
    gaps = [x for r in ok for x in r["gaps"]]
    return {
        "talkers": k,
        "busy": len(results) - len(ok),
        "seconds": seconds,
        "finals": len(finals),
        "final_p50_s": pct(finals, 50),
        "final_p95_s": pct(finals, 95),
        "final_max_s": round(max(finals), 2) if finals else None,
        "final_last_third_p95_s": pct(last_third, 95),
        "interim_every_p50_s": pct(gaps, 50),
        "interim_every_p95_s": pct(gaps, 95),
        "drain_max_s": round(max(r["drain"] for r in ok), 2) if ok else None,
        "words": [len(r["text"].split()) for r in ok],
        "talker0_text": ok[0]["text"] if ok else "",
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("key")
    ap.add_argument("wav")
    ap.add_argument("--talkers", default="1,2,3,4,6")
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--cgroup", help="the service container's cgroup directory, for cores used")
    a = ap.parse_args()
    with wave.open(a.wav) as w:
        clip = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    for k in (int(x) for x in a.talkers.split(",")):
        c0, t0 = cpu_seconds(a.cgroup), time.monotonic()
        result = asyncio.run(run(a.url, a.key, clip, k, a.seconds))
        c1, t1 = cpu_seconds(a.cgroup), time.monotonic()
        if c0 is not None:
            result["cores_used"] = round((c1 - c0) / (t1 - t0), 2)
        print(json.dumps(result), flush=True)
        time.sleep(5)


if __name__ == "__main__":
    main()
