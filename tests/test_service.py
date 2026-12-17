"""The contract, end to end against a real server, with the fake engine in place of the model."""

import asyncio
import base64
import json

import httpx
import numpy as np
import pytest
import websockets
from conftest import KEY, running
from fakes import FakeEngine, pcm16, tone, wav
from liveclient import completed_text, settled, stream

from verbatim.words import join

MODEL = "parakeet-tdt-0.6b-v2"


def whole(audio: np.ndarray) -> list[str]:
    return [x.text for x in FakeEngine().hear(audio)]


def post(host: str, data: bytes | None, headers: dict | None = None, **fields) -> httpx.Response:
    files = {"file": ("a.wav", data, "audio/wav")} if data is not None else None
    return httpx.post(
        f"http://{host}/v1/audio/transcriptions",
        data={"model": MODEL, **fields},
        files=files,
        headers={"Authorization": f"Bearer {KEY}"} if headers is None else headers,
        timeout=30,
    )


def code(r: httpx.Response) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


# ── HTTP ─────────────────────────────────────────────────────────────────────────────────────────


def test_health_and_models(fake_server, auth):
    ok = {"status": "ok", "model": MODEL, "hearing": True, "speaking": True}
    assert httpx.get(f"http://{fake_server}/healthz").json() == ok
    assert httpx.get(f"http://{fake_server}/v1/models").status_code == 401
    listed = httpx.get(f"http://{fake_server}/v1/models", headers=auth).json()["data"]
    assert [m["id"] for m in listed] == [MODEL, "phonon-31m-en"]


def test_a_whole_clip_in_both_formats(fake_server):
    audio = tone([(0.3, 0.3), (0.8, 0.3)], 1.5)
    assert post(fake_server, wav(audio)).json() == {"text": " ".join(whole(audio))}
    r = post(fake_server, wav(audio), response_format="text")
    assert r.headers["content-type"].startswith("text/plain")
    assert r.text == " ".join(whole(audio))


def test_a_long_clip_is_heard_in_pieces_and_loses_nothing(fake_server):
    spans = [(t, 0.3) for t in np.arange(0.5, 70, 0.5)]  # 70 s of words, a pause between each
    audio = tone(spans, 71)
    assert post(fake_server, wav(audio)).json()["text"].split() == whole(audio)


@pytest.mark.parametrize(
    ("fields", "data", "expected"),
    [
        ({"model": "whisper-1"}, b"x", (400, "model_not_found")),
        ({"language": "fr"}, b"x", (400, "unsupported_language")),
        ({"response_format": "srt"}, b"x", (400, "unsupported_response_format")),
        ({}, None, (400, "invalid_request")),
        ({}, b"not audio" * 100, (400, "invalid_audio")),
    ],
)
def test_bad_requests(fake_server, fields, data, expected):
    assert code(post(fake_server, data, **fields)) == expected


def test_wrong_key_and_oversized_file(fake_server):
    assert code(post(fake_server, b"x", headers={"Authorization": "Bearer nope"})) == (401, "invalid_api_key")
    assert code(post(fake_server, b"\0" * (26 * 1024 * 1024))) == (413, "file_too_large")


def test_busy_and_not_ready():
    with running(FakeEngine, max_queued_clips=0) as host:
        r = post(host, wav(tone([(0.3, 0.3)], 1)))
        assert code(r) == (503, "server_busy") and r.headers["retry-after"]
    with running(lambda: FakeEngine(ok=False), wait_ready=False) as host:
        assert httpx.get(f"http://{host}/healthz").status_code == 503
        assert code(post(host, wav(tone([(0.3, 0.3)], 1)))) == (503, "not_ready")


# ── live ─────────────────────────────────────────────────────────────────────────────────────────


def live(host: str, audio: np.ndarray, **kw) -> list[dict]:
    return asyncio.run(stream(f"ws://{host}", KEY, pcm16(audio), speed=kw.pop("speed", 4), **kw))


def items(events: list[dict]) -> list[str]:
    order = [e["item_id"] for e in events if e["type"] == "input_audio_buffer.speech_started"]
    done = {e["item_id"]: e["transcript"] for e in events if e["type"].endswith("transcription.completed")}
    return [done[i] for i in order if i in done]


def test_two_phrases_are_two_items_with_their_events_in_order(fake_server):
    # The fake separates words only by a whole silent 80 ms frame; 0.2 s gaps are short of a pause.
    a = [(0.3, 0.3), (0.8, 0.3), (1.3, 0.3), (1.8, 0.3)]
    b = [(3.8, 0.3), (4.3, 0.3), (4.8, 0.3)]
    audio = tone(a + b, 5.5)
    events = live(fake_server, audio)
    got = items(events)
    words = whole(audio)
    assert got == [" ".join(words[:4]), " ".join(words[4:])]
    first = [e["type"] for e in events if e.get("item_id") == events[2]["item_id"]]
    assert first[0] == "input_audio_buffer.speech_started"
    assert first[-3:] == [
        "input_audio_buffer.speech_stopped",
        "input_audio_buffer.committed",
        "conversation.item.input_audio_transcription.completed",
    ]
    assert "conversation.item.input_audio_transcription.interim" in first


@pytest.mark.parametrize("quiet_moment", [True, False])
def test_long_speech_is_cut_without_losing_or_repeating_a_word(fake_server, quiet_moment):
    # 20 s without a pause: words 0.18 s apart, too short to cut in. With `quiet_moment`, one gap of
    # 0.35 s at 9 s (still short of a 0.5 s pause) gives the window a place to cut; without it, the
    # cut falls back to settled words.
    spans = [(t, 0.3) for t in np.arange(0.2, 20, 0.48)]
    if quiet_moment:
        spans = [(t + (0.17 if t > 9 else 0), d) for t, d in spans]
    audio = tone(spans, 21)
    events = live(fake_server, audio, speed=2)
    got = " ".join(items(events)).split()
    assert len(items(events)) >= 2
    assert settled(events)  # every item that started completed, though the audio just stops
    assert got == whole(audio)


