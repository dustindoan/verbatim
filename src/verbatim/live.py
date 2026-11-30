"""A live transcription session: OpenAI's Realtime transcription events over one WebSocket, plus
`conversation.item.input_audio_transcription.interim` (README: Live, and How it hears).

Times are counted in samples of 16 kHz audio received, so the session's clock is the audio's, not
the wall's. Everything here runs on the event loop; only hearings run on the scheduler's threads."""

import asyncio
import base64
import binascii
import json
import logging
import secrets
import time

import numpy as np
from starlette.websockets import WebSocket, WebSocketDisconnect

from verbatim import config as c
from verbatim.audio import Pcm
from verbatim.scheduler import FINAL, INTERIM, Scheduler, Skipped
from verbatim.settle import Hearing, Item
from verbatim.vad import FRAME, FRAME_SECONDS, SILENCE, SPEECH
from verbatim.words import Word, join

log = logging.getLogger("verbatim")

PREROLL = int(c.PREROLL_SECONDS * c.RATE)
HOP = int(c.HOP_SECONDS * c.RATE)
WINDOW = int(c.MAX_WINDOW_SECONDS * c.RATE)
LEFT_CONTEXT = int(c.LEFT_CONTEXT_SECONDS * c.RATE)
RIGHT_CONTEXT = int(c.RIGHT_CONTEXT_SECONDS * c.RATE)
# Every hearing starts on one grid of the model's 80 ms frames, counted from the session's start, so
# the same word gets the same start time in every hearing that hears it. Cuts fall on the grid too.
GRID = int(0.08 * c.RATE)
_CLOSE = object()


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(12)}"


def ms(sample: int) -> int:
    return sample * 1000 // c.RATE


def error_event(code: str, message: str, kind: str = "invalid_request_error") -> dict:
    return {"type": "error", "event_id": new_id("event"), "error": {"type": kind, "code": code, "message": message}}


class LiveItem:
    """An item while it is being heard: from its speech starting to its cut."""

    def __init__(self, start: int, now: int, keep_from: int | None = None):
        self.id = new_id("item")
        self.start = start  # the sample its audio begins at (pre-roll or left context included)
        # After a cut mid-speech, the item hears some audio before the cut for context, and keeps only
        # the words that start at or after the cut: those before it belong to the item just cut.
        self.keep_from = (start if keep_from is None else keep_from) / c.RATE
        self.item = Item()
        self.last_hop = now
        self.silence_began: int | None = None  # the sample the current silence began at
        self.silent_frames = 0
        # Where the pause that cut it began.
        self.pause_at: int | None = None
        self.interim_waiting = False
        self.quiet: list[int] = []  # the end samples of this item's silent VAD frames
        self.speech_at = start  # where its speech began, for speech_started
        self.speech_frames = 0
        self.announced = False  # speech_started sent: only once it holds MIN_SPEECH_SECONDS of speech
        self.sent = ""


