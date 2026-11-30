"""Words, with when they were said, built from the model's tokens."""

import re
from dataclasses import dataclass

FRAME_SECONDS = 0.08  # Parakeet's encoder frame: token timestamps fall on it


@dataclass(frozen=True)
class Word:
    text: str  # as written: punctuation and capitals included, no surrounding space
    start: float  # seconds, on the caller's clock (the session's, for live)
    end: float  # where the next word starts, or the end of the audio heard


def from_tokens(tokens: list[str], times: list[float], offset: float, duration: float) -> list[Word]:
    """Group SentencePiece tokens into words. A token that starts with a space starts a word;
    Parakeet writes a lone space before a run of digits, which this folds into the digits."""
    groups: list[list] = []
    for token, t in zip(tokens, times, strict=True):
        if token.startswith(" ") or not groups:
            groups.append([token.lstrip(), t])
        else:
            groups[-1][0] += token
    words = []
    for i, (text, start) in enumerate(groups):
        end = groups[i + 1][1] if i + 1 < len(groups) else max(duration, start + FRAME_SECONDS)
        if text:
            words.append(Word(text, round(offset + start, 3), round(offset + end, 3)))
    return words


def join(words: list[Word]) -> str:
    return " ".join(w.text for w in words)


_NOT_WORD = re.compile(r"[^\w']+")


def normalize(text: str) -> str:
    """For comparing: case and punctuation dropped, so "this." agrees with "this"."""
    return _NOT_WORD.sub("", text.lower())


def same(a: list[Word], b: list[Word]) -> bool:
    return len(a) == len(b) and all(normalize(x.text) == normalize(y.text) for x, y in zip(a, b, strict=True))


def common_prefix(a: list[Word], b: list[Word]) -> int:
    n = 0
    for x, y in zip(a, b, strict=False):
        if normalize(x.text) != normalize(y.text):
            break
        n += 1
    return n
