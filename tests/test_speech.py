"""Speech, end to end against a real server, with a stand-in for Phonon (fakes.py)."""

import asyncio
import io
import logging
import time
import wave
from pathlib import Path

import av
import httpx
import pytest
from conftest import KEY, running
from fakes import FakeEngine, FakePhonon, tone, wav

from verbatim.app import SAY
from verbatim.speak import voice as voice_module
from verbatim.speak.formats import encoded
from verbatim.speak.voice import Voice
from verbatim.words import Word


class GoodEars(FakeEngine):
    """Hears the voice's own check as it should be, and tones as ever."""

    def hear(self, audio, offset=0.0):
        words = super().hear(audio, offset)
        return [Word(SAY.upper(), 0, 1)] if 31_900 < len(audio) <= 32_000 else words  # the stand-in's 2 s


@pytest.fixture
def folder(tmp_path) -> Path:
    """The model folder as the image has it, as far as this code looks into it."""
    (tmp_path / "voices").mkdir()
    for name in ("hadley", "old-mortlake"):
        (tmp_path / "voices" / f"{name}.safetensors").touch()
    return tmp_path


@pytest.fixture
def asked() -> list[dict]:
    return []


@pytest.fixture
def make_voice(folder, asked):
    return lambda: Voice(folder, load=lambda folder, threads: FakePhonon(asked))


@pytest.fixture
def server(make_voice):
    with running(GoodEars, make_voice=make_voice) as host:
        yield host


def say(host: str, text: str = "Hello there.", headers: dict | None = None, **fields) -> httpx.Response:
    return httpx.post(
        f"http://{host}/v1/audio/speech",
        json={"model": "phonon-31m-en", "input": text, "voice": "hadley", **fields},
        headers={"Authorization": f"Bearer {KEY}"} if headers is None else headers,
        timeout=30,
    )


def loads(asked: list[dict]) -> int:
    return sum("loaded" in a for a in asked)


def code(r: httpx.Response) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


def until(what, seconds: float = 15):
    deadline = time.monotonic() + seconds
    while not (got := what()):
        assert time.monotonic() < deadline, "it never happened"
        time.sleep(0.05)
    return got


def seconds(data: bytes) -> float:
    with av.open(io.BytesIO(data)) as f:
        return sum(frame.samples / frame.sample_rate for frame in f.decode(audio=0))


# ── The contract ─────────────────────────────────────────────────────────────────────────────────


def test_every_format_holds_all_of_the_speech(server):
    mp3 = say(server)  # what a caller gets who names no format
    assert (mp3.status_code, mp3.headers["content-type"]) == (200, "audio/mpeg")
    assert seconds(mp3.content) == pytest.approx(2, abs=0.1)

    whole = say(server, response_format="wav")
    assert whole.headers["content-type"] == "audio/wav"
    with wave.open(io.BytesIO(whole.content)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()) == (24_000, 1, 2, 48_000)
        samples = w.readframes(48_000)

    bare = say(server, response_format="pcm")
    assert bare.headers["content-type"] == "audio/pcm"
    assert bare.content == samples


def test_it_is_given_words_and_a_voice_it_knows(server, asked):
    assert say(server, "OK, heat it to 190°C, ok?", voice="old-mortlake").status_code == 200
    last = asked[-1]
    assert (last["text"], last["voice"]) == (
        "Okay, heat it to one hundred and ninety degrees Celsius, okay?",
        "old-mortlake",
    )
    without_voice = {"model": "phonon-31m-en", "input": "Hello."}
    url, auth = f"http://{server}/v1/audio/speech", {"Authorization": f"Bearer {KEY}"}
    assert httpx.post(url, json=without_voice, headers=auth).status_code == 200
    assert asked[-1]["voice"] == "hadley"


def test_the_voices_are_listed(server, auth):
    url = f"http://{server}/v1/audio/voices"
    assert httpx.get(url).status_code == 401
    assert httpx.get(url, headers=auth).json() == {
        "voices": [{"id": "hadley", "name": "Hadley"}, {"id": "old-mortlake", "name": "Old Mortlake"}]
    }


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"model": "tts-1"}, (400, "model_not_found")),
        ({"voice": "alloy"}, (400, "voice_not_found")),
        ({"voice": "http://127.0.0.1/voice.wav"}, (400, "voice_not_found")),
        ({"voice": "hf://someone/repo/voice.safetensors"}, (400, "voice_not_found")),
        ({"voice": ["hadley"]}, (400, "voice_not_found")),
        ({"input": ""}, (400, "invalid_request")),
        ({"input": "👍 …"}, (400, "invalid_request")),
        ({"input": 7}, (400, "invalid_request")),
        ({"input": "a" * 4097}, (400, "text_too_long")),
        ({"input": "a" * 70_000}, (413, "text_too_long")),
        ({"response_format": "opus"}, (400, "unsupported_response_format")),
        ({"response_format": ["mp3"]}, (400, "unsupported_response_format")),
        ({"speed": 1.5}, (400, "unsupported_speed")),
        ({"stream_format": "sse"}, (400, "unsupported_stream_format")),
    ],
)
def test_what_is_refused_never_reaches_the_voice(server, asked, fields, expected):
    before = len(asked)
    body = {"text": "Hello."} | {"text": fields.pop("input")} if "input" in fields else {"text": "Hello."}
    assert code(say(server, **body, **fields)) == expected
    assert len(asked) == before


def test_a_wrong_key_and_a_body_that_is_not_an_object(server, auth):
    assert code(say(server, headers={})) == (401, "invalid_api_key")
    assert code(say(server, headers={"Authorization": "Bearer wrong"})) == (401, "invalid_api_key")
    url = f"http://{server}/v1/audio/speech"
    for body in (b"not json", b"[]", b"\xff\xfe", b""):
        assert code(httpx.post(url, content=body, headers=auth)) == (400, "invalid_request")


