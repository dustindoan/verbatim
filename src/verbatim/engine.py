"""The model: Parakeet TDT 0.6B v2, int8, on onnxruntime's CPU provider, and the VAD beside it."""

import logging
import wave
from importlib import resources
from pathlib import Path

import numpy as np
import onnx_asr
import onnxruntime as rt

from verbatim.config import RATE
from verbatim.vad import Vad
from verbatim.words import Word, from_tokens, join, normalize

log = logging.getLogger("verbatim")

MIN_SAMPLES = RATE // 10  # under 0.1 s there is nothing to hear
SELFTEST_WORDS = "the quick brown fox jumps over the lazy dog"


class Engine:
    """Thread-safe: one model, heard from several worker threads at once (onnxruntime sessions are
    safe to run concurrently), each run on `threads` onnxruntime threads."""

    def __init__(self, model_dir: Path, threads: int):
        options = rt.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        asr = onnx_asr.load_model(
            "nemo-parakeet-tdt-0.6b-v2",
            model_dir / "parakeet",
            quantization="int8",
            providers=["CPUExecutionProvider"],
            sess_options=options,
            preprocessor_config={"max_concurrent_workers": 1},
        )
        self._asr = asr.with_timestamps()
        self.vad = Vad(model_dir / "silero" / "silero_vad.onnx")

    def hear(self, audio: np.ndarray, offset: float = 0.0) -> list[Word]:
        """The words in `audio` (16 kHz mono float32), timed from `offset` seconds."""
        if len(audio) < MIN_SAMPLES:
            return []
        result = self._asr.recognize(audio, sample_rate=RATE)
        return from_tokens(result.tokens or [], result.timestamps or [], offset, len(audio) / RATE)

    def selftest(self) -> bool:
        """Hear the built-in clip and check its words: what /healthz reports."""
        heard = join(self.hear(selftest_clip()))
        ok = " ".join(normalize(w) for w in heard.split()) == SELFTEST_WORDS
        if not ok:
            log.error("selftest heard the wrong words (%d characters)", len(heard))
        return ok


def selftest_clip() -> np.ndarray:
    with resources.files("verbatim").joinpath("selftest.wav").open("rb") as f, wave.open(f) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
