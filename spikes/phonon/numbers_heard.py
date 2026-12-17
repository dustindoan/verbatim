"""THROWAWAY SPIKE. Are numbers said right? Phonon says random sentences, once from the text as written (its own
reading) and once from text spelled out by this repo's numbers.py; the recogniser writes down both.

uv run --with ptts==0.9.0 python spikes/phonon/numbers_heard.py MODEL_DIR [each] [seed]"""

import collections
import pathlib
import random
import re
import sys

import numpy as np
import ptts
from numbers_read import KINDS

from verbatim.engine import Engine
from verbatim.speak.numbers import spell

VOICES = {"Easton": "LMDIYE0Oa377Qh6Z", "Juniper": "NIWIOv5vTi5eRMj8", "Hugh": "YyKcxPG7iIgS3jsK",
          "Maeve": "6PWnV0Nq4wu7RVBT", "Russell": "_6Aslh2DxfmnRLmP", "Delia": "nGzMHMPAWGaJFHOo"}  # fmt: skip
ptts.set_num_threads(4)
tts, engine = ptts.TTS(sys.argv[1], lang="en", quant="q8"), Engine(pathlib.Path(".models"), 4)


def words(text: str) -> list[str]:
    """What was said, however it was written (as spikes/text-to-speech/heard.py)."""
    said = re.sub(r"(\d)[.:](\d\d)\.? ?[Pp]\.?[Mm]\b\.?", r"\1:\2 pm", text.replace("per cent", "percent"))
    said = re.findall(r"[a-z]+", spell(said).lower().replace("kilometer", "kilometre").replace("pm", "p m"))
    return [{"oh": "zero", "o": "zero"}.get(w, w) for w in said if w not in ("and", "clock", "a")]


def heard(text: str, voice: str) -> str:
    x = tts.synth(text, voice=VOICES[voice])
    n = int(len(x) * 16_000 / tts.sample_rate)
    x = np.interp(np.arange(n) / 16_000, np.arange(len(x)) / tts.sample_rate, x).astype(np.float32)
    return " ".join(str(w.text) for w in engine.hear(x))


each, rng = int((sys.argv[2:3] or [10])[0]), random.Random(int((sys.argv[3:4] or [1])[0]))
right = {"as written": collections.Counter(), "spelled out": collections.Counter()}
for kind, make in KINDS.items():
    for n in range(each):
        text, voice = make(rng), list(VOICES)[n % len(VOICES)]
        for how, given in (("as written", text), ("spelled out", spell(text))):
            got = heard(given, voice)
            if words(got) == words(text):
                right[how][kind] += 1
            else:
                print(f"{kind}, {how} ({voice})\n   text:  {text}\n   heard: {got}", flush=True)
for kind in KINDS:
    print(f"{kind:12}", "  ".join(f"{how} {c[kind]}/{each}" for how, c in right.items()))
print("all", {how: f"{c.total()}/{each * len(KINDS)}" for how, c in right.items()})
