"""Silero VAD: speech probability per 32 ms frame of 16 kHz audio. One ONNX session is shared;
each stream (a live session, or one whole clip) keeps its own state."""

from pathlib import Path

import numpy as np
import onnxruntime as rt

FRAME = 512  # samples a frame: 32 ms at 16 kHz
CONTEXT = 64  # samples of the previous frame each frame is heard with
FRAME_SECONDS = FRAME / 16_000
SPEECH = 0.5  # a frame at or above this is speech
SILENCE = 0.35  # and below this, silence; between them it keeps its state


class Vad:
    def __init__(self, path: Path):
        options = rt.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        self._session = rt.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])

    def stream(self) -> "VadStream":
        return VadStream(self._session)

    def probabilities(self, audio: np.ndarray) -> list[float]:
        """A whole clip's frames, in one go."""
        return self.stream().feed(audio)


class VadStream:
    def __init__(self, session: rt.InferenceSession):
        self._session = session
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros(CONTEXT, dtype=np.float32)
        self._pending = np.zeros(0, dtype=np.float32)
        self._rate = np.array([16_000], dtype=np.int64)

    def feed(self, audio: np.ndarray) -> list[float]:
        """Probabilities for every whole frame now available; a part frame waits for more audio."""
        self._pending = np.concatenate([self._pending, audio.astype(np.float32, copy=False)])
        probs = []
        while len(self._pending) >= FRAME:
            frame, self._pending = self._pending[:FRAME], self._pending[FRAME:]
            x = np.concatenate([self._context, frame])[None, :]
            inputs = {"input": x, "state": self._state, "sr": self._rate}
            out, self._state = self._session.run(["output", "stateN"], inputs)
            self._context = frame[-CONTEXT:]
            probs.append(float(out[0, 0]))
        return probs


def split_points(probs: list[float], piece_seconds: float, look_back_seconds: float = 10.0) -> list[float]:
    """Where to cut a whole clip so no piece is longer than `piece_seconds`: in the middle of the
    longest silence in each piece's last `look_back_seconds`, or at the limit if there is none.
    Times in seconds."""
    total = len(probs) * FRAME_SECONDS
    cuts: list[float] = []
    start = 0.0
    while total - start > piece_seconds:
        lo = int((start + piece_seconds - look_back_seconds) / FRAME_SECONDS)
        hi = int((start + piece_seconds) / FRAME_SECONDS)
        best, run_start, best_run = None, None, 0
        for i in range(max(lo, int(start / FRAME_SECONDS) + 1), hi):
            if probs[i] < SILENCE:
                run_start = i if run_start is None else run_start
                if i - run_start + 1 > best_run:
                    best_run, best = i - run_start + 1, (run_start + i + 1) / 2
            else:
                run_start = None
        cut = best * FRAME_SECONDS if best is not None else start + piece_seconds
        cuts.append(round(cut, 3))
        start = cut
    return cuts
