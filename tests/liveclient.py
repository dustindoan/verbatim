"""A live client for tests and by hand: streams a 16 kHz mono WAV into /v1/realtime as a microphone
would, and records every event with when it came.

    uv run python tests/liveclient.py ws://127.0.0.1:8000 KEY tests/fixtures/pauses.wav [--speed 1] [--commit]
"""

import argparse
import asyncio
import base64
import json
import time
import wave

import websockets

CHUNK_SECONDS = 0.1


def read_wav(path: str) -> bytes:
    with wave.open(path) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16_000, 1, 2), f"{path}: need 16 kHz mono s16"
        return w.readframes(w.getnframes())


async def stream(
    url: str,
    key: str,
    pcm: bytes,
    speed: float = 1.0,
    commit: bool = False,
    tail_seconds: float = 1.5,
    wait_seconds: float = 15.0,
    model: str | None = "parakeet-tdt-0.6b-v2",
) -> list[dict]:
    """Returns the events, each with "_t": seconds since the first audio was sent."""
    query = "intent=transcription" + (f"&model={model}" if model else "")
    events: list[dict] = []
    t0 = None
    async with websockets.connect(
        f"{url}/v1/realtime?{query}", additional_headers={"Authorization": f"Bearer {key}"}, max_size=2**22
    ) as ws:
        events.append({**json.loads(await asyncio.wait_for(ws.recv(), 10)), "_t": 0.0})
        await ws.send(
            json.dumps(
                {
                    "type": "session.update",
                    "session": {
                        "type": "transcription",
                        "audio": {
                            "input": {
                                "format": {"type": "audio/pcm", "rate": 16_000},
                                "transcription": {"language": "en"},
                            }
                        },
                    },
                }
            )
        )
        t0 = time.monotonic()
        closed = asyncio.Event()

        async def read():
            try:
                async for raw in ws:
                    events.append({**json.loads(raw), "_t": round(time.monotonic() - t0, 3)})
            except websockets.ConnectionClosed:
                pass
            closed.set()

        reader = asyncio.create_task(read())
        chunk = int(16_000 * 2 * CHUNK_SECONDS)
        pcm = pcm + b"\x00" * int(16_000 * 2 * tail_seconds)
        for n, i in enumerate(range(0, len(pcm), chunk)):
            await ws.send(
                json.dumps(
                    {"type": "input_audio_buffer.append", "audio": base64.b64encode(pcm[i : i + chunk]).decode()}
                )
            )
            lag = (n + 1) * CHUNK_SECONDS / speed - (time.monotonic() - t0)
            if lag > 0:
                await asyncio.sleep(lag)
        if commit:
            await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline and not closed.is_set():
            if settled(events):
                break
            await asyncio.sleep(0.1)
        reader.cancel()
    return events


def settled(events: list[dict]) -> bool:
    """Every item that started speaking has completed."""
    started = {e["item_id"] for e in events if e["type"] == "input_audio_buffer.speech_started"}
    done = {e["item_id"] for e in events if e["type"].endswith("input_audio_transcription.completed")}
    return bool(started) and started <= done


def completed_text(events: list[dict]) -> str:
    order = [e["item_id"] for e in events if e["type"] == "input_audio_buffer.speech_started"]
    done = {e["item_id"]: e["transcript"] for e in events if e["type"].endswith("input_audio_transcription.completed")}
    return " ".join(done[i] for i in order if done.get(i))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("key")
    ap.add_argument("wav")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--commit", action="store_true")
    a = ap.parse_args()
    evs = asyncio.run(stream(a.url, a.key, read_wav(a.wav), a.speed, a.commit))
    for e in evs:
        if e["type"] != "input_audio_buffer.append":
            detail = e.get("transcript", e.get("error", ""))
            print(f"{e['_t']:7.2f}  {e['type']:<60} {e.get('item_id', '')[-6:]}  {detail}")
    print("COMPLETED:", completed_text(evs))
