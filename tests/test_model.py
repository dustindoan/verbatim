"""Against the real model. Skipped unless VERBATIM_MODEL_DIR holds its files (`parakeet/`, `silero/`),
as the image does at /models."""

import asyncio
import wave

import numpy as np
import pytest
from conftest import FIXTURES, KEY, model_dir, running
from liveclient import completed_text, read_wav, stream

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
