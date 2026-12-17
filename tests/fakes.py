"""A stand-in for the model, so the service can be tested without it. "Speech" is a tone; each burst of
tone is a word, named by when it starts (w240 starts at 2.40 s), and loudness stands in for the VAD.
Because a word's name is its time, a live transcript can be checked against the whole clip exactly:
no word may be lost at a cut, or heard twice."""

import io
import time
import wave

import numpy as np

from verbatim.config import RATE
from verbatim.vad import FRAME
from verbatim.words import Word

GRID = int(0.08 * RATE)
LOUD = 0.01


def tone(spans: list[tuple[float, float]], total: float) -> np.ndarray:
    """`total` seconds of silence with a 440 Hz tone over each (start, length)."""
    audio = np.zeros(int(total * RATE), dtype=np.float32)
    for start, length in spans:
        a, b = int(start * RATE), int((start + length) * RATE)
        audio[a:b] = 0.3 * np.sin(2 * np.pi * 440 * np.arange(b - a) / RATE)
    return audio


def pcm16(audio: np.ndarray) -> bytes:
    return (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()


def wav(audio: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm16(audio))
    return buf.getvalue()


def rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(x.astype(np.float64) ** 2))) if len(x) else 0.0


class FakeVadStream:
    def __init__(self) -> None:
        self._pending = np.zeros(0, dtype=np.float32)

    def feed(self, audio: np.ndarray) -> list[float]:
        self._pending = np.concatenate([self._pending, audio])
        probs = []
        while len(self._pending) >= FRAME:
            frame, self._pending = self._pending[:FRAME], self._pending[FRAME:]
            probs.append(0.9 if rms(frame) > LOUD else 0.0)
        return probs


class FakeVad:
    def stream(self) -> FakeVadStream:
        return FakeVadStream()

    def probabilities(self, audio: np.ndarray) -> list[float]:
        return FakeVadStream().feed(audio)


class FakeVoice:
    """Ready at once, and never asked to speak: for the tests of hearing."""

    ready = True
    queued = 0
    names = ("hadley",)

    async def run(self, check) -> None:
        pass


class FakeEngine:
    def __init__(self, ok: bool = True) -> None:
        self.vad = FakeVad()
        self.ok = ok
        self.calls = 0

    def selftest(self) -> bool:
        return self.ok

    def hear(self, audio: np.ndarray, offset: float = 0.0) -> list[Word]:
        """A word per burst, on 80 ms frames from the start of `audio`. A burst cut off by the end of
        the audio is not a word: the model doesn't write a word it hasn't heard the end of either."""
        self.calls += 1
        loud = [rms(audio[i : i + GRID]) > LOUD for i in range(0, len(audio) - GRID + 1, GRID)]
        words, start = [], None
        for i, on in enumerate([*loud, False]):
            if on and start is None:
                start = i
            elif not on and start is not None:
                if i < len(loud):
                    t = round(offset + start * 0.08, 2)
                    words.append(Word(f"w{round(t * 100)}", t, round(offset + i * 0.08, 2)))
                start = None
        return words


class Panic(BaseException):
    """As a fault inside Phonon arrives: not an Exception."""


class FakePhonon:
    """Stands in for Phonon: a tone for a voice. What it is asked to say decides what it does, so each way the
    real one can fail can be had on demand. `asked` has a line for every load and every text."""

    def __init__(self, asked: list[dict]) -> None:
        self.asked = asked
        asked.append({"loaded": True})

    def stream(self, text: str, *, voice: str) -> "FakeSpeech":
        if "refuse" in text:
            raise ValueError(f"nothing to synthesize: {text}")
        self.asked.append(said := {"text": text, "voice": voice})
        return FakeSpeech(text, said)


class FakeSpeech:
    PIECE = np.where(np.arange(1920) // 27 % 2, 0.25, -0.25).astype(np.float32)  # 80 ms at 24 kHz

    def __init__(self, text: str, said: dict) -> None:
        self.text, self.said, self.n = text, said, 0

    def __iter__(self) -> "FakeSpeech":
        return self

    def __next__(self) -> np.ndarray:
        if "fail at once" in self.text or (self.n == 5 and "fail halfway" in self.text):
            raise RuntimeError(f"could not say {self.text}")
        if "panic" in self.text:
            raise Panic(self.text)
        if "stay silent" in self.text:
            time.sleep(3)
        if "say nothing" in self.text or self.n == (10_000 if "without end" in self.text else 25):  # 25 are 2 s
            raise StopIteration
        if "without end" in self.text:
            time.sleep(0.02)
        self.n += 1
        return self.PIECE

    def close(self) -> None:
        self.said["closed_after"] = self.n
