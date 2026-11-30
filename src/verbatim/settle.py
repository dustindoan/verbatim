"""Settling a live item's words, and deciding where it may be cut (README: How it hears, steps 3
and 4). Pure: no audio, no model, no clock, so it is tested on its own."""

from dataclasses import dataclass

from verbatim.words import FRAME_SECONDS, Word, common_prefix, join


@dataclass(frozen=True)
class Hearing:
    words: list[Word]  # on the session's clock
    end: float  # the session time of the last audio this hearing heard


class Item:
    """The hearings of one live item: the speech since its last cut."""

    def __init__(self) -> None:
        self.previous: Hearing | None = None
        self.latest: Hearing | None = None

    def add(self, hearing: Hearing) -> bool:
        """Take a hearing. Two workers can finish out of order; a hearing of older audio than the
        latest is dropped. Returns whether it was taken."""
        if self.latest is not None and hearing.end <= self.latest.end:
            return False
        self.previous, self.latest = self.latest, hearing
        return True

    @property
    def text(self) -> str:
        """The whole item's text so far: the latest hearing, which may still change."""
        return join(self.latest.words) if self.latest else ""

    def settled(self) -> list[Word]:
        """Local agreement: the words the last two hearings agree on, from the start."""
        if self.previous is None or self.latest is None:
            return []
        return self.latest.words[: common_prefix(self.previous.words, self.latest.words)]

    def at_pause(self, pause_at: float) -> list[Word] | None:
        """The words to complete if the item may be cut at a pause that began at `pause_at`: every
        word before it has settled, on two hearings that both heard audio after it, and neither heard
        a word after it. None while that isn't so: then a phrase spanning the pause is still heard
        whole, which is what turns "Quinn" + "three" into "Qwen three"."""
        if self.previous is None or self.latest is None:
            return None
        if self.previous.end <= pause_at or self.latest.end <= pause_at:
            return None
        before = [w for w in self.latest.words if w.start < pause_at]
        if len(before) < len(self.latest.words):
            return None
        if len(self.settled()) < len(before):
            return None
        return before

    def at_long_pause(self, pause_at: float) -> list[Word] | None:
        """For a forced cut at a long pause: the latest hearing's words, if it heard past the pause
        (so no extra hearing is needed). None if it didn't: then the caller hears the item once more."""
        if self.latest is None or self.latest.end <= pause_at:
            return None
        return [w for w in self.latest.words if w.start < pause_at]

    def at_last_settled(self) -> tuple[list[Word], float] | None:
        """For a forced cut mid-speech when the window has no quiet moment to cut in: the settled
        words, and the session time to cut at, a frame before the next word starts. If every word of
        the latest hearing has settled, the last is held back: its audio may not have ended when that
        hearing was taken, and cutting after it would hear its tail again in the next item. None if
        fewer than that have settled."""
        words = self.settled()
        if not words or self.latest is None:
            return None
        rest = self.latest.words[len(words) :]
        if not rest:
            if len(words) < 2:
                return None
            words, rest = words[:-1], words[-1:]
        return words, max(rest[0].start - FRAME_SECONDS, words[-1].start + FRAME_SECONDS)