# ── Taking turns, and hanging up ─────────────────────────────────────────────────────────────────


def test_hanging_up_stops_the_speaking_and_lets_the_next_one_in(server, asked, auth):
    body = {"model": "phonon-31m-en", "input": "Go on without end.", "response_format": "pcm"}
    with httpx.stream("POST", f"http://{server}/v1/audio/speech", json=body, headers=auth) as r:
        next(r.iter_bytes())
    until(lambda: "closed_after" in asked[-1])
    assert asked[-1]["closed_after"] < 1000
    assert say(server).status_code == 200


def test_over_the_queue_a_caller_is_told_to_come_back(make_voice, auth):
    body = {"model": "phonon-31m-en", "input": "Go on without end.", "response_format": "pcm"}
    with running(GoodEars, make_voice=make_voice, max_queued_speech=1) as host:
        with httpx.stream("POST", f"http://{host}/v1/audio/speech", json=body, headers=auth) as r:
            pieces = r.iter_bytes()  # held on to: letting it go hangs up
            next(pieces)
            busy = say(host)
            assert code(busy) == (503, "server_busy")
            assert busy.headers["retry-after"] == "5"
        until(lambda: say(host).status_code == 200)


# ── When the voice fails ─────────────────────────────────────────────────────────────────────────


def healthy(host: str) -> bool:
    return httpx.get(f"http://{host}/healthz").status_code == 200


@pytest.mark.parametrize("text", ["Now fail at once.", "Now panic."])
def test_a_voice_that_breaks_is_loaded_again_and_hearing_goes_on_without_it(server, asked, auth, text):
    assert code(say(server, text)) == (500, "speech_failed")
    until(lambda: not healthy(server))
    health = httpx.get(f"http://{server}/healthz").json()
    assert health == {"status": "starting", "hearing": True, "speaking": False}
    refused = say(server)
    assert code(refused) == (503, "not_ready")
    assert refused.headers["retry-after"] == "5"
    clip = {"file": ("a.wav", wav(tone([(0.3, 0.3)], 1)), "audio/wav")}
    url, model = f"http://{server}/v1/audio/transcriptions", {"model": "parakeet-tdt-0.6b-v2"}
    assert httpx.post(url, data=model, files=clip, headers=auth).status_code == 200
    until(lambda: healthy(server))
    assert say(server).status_code == 200
    assert loads(asked) == 2


@pytest.mark.parametrize("to", ["mp3", "pcm"])
def test_a_clip_cut_off_halfway_is_an_error_to_the_caller_not_a_short_clip(server, to):
    with pytest.raises(httpx.RemoteProtocolError):
        say(server, "Now fail halfway.", response_format=to)


def test_a_wav_cut_off_halfway_is_an_error_too(server):
    assert code(say(server, "Now fail halfway.", response_format="wav")) == (500, "speech_failed")


def test_a_voice_that_hangs_is_left_behind_for_a_new_one(make_voice, asked, monkeypatch):
    monkeypatch.setattr(voice_module, "SILENT_SECONDS", 0.5)
    with running(GoodEars, make_voice=make_voice) as host:
        assert code(say(host, "Now stay silent.")) == (500, "speech_failed")
        until(lambda: healthy(host))
        assert loads(asked) == 2
        assert say(host).status_code == 200


@pytest.mark.parametrize("text", ["Please refuse.", "Please say nothing."])
def test_no_audio_is_an_error_and_the_voice_carries_on(server, asked, text):
    assert code(say(server, text)) == (500, "speech_failed")
    assert say(server).status_code == 200
    assert loads(asked) == 1


def test_a_voice_that_does_not_say_what_it_is_given_is_never_used(make_voice, asked):
    with running(FakeEngine, wait_ready=False, make_voice=make_voice) as host:  # hears a tone, not words
        until(lambda: loads(asked) == 2)
        assert not healthy(host)
        assert code(say(host)) == (503, "not_ready")


def test_a_voice_that_will_not_load_is_tried_again(folder, asked):
    def load(folder, threads):
        if not asked:
            asked.append({"loaded": False})
            raise OSError("no such file")
        return FakePhonon(asked)

    with running(GoodEars, make_voice=lambda: Voice(folder, load=load)) as host:
        assert say(host).status_code == 200


def test_the_log_never_holds_the_text(server, caplog):
    with caplog.at_level(logging.DEBUG):
        assert say(server, "My secret is marmalade.").status_code == 200
        say(server, "Please refuse my marmalade.")
        for how in ("fail at once", "panic"):
            caplog.clear() if how == "panic" else None
            until(lambda: healthy(server))
            say(server, f"Marmalade, then {how}.")
            until(lambda: "the voice stopped" in caplog.text)
            assert "marmalade" not in caplog.text.lower()


def test_what_the_log_does_hold(server, caplog):
    with caplog.at_level(logging.INFO):
        assert say(server, "My secret is marmalade.").status_code == 200
    assert "spoke chars=23 audio_s=2.0" in caplog.text


# ── Formats ──────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("size", [1, 7, 333, 4096, 100_000])
def test_pieces_of_any_size_make_the_same_mp3(size):
    pcm = (tone([(0.1, 0.5)], 0.7) * 32767).astype("<i2").tobytes()

    async def pieces():
        for i in range(0, len(pcm), size):
            yield pcm[i : i + size]

    async def whole() -> bytes:
        return b"".join([b async for b in encoded("mp3", pieces())])

    data = asyncio.run(whole())
    assert seconds(data) == pytest.approx(len(pcm) / 48_000, abs=0.08)
