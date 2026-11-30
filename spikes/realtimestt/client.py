"""Stream a 16 kHz mono WAV, in real time, to verbatim or RealtimeSTT's FastAPI server; log every event.
python client.py verbatim|rtstt ws://host:port KEY clip.wav out.json [--cgroup DIR]"""

import argparse
import asyncio
import base64
import json
import struct
import time
import wave

import websockets

ap = argparse.ArgumentParser()
ap.add_argument("service")
ap.add_argument("url")
ap.add_argument("key")
ap.add_argument("wav")
ap.add_argument("out")
ap.add_argument("--cgroup")
a = ap.parse_args()
w = wave.open(a.wav)
assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)
speech = w.readframes(w.getnframes())
SECS = len(speech) / 32000
pcm = speech + b"\0" * 32000 * 3
STEP = 1280  # 40 ms


def cg(f):
    return open(f"{a.cgroup}/{f}").read() if a.cgroup else ""


def cpu():
    return next(
        (int(line.split()[1]) / 1e6 for line in cg("cpu.stat").splitlines() if line.startswith("usage_usec")), None
    )


def anon():
    return next((int(line.split()[1]) for line in cg("memory.stat").splitlines() if line.startswith("anon ")), 0)


async def main():
    ev, peak = [], [0]
    if a.service == "verbatim":
        url, hdr = (
            a.url + "/v1/realtime?intent=transcription&model=parakeet-tdt-0.6b-v2",
            {"Authorization": f"Bearer {a.key}"},
        )
    else:
        url, hdr = a.url + "/ws/transcribe", {}
    async with websockets.connect(url, additional_headers=hdr, max_size=1 << 24) as ws:
        if a.service == "verbatim":
            await ws.recv()
            await ws.send(
                json.dumps({"type": "session.update", "session": {"audio": {"input": {"format": {"rate": 16000}}}}})
            )
        else:
            while json.loads(await ws.recv())["type"] != "ready":
                pass
            await ws.send(json.dumps({"type": "start"}))
        t0 = time.monotonic()
        c0 = cpu()
        cores = [None]

        async def read():
            async for raw in ws:
                e = json.loads(raw)
                t = time.monotonic() - t0
                k = e["type"]
                if k.endswith("transcription.interim"):
                    ev.append((t, "grey", e["item_id"], e["transcript"]))
                elif k.endswith("transcription.completed"):
                    ev.append((t, "final", e["item_id"], e["transcript"]))
                elif k == "realtime":
                    ev.append((t, "grey", str(e["segmentId"]), e["text"]))
                elif k == "final":
                    ev.append((t, "final", str(e["segmentId"]), e["text"]))
                elif k in ("error", "warning"):
                    ev.append((t, k, "", json.dumps(e)[:300]))

        r = asyncio.create_task(read())
        for n, i in enumerate(range(0, len(pcm), STEP)):
            c = pcm[i : i + STEP]
            if a.service == "verbatim":
                await ws.send(json.dumps({"type": "input_audio_buffer.append", "audio": base64.b64encode(c).decode()}))
            else:
                m = json.dumps(
                    {"sampleRate": 16000, "channels": 1, "format": "pcm_s16le", "frames": len(c) // 2}
                ).encode()
                await ws.send(struct.pack("<I", len(m)) + m + c)
            peak[0] = max(peak[0], anon())
            if cores[0] is None and time.monotonic() - t0 >= SECS and c0 is not None:
                cores[0] = (cpu() - c0) / (time.monotonic() - t0)
            lag = (n + 1) * 0.04 - (time.monotonic() - t0)
            if lag > 0:
                await asyncio.sleep(lag)
        await asyncio.sleep(15)
        r.cancel()
    json.dump(
        {"service": a.service, "secs": SECS, "cores": cores[0], "anon_peak_mb": peak[0] / 2**20, "events": ev},
        open(a.out, "w"),
    )
    print(
        a.service,
        "events",
        len(ev),
        "finals",
        sum(e[1] == "final" for e in ev),
        "cores",
        cores[0],
        "anon_mb",
        round(peak[0] / 2**20),
        "problems",
        [e[3][:160] for e in ev if e[1] in ("error", "warning")][:3],
    )


asyncio.run(main())
