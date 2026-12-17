"""Speech as the caller wants it: MP3, WAV or bare PCM, from PCM16 mono as it is spoken."""

import io
import wave
from collections.abc import AsyncIterator

import av
import numpy as np

from verbatim.speak.voice import RATE

TYPES = {"mp3": "audio/mpeg", "wav": "audio/wav", "pcm": "audio/pcm"}
MP3_BIT_RATE = 96_000


def wav(pcm: bytes) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm)
    return buf.getvalue()


class Mp3:
    """MP3 as it comes: no index at the front, which would have to be written last."""

    def __init__(self) -> None:
        self._written: list[bytes] = []
        self._file = av.open(self, "w", format="mp3", options={"write_xing": "0", "id3v2_version": "0"})
        self._stream = self._file.add_stream("libmp3lame", rate=RATE, layout="mono", format="s16p")
        self._stream.bit_rate = MP3_BIT_RATE
        self._odd = b""

    def write(self, data: bytes) -> int:
        self._written.append(bytes(data))
        return len(data)

    def _take(self) -> bytes:
        out = b"".join(self._written)
        self._written.clear()
        return out

    def feed(self, pcm: bytes) -> bytes:
        pcm = self._odd + pcm
        cut = len(pcm) - len(pcm) % 2
        pcm, self._odd = pcm[:cut], pcm[cut:]
        if pcm:
            samples = np.frombuffer(pcm, dtype="<i2").reshape(1, -1)
            frame = av.AudioFrame.from_ndarray(samples, format="s16p", layout="mono")
            frame.sample_rate = RATE
            self._file.mux(self._stream.encode(frame))
        return self._take()

    def finish(self) -> bytes:
        self._file.mux(self._stream.encode(None))
        self._file.close()
        return self._take()


async def encoded(to: str, pcm: AsyncIterator[bytes]) -> AsyncIterator[bytes]:
    """Never an empty piece. A WAV says its length at the front, so it comes whole, at the end."""
    if to == "wav":
        yield wav(b"".join([chunk async for chunk in pcm]))
    elif to == "pcm":
        async for chunk in pcm:
            yield chunk
    else:
        mp3 = Mp3()
        async for chunk in pcm:
            if data := mp3.feed(chunk):
                yield data
        if data := mp3.finish():
            yield data
