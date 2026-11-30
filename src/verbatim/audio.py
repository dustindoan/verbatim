"""Audio in, as 16 kHz mono float32: whole files decoded in memory, and the live stream's PCM."""

import io

import av
import numpy as np

from verbatim.config import RATE


class InvalidAudio(Exception):
    pass


class AudioTooLong(Exception):
    pass


def decode(data: bytes, max_seconds: float) -> np.ndarray:
    """Any container and codec FFmpeg reads (WAV, WebM, Ogg, M4A, MP3, ...), from memory. The buffer
    is seekable, so an M4A whose index is at the end decodes without a temporary file. Decoding stops
    as soon as the audio passes `max_seconds`."""
    limit = int(max_seconds * RATE)
    chunks: list[np.ndarray] = []
    n = 0
    try:
        with av.open(io.BytesIO(data)) as container:
            stream = next((s for s in container.streams if s.type == "audio"), None)
            if stream is None:
                raise InvalidAudio("no audio stream")
            resampler = av.AudioResampler(format="flt", layout="mono", rate=RATE)
            for frame in container.decode(stream):
                for out in resampler.resample(frame):
                    chunks.append(out.to_ndarray().reshape(-1))
                    n += out.samples
                if n > limit:
                    raise AudioTooLong
            for out in resampler.resample(None):
                chunks.append(out.to_ndarray().reshape(-1))
                n += out.samples
    except (av.error.FFmpegError, ValueError, IndexError) as e:
        raise InvalidAudio(str(e)) from e
    if n > limit:
        raise AudioTooLong
    if n == 0:
        raise InvalidAudio("no samples")
    return np.concatenate(chunks).astype(np.float32, copy=False)


class Pcm:
    """A live session's input: PCM16, little-endian, mono, at 24 or 16 kHz, in pieces of any size."""

    RATES = (24_000, 16_000)

    def __init__(self, rate: int):
        if rate not in self.RATES:
            raise ValueError(f"unsupported rate {rate}")
        self.rate = rate
        self._resampler = av.AudioResampler(format="flt", layout="mono", rate=RATE) if rate != RATE else None
        self._odd = b""

    def feed(self, data: bytes) -> np.ndarray:
        data = self._odd + data
        cut = len(data) - len(data) % 2
        data, self._odd = data[:cut], data[cut:]
        samples = np.frombuffer(data, dtype="<i2")
        if self._resampler is None:
            return samples.astype(np.float32) / 32768.0
        if len(samples) == 0:
            return np.zeros(0, dtype=np.float32)
        frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="s16", layout="mono")
        frame.sample_rate = self.rate
        out = [f.to_ndarray().reshape(-1) for f in self._resampler.resample(frame)]
        return np.concatenate(out).astype(np.float32, copy=False) if out else np.zeros(0, dtype=np.float32)