def test_a_short_pause_cuts_after_speech_has_gone_on(fake_server):
    # A 0.7 s pause: speech resumes before two hearings past the pause come back, as on the NUC.
    a = [(t, 0.3) for t in np.arange(0.3, 4.0, 0.48)]
    b = [(t, 0.3) for t in np.arange(4.7, 8.0, 0.48)]  # 0.74 s after the last word of a
    audio = tone(a + b, 9.0)
    events = live(fake_server, audio, speed=1)
    assert settled(events)
    assert " ".join(items(events)).split() == whole(audio)
    assert len(items(events)) == 2


def test_commit_settles_at_once(fake_server):
    audio = tone([(0.3, 0.3), (0.7, 0.3)], 1.1)
    events = live(fake_server, audio, commit=True, tail_seconds=0)
    assert completed_text(events) == " ".join(whole(audio))


async def session(host: str, key: str = KEY, query: str = f"intent=transcription&model={MODEL}"):
    return await websockets.connect(
        f"ws://{host}/v1/realtime?{query}", additional_headers={"Authorization": f"Bearer {key}"}
    )


async def recv(ws, timeout: float = 5.0) -> dict:
    return json.loads(await asyncio.wait_for(ws.recv(), timeout))


def test_clear_drops_the_item(fake_server):
    async def go():
        ws = await session(fake_server)
        await recv(ws)
        audio = pcm16(tone([(0.1, 0.3), (0.5, 0.3)], 1.0))
        await ws.send(
            json.dumps({"type": "session.update", "session": {"audio": {"input": {"format": {"rate": 16000}}}}})
        )
        await ws.send(json.dumps({"type": "input_audio_buffer.append", "audio": base64.b64encode(audio).decode()}))
        await ws.send(json.dumps({"type": "input_audio_buffer.clear"}))
        await ws.send(
            json.dumps({"type": "input_audio_buffer.append", "audio": base64.b64encode(b"\0" * 64000).decode()})
        )
        seen = []
        while True:
            try:
                seen.append((await recv(ws, 2))["type"])
            except TimeoutError:
                break
        await ws.close()
        return seen

    seen = asyncio.run(go())
    assert "input_audio_buffer.cleared" in seen
    assert not any(t.endswith("transcription.completed") for t in seen)


def test_bad_events_get_an_error_and_the_session_goes_on(fake_server):
    async def go():
        ws = await session(fake_server)
        await recv(ws)
        out = []
        for event in [
            {"type": "nope"},
            {"type": "input_audio_buffer.append", "audio": "@@@"},
            {"type": "session.update", "session": {"audio": {"input": {"transcription": {"model": "x"}}}}},
            {"type": "session.update", "session": {"audio": {"input": {"transcription": {"language": "fr"}}}}},
            {"type": "session.update", "session": {"audio": {"input": {"format": {"rate": 16000}}}}},
        ]:
            await ws.send(json.dumps(event))
            out.append(await recv(ws))
        await ws.close()
        return out

    out = asyncio.run(go())
    assert [e.get("error", {}).get("code") for e in out[:4]] == [
        "invalid_event",
        "invalid_event",
        "model_not_found",
        "unsupported_language",
    ]
    assert out[4]["type"] == "session.updated"
    assert out[4]["session"]["audio"]["input"]["format"]["rate"] == 16000


def test_the_handshake_is_refused_before_the_upgrade(fake_server):
    async def status(**kw) -> int:
        try:
            ws = await session(fake_server, **kw)
        except websockets.exceptions.InvalidStatus as e:
            return e.response.status_code
        await ws.close()
        return 101

    assert asyncio.run(status(key="wrong")) == 401
    assert asyncio.run(status(query="intent=transcription&model=whisper-1")) == 400
    assert asyncio.run(status(query="intent=conversation")) == 400
    assert asyncio.run(status()) == 101


def test_over_the_live_cap_is_told_busy():
    async def go(host):
        first = await session(host)
        await recv(first)
        second = await session(host)
        busy = await recv(second)
        with pytest.raises(websockets.ConnectionClosed) as closed:
            await recv(second)
        await first.close()
        return busy, closed.value.rcvd.code

    with running(FakeEngine, max_live_sessions=1) as host:
        busy, close_code = asyncio.run(go(host))
    assert busy["error"]["code"] == "server_busy"
    assert close_code == 1013


def test_an_idle_session_expires():
    async def go(host):
        ws = await session(host)
        created = await recv(ws)
        expired = await recv(ws, timeout=5)
        with pytest.raises(websockets.ConnectionClosed):
            await recv(ws)
        return created, expired

    with running(FakeEngine, idle_seconds=1.0) as host:
        created, expired = asyncio.run(go(host))
    assert created["type"] == "session.created"
    assert expired["error"]["code"] == "session_expired"


def test_the_fake_is_faithful_to_its_own_rules():
    audio = tone([(0.3, 0.3), (1.0, 0.3)], 2.0)
    assert join(FakeEngine().hear(audio)).split() == ["w24", "w96"]


def test_a_blip_too_short_to_be_speech_is_no_item(fake_server):
    # Under 0.2 s of sound, then silence: no speech_started, nothing heard.
    audio = tone([(0.5, 0.1)], 2.0)
    events = live(fake_server, audio, wait_seconds=2)
    assert not any(e["type"] == "input_audio_buffer.speech_started" for e in events)