class Session:
    def __init__(self, ws: WebSocket, engine, scheduler: Scheduler, cfg: c.Config):
        self.ws, self.engine, self.scheduler, self.cfg = ws, engine, scheduler, cfg
        self.id = new_id("sess")
        self.rate = 24_000
        self.pcm = Pcm(self.rate)
        self.vad = engine.vad.stream()
        self.buffer = np.zeros(0, dtype=np.float32)
        self.origin = 0  # the sample buffer[0] is
        self.total = 0  # samples received so far: the session's clock
        self.judged = 0  # samples the VAD has judged
        self.floor = 0  # no item may reach back before the last cut
        self.item: LiveItem | None = None
        self.previous_item: str | None = None
        self.out: asyncio.Queue = asyncio.Queue()
        self.closed = False
        self.began = self.last_audio = time.monotonic()
        self.stats = {"items": 0, "interims": 0, "skipped": 0}
        self.cuts: dict[str, int] = {}
        self.ended = "client closed"

    # ── the connection ──────────────────────────────────────────────────────────────────────────

    async def run(self) -> None:
        sender = asyncio.create_task(self._send())
        watchdog = asyncio.create_task(self._watch())
        try:
            self.emit("session.created", session=self.describe())
            while not self.closed:
                message = await self.ws.receive()
                if message["type"] == "websocket.disconnect":
                    break
                if message.get("text") is not None:
                    self.handle(message["text"])
                else:
                    self.send(error_event("invalid_event", "events are JSON text, not binary"))
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            self.closed = True
            self.item = None
            watchdog.cancel()
            self.out.put_nowait(_CLOSE)
            await asyncio.gather(sender, watchdog, return_exceptions=True)
            log.info(
                "live session=%s audio_s=%.1f wall_s=%.1f items=%d interims=%d skipped=%d cuts=%s ended=%s",
                self.id,
                self.total / c.RATE,
                time.monotonic() - self.began,
                self.stats["items"],
                self.stats["interims"],
                self.stats["skipped"],
                ",".join(f"{k}:{v}" for k, v in sorted(self.cuts.items())) or "-",
                self.ended,
            )

    async def _send(self) -> None:
        try:
            while True:
                event = await self.out.get()
                if event is _CLOSE:
                    return
                if isinstance(event, tuple):  # (close code,): end the session from our side
                    await self.ws.close(code=event[0])
                    return
                await self.ws.send_text(event)
        except Exception:
            self.closed = True

    async def _watch(self) -> None:
        while not self.closed:
            await asyncio.sleep(1)
            now = time.monotonic()
            idle, age = now - self.last_audio, now - self.began
            if idle >= self.cfg.idle_seconds or age >= self.cfg.session_seconds:
                self.ended = "idle" if idle >= self.cfg.idle_seconds else "too long"
                self.send(error_event("session_expired", f"session ended: {self.ended}"))
                self.out.put_nowait((1000,))
                self.closed = True
                return

    def emit(self, kind: str, **fields) -> None:
        self.send({"type": kind, "event_id": new_id("event"), **fields})

    def send(self, event: dict) -> None:
        if not self.closed:
            self.out.put_nowait(json.dumps(event))

    def describe(self) -> dict:
        return {
            "id": self.id,
            "object": "realtime.transcription_session",
            "type": "transcription",
            "audio": {
                "input": {
                    "format": {"type": "audio/pcm", "rate": self.rate},
                    "transcription": {"model": c.MODEL_ID, "language": "en"},
                    "turn_detection": {
                        "type": "server_vad",
                        "threshold": SPEECH,
                        "prefix_padding_ms": int(c.PREROLL_SECONDS * 1000),
                        "silence_duration_ms": int(c.PAUSE_SECONDS * 1000),
                    },
                }
            },
            "expires_at": int(time.time() + self.cfg.session_seconds - (time.monotonic() - self.began)),
        }

    # ── client events ───────────────────────────────────────────────────────────────────────────

    def handle(self, text: str) -> None:
        try:
            event = json.loads(text)
            kind = event["type"]
        except (ValueError, KeyError, TypeError):
            return self.send(error_event("invalid_event", "not a JSON event with a type"))
        if kind == "input_audio_buffer.append":
            self.append(event.get("audio"))
        elif kind == "input_audio_buffer.commit":
            self.commit()
        elif kind == "input_audio_buffer.clear":
            self.clear()
        elif kind in ("session.update", "transcription_session.update"):
            self.update(event.get("session") or {})
        else:
            self.send(error_event("invalid_event", f"unknown event type {kind!r}"))

    def update(self, session: dict) -> None:
        audio_in = ((session.get("audio") or {}).get("input")) or {}
        fmt = audio_in.get("format") or {}
        transcription = audio_in.get("transcription") or session.get("input_audio_transcription") or {}
        model, language = transcription.get("model"), transcription.get("language")
        if model and model != c.MODEL_ID:
            return self.send(error_event("model_not_found", f"the only model is {c.MODEL_ID}"))
        if language and language.lower() != "en":
            return self.send(error_event("unsupported_language", "only en is supported"))
        if fmt:
            rate = fmt.get("rate", self.rate)
        else:  # the beta shape names a format, not a rate
            rate = 24_000 if session.get("input_audio_format") == "pcm16" else self.rate
        if (fmt and fmt.get("type", "audio/pcm") != "audio/pcm") or rate not in Pcm.RATES:
            return self.send(error_event("invalid_event", "audio must be audio/pcm at 24000 or 16000"))
        if rate != self.rate:
            if self.total:
                return self.send(error_event("invalid_event", "the audio rate can't change once audio has come"))
            self.rate, self.pcm = rate, Pcm(rate)
        self.emit("session.updated", session=self.describe())

    def append(self, b64) -> None:
        try:
            raw = base64.b64decode(b64 or "", validate=True)
        except (binascii.Error, TypeError, ValueError):
            return self.send(error_event("invalid_event", "audio must be base64 PCM16"))
        self.last_audio = time.monotonic()
        audio = self.pcm.feed(raw)
        if not len(audio):
            return
        self.buffer = np.concatenate([self.buffer, audio])
        self.total += len(audio)
        for p in self.vad.feed(audio):
            self.judged += FRAME
            self.frame(p, self.judged)
        it = self.item
        if it is not None:
            if self.total - it.start >= WINDOW:
                self.cut_window(it)
            elif self.total - it.last_hop >= HOP and not it.interim_waiting and it.announced:
                it.last_hop = self.total
                self.hear_interim(it)
        self.trim()

    def commit(self) -> None:
        """The mic was released: settle everything heard so far, now."""
        if self.item is not None:
            if not self.item.announced:  # too little speech to be an item
                self.item = None
                return
            self.close_with_final(self.item, self.total, "commit")

    def clear(self) -> None:
        self.item = None
        self.floor = self.total
        self.trim()
        self.emit("input_audio_buffer.cleared")

    # ── speech and pauses ───────────────────────────────────────────────────────────────────────

    def frame(self, p: float, end: int) -> None:
        """One VAD frame, ending at sample `end`."""
        it = self.item
        if it is None:
            if p >= SPEECH:
                # Heard alone, from its pre-roll, as Perennial's dictation spike heard its pieces: no
                # audio from before the last cut, so nothing can be heard twice. Context from the item
                # before was tried: reaching back into a dictated number's "nine nine nine", Parakeet
                # dropped the "seven four" after it (spikes/seams).
                speech = end - FRAME
                self.open(max(speech - PREROLL, self.floor), speech_at=speech)
                self.item.speech_frames = 1
            return
        if p >= SPEECH:
            it.silent_frames, it.silence_began = 0, None
            it.speech_frames += 1
            if not it.announced and it.speech_frames * FRAME_SECONDS >= c.MIN_SPEECH_SECONDS:
                self.announce(it)
        elif p < SILENCE:
            it.quiet.append(end)
            if it.silence_began is None:
                it.silence_began = end - FRAME
            it.silent_frames += 1
            if it.pause_at is None and it.silent_frames * FRAME_SECONDS >= self.pause_seconds(it, end):
                it.pause_at = it.silence_began
                self.cut_pause(it)

    def pause_seconds(self, it: LiveItem, now: int) -> float:
        """How long a silence makes a pause: shorter once the item's own speech (its context left out)
        has run LONG_ITEM_SECONDS."""
        long = now - max(it.start, int(it.keep_from * c.RATE)) >= c.LONG_ITEM_SECONDS * c.RATE
        return c.SHORT_PAUSE_SECONDS if long else c.PAUSE_SECONDS

    def announce(self, it: LiveItem) -> None:
        it.announced = True
        self.stats["items"] += 1
        self.emit("input_audio_buffer.speech_started", audio_start_ms=ms(it.speech_at), item_id=it.id)

    def open(self, start: int, speech_at: int, keep_from: int | None = None, announce: bool = False) -> None:
        """Open an item whose audio begins at `start`, moved onto the grid: down, unless that would
        reach before the last cut or the buffer, then up. An item with left context (`keep_from`)
        reaches back past the cut on purpose: it keeps only the words from `keep_from` on."""
        low = self.origin if keep_from is not None else max(self.floor, self.origin)
        start = max(start, low)
        start -= start % GRID
        if start < low:
            start += GRID
        self.item = LiveItem(start, self.total, keep_from)
        self.item.speech_at = speech_at
        if announce:
            self.announce(self.item)

    # ── hearings ────────────────────────────────────────────────────────────────────────────────

    def window(self, start: int, end: int) -> np.ndarray:
        return self.buffer[start - self.origin : end - self.origin]

    def hear_interim(self, it: LiveItem) -> None:
        """Hear the item as it is when a worker gets to it, for its grey text. One at a time per item;
        under load the scheduler skips it rather than queue it."""
        it.interim_waiting = True

        def prepare():
            if self.closed or self.item is not it:
                return None
            end, audio = self.total, self.window(it.start, self.total).copy()
            return lambda: Hearing(self.hear(audio, it), end / c.RATE)

        def finished(f: asyncio.Future) -> None:
            it.interim_waiting = False
            if f.cancelled():
                return
            if f.exception() is None:
                return self.heard(it, f.result())
            if isinstance(f.exception(), Skipped):
                self.stats["skipped"] += 1
            else:
                log.error("live session=%s hearing failed: %r", self.id, f.exception())

        self.scheduler.submit(INTERIM, prepare).add_done_callback(finished)

    def hear(self, audio: np.ndarray, it: LiveItem) -> list[Word]:
        """On a worker thread: the item's words in `audio`, which starts at the item's start."""
        return [w for w in self.engine.hear(audio, it.start / c.RATE) if w.start >= it.keep_from]

    def heard(self, it: LiveItem, hearing: Hearing) -> None:
        if self.closed or self.item is not it or not it.item.add(hearing):
            return
        if it.item.text and it.item.text != it.sent:
            it.sent = it.item.text
            self.stats["interims"] += 1
            self.emit("conversation.item.input_audio_transcription.interim", item_id=it.id, transcript=it.sent)

    # ── cuts ────────────────────────────────────────────────────────────────────────────────────

    def cut_pause(self, it: LiveItem) -> None:
        """A pause: cut the item where it began, as soon as it is found, and hear the item once more
        up to now (the pause's own silence after its last word), keeping the words that start before
        the pause. That one hearing is what settles it. A second of right context was tried here: when
        it caught the start of the next utterance, Parakeet wrote nothing for a short item at all, and
        a dictated number lost two digits (spikes/seams). An item with too little speech to have been
        announced is dropped without a word: it was a breath or a click."""
        if not it.announced:
            self.item = None
            return
        self.close_with_final(it, it.pause_at, "pause", before=it.pause_at)

    def cut_window(self, it: LiveItem) -> None:
        """The window reached its limit mid-speech. Cut in its quietest moment, where no word can be
        split, hear the part before the cut once more for its completed text, and go on from the cut
        with a new item (no pre-roll: that audio belongs to the item just cut). With no quiet moment
        at all, fall back to cutting before the first unsettled word."""
        cut = quietest(it.quiet, int(it.keep_from * c.RATE) + 3 * c.RATE, self.total - c.RATE)
        if cut is not None:
            self.close_with_final(it, cut, "window_quiet", mid_speech=True)
            return self.continue_after(it, cut)
        settled = it.item.at_last_settled()
        if settled is None:
            return self.close_with_final(it, self.total, "window_heard")
        words, cut_at = settled
        cut = max(it.start, min(round(cut_at * c.RATE / GRID) * GRID, self.total))
        self.complete(it, words, cut, "window_settled")
        self.continue_after(it, cut)

    def continue_after(self, it: LiveItem, cut: int) -> None:
        """After a cut where speech may have gone on: what followed the cut is the next item's, heard
        from a little before the cut, and it takes over the silence it is in now, if any. If nothing
        but silence has followed the cut, there is no next item yet: the next speech opens one."""
        if it.silence_began is not None and it.silence_began <= cut:
            return
        self.open(cut - LEFT_CONTEXT, speech_at=cut, keep_from=cut, announce=True)
        nxt = self.item
        nxt.quiet = [f for f in it.quiet if f - FRAME >= cut]
        if it.silence_began is not None:
            nxt.silence_began, nxt.silent_frames = it.silence_began, it.silent_frames
            if nxt.silent_frames * FRAME_SECONDS >= self.pause_seconds(nxt, self.total):
                nxt.pause_at = nxt.silence_began

    def _cut(self, it: LiveItem, cut: int, kind: str) -> None:
        self.cuts[kind] = self.cuts.get(kind, 0) + 1
        self.item = None
        self.floor = cut
        self.emit("input_audio_buffer.speech_stopped", audio_end_ms=ms(cut), item_id=it.id)
        self.emit("input_audio_buffer.committed", item_id=it.id, previous_item_id=self.previous_item)
        self.previous_item = it.id

    def complete(self, it: LiveItem, words: list[Word], cut: int, kind: str) -> None:
        self._cut(it, cut, kind)
        self.completed(it.id, join(words))

    def completed(self, item_id: str, text: str) -> None:
        self.emit(
            "conversation.item.input_audio_transcription.completed", item_id=item_id, content_index=0, transcript=text
        )

    def close_with_final(
        self, it: LiveItem, cut: int, kind: str, mid_speech: bool = False, before: int | None = None
    ) -> None:
        """Cut at `cut`, and hear the item once more, whole, for its completed text: the one hearing
        that settles it. After a commit it is heard to the newest audio, which is the cut. Otherwise
        (`mid_speech`) it hears RIGHT_CONTEXT past the cut, as the next item hears LEFT_CONTEXT before
        it, and keeps only the words that start before the cut: a word's start decides its item."""
        until = min(cut + RIGHT_CONTEXT, self.total) if mid_speech else self.total
        audio = self.window(it.start, until).copy()
        if mid_speech:
            before = cut
        before = None if before is None else before / c.RATE
        self._cut(it, cut, kind)

        def finished(f: asyncio.Future) -> None:
            if f.cancelled() or self.closed:
                return
            if f.exception() is not None:
                log.error("live session=%s final hearing failed: %r", self.id, f.exception())
                self.emit(
                    "conversation.item.input_audio_transcription.failed",
                    item_id=it.id,
                    content_index=0,
                    error={"type": "server_error", "code": "transcription_failed", "message": "hearing failed"},
                )
                return
            self.completed(it.id, join(f.result()))

        def work() -> list[Word]:
            words = self.hear(audio, it)
            return words if before is None else [w for w in words if w.start < before]

        prepare = lambda: None if self.closed else work  # noqa: E731
        self.scheduler.submit(FINAL, prepare).add_done_callback(finished)

    def trim(self) -> None:
        # Between items, keep enough for the next one's pre-roll and left context.
        keep = self.item.start if self.item is not None else self.total - PREROLL - LEFT_CONTEXT - 2 * FRAME
        if keep > self.origin:
            self.buffer = self.buffer[keep - self.origin :]
            self.origin = keep


def quietest(quiet: list[int], lo: int, hi: int, at_least: int = 7) -> int | None:
    """The middle of the longest run of silent frames ending within [lo, hi], on the grid, if the run
    is at least `at_least` frames, or None. 7 frames is about 0.22 s, so the cut is at least 0.1 s
    from speech on each side: a word's start time can move by a frame between hearings, and must not
    cross the cut. `quiet` is the end samples of silent frames, in order."""
    best, best_len, run_start, last = None, 0, None, None
    for end in quiet:
        if end - FRAME < lo or end > hi:
            run_start = last = None
            continue
        if last is None or end - last != FRAME:
            run_start = end - FRAME
        last = end
        if end - run_start > best_len:
            best_len, best = end - run_start, (run_start + end) // 2
    if best is None or best_len < at_least * FRAME:
        return None
    return round(best / GRID) * GRID
