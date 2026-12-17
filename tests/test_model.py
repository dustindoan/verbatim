"""Against the real models. Skipped unless VERBATIM_MODEL_DIR holds their files (`parakeet/`, `silero/`,
`phonon/`), as the image does at /models."""

import asyncio
import re
import wave

import httpx
import numpy as np
import pytest
from conftest import FIXTURES, KEY, model_dir, running
from liveclient import completed_text, read_wav, stream

from verbatim.speak.numbers import spell
from verbatim.speak.respell import respell

pytestmark = [pytest.mark.model, pytest.mark.skipif(model_dir() is None, reason="VERBATIM_MODEL_DIR not set")]


def load(name: str) -> np.ndarray:
    with wave.open(str(FIXTURES / name)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768


@pytest.fixture(scope="module")
def engine():
    from verbatim.engine import Engine

    return Engine(model_dir(), threads=1)


def test_the_selftest_passes(engine):
    assert engine.selftest()


def test_it_hears_the_fixture_with_its_digits(engine):
    text = " ".join(w.text for w in engine.hear(load("pauses.wav")))
    assert "444-999-123" in text
    assert "prescribe amoxicillin" in text


def test_live_in_real_time():
    from verbatim.engine import Engine

    with running(lambda: Engine(model_dir(), 1)) as host:
        events = asyncio.run(stream(f"ws://{host}", KEY, read_wav(str(FIXTURES / "pauses.wav"))))
    text = completed_text(events)
    assert "444-999-123" in text
    assert "prescribe amoxicillin" in text
    assert any(e["type"].endswith("transcription.interim") for e in events)


def words(text: str) -> list[str]:
    """What was said, however it was written: "190" and "one hundred and ninety" are the same words."""
    return [w for w in re.findall(r"[a-z]+", spell(text).lower()) if w != "and"]


@pytest.fixture(scope="module")
def whole():
    from verbatim.engine import Engine

    with running(lambda: Engine(model_dir(), 1), make_voice=None, model_dir=model_dir()) as host:
        yield host


def say_and_hear(host: str, text: str, voice: str) -> str:
    headers = {"Authorization": f"Bearer {KEY}"}
    body = {"model": "phonon-31m-en", "input": text, "voice": voice}
    said = httpx.post(f"http://{host}/v1/audio/speech", json=body, headers=headers, timeout=60)
    said.raise_for_status()
    heard = httpx.post(
        f"http://{host}/v1/audio/transcriptions",
        data={"model": "parakeet-tdt-0.6b-v2"},
        files={"file": ("a.mp3", said.content, "audio/mpeg")},
        headers=headers,
        timeout=60,
    )
    return heard.json()["text"]


def test_every_voice_is_understood(whole):
    """The real voice speaks, and the real model writes down what it hears."""
    listed = httpx.get(f"http://{whole}/v1/audio/voices", headers={"Authorization": f"Bearer {KEY}"}).json()
    names = [v["id"] for v in listed["voices"]]
    assert len(names) == 42
    text = "The boat leaves at seven in the morning, so bring a warm coat and something to read."
    wrong = {name: heard for name in names if words(heard := say_and_hear(whole, text, name)) != words(text)}
    assert not wrong


@pytest.mark.parametrize(
    "text",
    [
        "Preheat the oven to 190 degrees.",
        "Bake it at 175 for 45 minutes.",
        "It costs $24.99.",
        "It weighs 250 grams.",
    ],
)
def test_numbers_are_said_as_written(whole, text):
    assert words(say_and_hear(whole, text, "hadley")) == words(text)


@pytest.mark.parametrize("text", ["OK, that's ok.", "C'mon, let's go and get 'em.", "WOW, this is IMPORTANT."])
def test_words_it_misreads_are_respelled(whole, text):
    assert words(say_and_hear(whole, text, "hadley")) == words(respell(text))
