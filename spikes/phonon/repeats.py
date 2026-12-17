# ruff: noqa: E501
"""THROWAWAY SPIKE. The sentences numbers_heard.py got wrong as written, ten more times each with other seeds.
Same run line as numbers_heard.py."""

import collections
import sys

sys.argv = [sys.argv[0], sys.argv[1], "0"]
from numbers_heard import VOICES, engine, np, spell, tts, words  # noqa: E402

for text, voice in (("Take 930 mg twice a day.", "Hugh"), ("The meeting is on May 5, 2044.", "Hugh"),
                    ("It sold for $1,229,106.", "Easton"), ("She came 105th in the race.", "Hugh"), ("Add 1/2 cup of sugar.", "Juniper")):  # fmt: skip
    for how, given in (("as written", text), ("spelled out", spell(text))):
        got = collections.Counter()
        for seed in range(10):
            x = tts.synth(given, voice=VOICES[voice], seed=seed)
            n = int(len(x) * 16_000 / tts.sample_rate)
            h = " ".join(
                str(w.text)
                for w in engine.hear(
                    np.interp(np.arange(n) / 16_000, np.arange(len(x)) / tts.sample_rate, x).astype(np.float32)
                )
            )
            got["right" if words(h) == words(text) else h] += 1
        print(f"{text}  {how}: {dict(got)}")
