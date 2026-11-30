"""A whole clip: heard in one go if it's short, or cut at pauses into pieces of 30 s or less, each
heard as its own job, so live finals can go between them.

Each piece is heard with a second of the audio either side of it, and keeps the words that start
within it: the model writes a word at the edge of what it hears badly, or not at all. Cuts and the
start of what is heard fall on the model's 80 ms frame grid, so a word near a cut gets the same start
time from both pieces that hear it, and goes to exactly one."""

from itertools import pairwise

import numpy as np

from verbatim.config import PIECE_SECONDS, RATE
from verbatim.scheduler import CLIP, Scheduler
from verbatim.vad import split_points
from verbatim.words import join

GRID = int(0.08 * RATE)
CONTEXT = RATE  # a second either side of each piece


async def transcribe(audio: np.ndarray, engine, scheduler: Scheduler) -> tuple[str, int]:
    """The clip's text, and how many pieces it was heard in."""
    if len(audio) <= PIECE_SECONDS * RATE:
        return join(await scheduler.run(CLIP, lambda: engine.hear(audio))), 1
    probs = await scheduler.run(CLIP, lambda: engine.vad.probabilities(audio))
    cuts = [round(t * RATE / GRID) * GRID for t in split_points(probs, PIECE_SECONDS)]
    edges = [0, *cuts, len(audio)]
    texts = []
    for a, b in pairwise(edges):
        lo = max(0, a - CONTEXT)
        lo -= lo % GRID
        hi = min(len(audio), b + CONTEXT)
        first, last = a / RATE, (b / RATE if b < len(audio) else float("inf"))

        def work(lo=lo, hi=hi, first=first, last=last):
            return [w for w in engine.hear(audio[lo:hi], lo / RATE) if first <= w.start < last]

        texts.append(join(await scheduler.run(CLIP, work)))
    return " ".join(t for t in texts if t), len(edges) - 1
