"""A live item's hearings: its grey text, and the words two hearings agree on, which a forced cut
with nowhere quiet to fall uses (README: How it hears). Pure: no audio, no model, no clock."""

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
