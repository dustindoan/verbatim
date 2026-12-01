# ruff: noqa: E402, E501
"""Drive verbatim live from a clip in real time and log events, with each item's cut time (audio_end_ms). python live2.py url key clip out --offset S"""

import argparse
import asyncio
import base64
import json
import time
import wave

import websockets

ap = argparse.ArgumentParser()
ap.add_argument("url")
ap.add_argument("key")
ap.add_argument("wav")
ap.add_argument("out")
ap.add_argument("--offset", type=float, default=0)
a = ap.parse_args()
w = wave.open(a.wav)
raw = w.readframes(w.getnframes())
import numpy as np

x = np.frombuffer(raw, "<i2")
x = np.roll(x, -int(a.offset * 16000))
pcm = x.tobytes() + b"\0" * 96000


async def main():
    ev = []
    async with websockets.connect(
        a.url + "/v1/realtime?intent=transcription&model=parakeet-tdt-0.6b-v2",
        additional_headers={"Authorization": "Bearer " + a.key},
        max_size=1 << 24,
    ) as ws:
        await ws.recv()
        await ws.send(
            json.dumps({"type": "session.update", "session": {"audio": {"input": {"format": {"rate": 16000}}}}})
        )
        t0 = time.monotonic()

        async def rd():
            async for r in ws:
                e = json.loads(r)
                t = round(time.monotonic() - t0, 3)
                k = e["type"]
                if k.endswith("transcription.interim"):
                    ev.append((t, "grey", e["item_id"], e["transcript"]))
                elif k.endswith("transcription.completed"):
                    ev.append((t, "final", e["item_id"], e["transcript"]))
                elif k.endswith("speech_stopped"):
                    ev.append((t, "stop", e["item_id"], e["audio_end_ms"] / 1000))

        task = asyncio.create_task(rd())
        for n, i in enumerate(range(0, len(pcm), 1280)):
            await ws.send(
                json.dumps({"type": "input_audio_buffer.append", "audio": base64.b64encode(pcm[i : i + 1280]).decode()})
            )
            lag = (n + 1) * 0.04 - (time.monotonic() - t0)
            if lag > 0:
                await asyncio.sleep(lag)
        await asyncio.sleep(8)
        task.cancel()
    json.dump({"events": ev}, open(a.out, "w"))


asyncio.run(main())
