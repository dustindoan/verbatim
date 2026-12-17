"""The voice: Phonon, run inside this process on a thread of its own (README: The voice).

This module is all that knows how it behaves:
- It misreads some numbers and a few words, so both are written out for it first (numbers.py, respell.py).
- Asked for a voice it lacks, it looks for one on the internet, so names are checked here first.
- What it says when it fails may hold the text, so only the kind of failure is passed on."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from verbatim.speak.numbers import spell
from verbatim.speak.respell import respell

log = logging.getLogger("verbatim.speak")

RATE = 24_000  # what Phonon speaks at
LOAD_SECONDS = 120
SILENT_SECONDS = 30  # without any audio for this long, it has hung
LONGEST_PAUSE_SECONDS = 60  # between tries at loading it


class VoiceFailed(Exception):
    """Never holds the text."""


def phonon(folder: Path, threads: int):
    import ptts

    ptts.set_num_threads(threads)
    return ptts.TTS(str(folder), lang="en", quant="q8")


class Voice:
    """`run` keeps a working voice loaded; `speak` asks it for audio. `ready` only once it has passed the
    check `run` was given, so a voice that loads but talks nonsense is never used."""

    def __init__(self, folder: Path, threads: int = 1, load: Callable = phonon):
        self.ready = False
        self.queued = 0
        self.names = sorted(p.stem for p in (folder / "voices").glob("*.safetensors"))
        self._load = lambda: load(folder, threads)
        self._turn = asyncio.Lock()  # one at a time: two at once would each take twice as long
        self._tts = None
        self._thread: ThreadPoolExecutor | None = None
        self._failed: asyncio.Future | None = None

    async def run(self, check: Callable[["Voice"], Awaitable[bool]]) -> None:
        """Until cancelled. A voice that breaks, hangs or fails its check is loaded afresh, less often each
        time."""
        pause = 1
        while True:
            t = time.monotonic()
            try:
                await self._live(check)
            except VoiceFailed as e:
                log.error("the voice stopped: %s", e)
            except Exception:  # while loading, before it has been given any text but the check's
                log.exception("the voice stopped")
            pause = 1 if time.monotonic() - t > LONGEST_PAUSE_SECONDS else min(pause * 2, LONGEST_PAUSE_SECONDS)
            await asyncio.sleep(pause)

    async def _live(self, check: Callable[["Voice"], Awaitable[bool]]) -> None:
        """One life of the voice, from loading to failing."""
        t = time.monotonic()
        self._failed = asyncio.get_running_loop().create_future()
        self._thread = thread = ThreadPoolExecutor(1, "voice")
        try:
            self._tts = await self._do(LOAD_SECONDS, self._load)
            if not await check(self):
                raise VoiceFailed("it did not say what it was given")
            self.ready = True
            log.info("the voice is ready load_s=%.1f voices=%d", time.monotonic() - t, len(self.names))
            raise VoiceFailed(await self._failed)
        finally:
            self.ready, self._tts = False, None
            thread.shutdown(wait=False, cancel_futures=True)  # a thread that hangs is left behind

    async def _do(self, seconds: float, call: Callable, *args, **kwargs):
        """`call` on the voice's thread, for at most `seconds`."""

        def safely():
            try:
                return call(*args, **kwargs)
            except Exception:
                raise
            except BaseException as e:  # Phonon is Rust, and a panic there is no Exception
                raise RuntimeError(type(e).__name__) from None

        return await asyncio.wait_for(asyncio.get_running_loop().run_in_executor(self._thread, safely), seconds)

    def _fail(self, why: str) -> VoiceFailed:
        """Has `run` load another."""
        self.ready = False
        if not self._failed.done():
            self._failed.set_result(why)
        return VoiceFailed(why)

    async def speak(self, text: str, voice: str) -> AsyncIterator[bytes]:
        """`text` in `voice`, one of `names`, as PCM16 at `RATE`, piece by piece as it is spoken. Close
        the iterator to stop it early."""
        if voice not in self.names:
            raise ValueError("unknown voice")
        self.queued += 1
        t, first, samples = time.monotonic(), None, 0
        try:
            async with self._turn:
                if self._tts is None:
                    raise VoiceFailed("it is not loaded")
                stream, thread = None, self._thread
                try:
                    stream = await self._do(SILENT_SECONDS, self._tts.stream, respell(spell(text)), voice=voice)
                    while (chunk := await self._do(SILENT_SECONDS, next, stream, None)) is not None:
                        first = first or time.monotonic() - t
                        samples += len(chunk)
                        yield (np.clip(chunk, -1, 1) * 32767).astype("<i2").tobytes()
                except ValueError:  # nothing in this text it can say; the voice is well
                    raise VoiceFailed("it cannot say this") from None
                except TimeoutError:
                    raise self._fail(f"no audio for {SILENT_SECONDS} s") from None
                except Exception as e:
                    raise self._fail(type(e).__name__) from None
                finally:
                    if stream is not None and self._thread is thread and self._tts is not None:
                        thread.submit(stream.close)  # before whatever is said next, on the same thread
                if not samples:
                    raise VoiceFailed("no audio")
        finally:
            self.queued -= 1
            log.info(
                "spoke chars=%d audio_s=%.1f first_s=%.2f wall_s=%.2f",
                len(text), samples / RATE, first or 0, time.monotonic() - t,
            )  # fmt: skip
