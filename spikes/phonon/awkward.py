# ruff: noqa
"""THROWAWAY SPIKE. Short forms a chat reply uses: how do they sound? Each sentence in four voices, read back by the
recogniser.   uv run --with ptts==0.9.0 python spikes/phonon/awkward.py MODEL_DIR [word...]"""

import collections, pathlib, sys
import numpy as np, ptts
from verbatim.engine import Engine
from verbatim.speak.numbers import spell

S = [
    "OK, let's start.",
    "Ok, let's start.",
    "That's ok with me.",
    "Is that OK?",
    "It was okay.",
    "Bring a coat, e.g. a warm one.",
    "The last one, i.e. the red one.",
    "Bring apples, pears, etc. to the party.",
    "It's cats vs. dogs.",
    "Dr. Lee will see you.",
    "Mr. and Mrs. Chen called.",
    "She lives on St. John Street.",
    "Check the FAQ first.",
    "Open the URL in a browser.",
    "Turn on the Wi-Fi.",
    "Turn on the WiFi.",
    "I'll send a PDF.",
    "NASA built it.",
    "The CEO of the BC company.",
    "ASAP please.",
    "Add 2 tbsp of oil and 1 tsp of salt.",
    "FYI, the door is open.",
    "It's a DIY job.",
    "Use the USB port.",
    "Try the AI model.",
    "Well... maybe.",
    "Yes/no questions are easy.",
    "Salt & pepper.",
    "Send it to info@example.com.",
    "Go to example.com for more.",
    "The temp. is fine.",
    "No. 5 is the best.",
    "It is approx. right.",
    "**Note:** this matters.",
    "- First item",
    "Use `npm install` to start.",
    "It's 5 ft 10 in tall.",
    "Hmm, let me think.",
    "Uh-oh.",
    "Haha, true.",
]
M = pathlib.Path(sys.argv[1])
S = sys.argv[2:] or S
V = [
    p.stem
    for p in sorted((M / "voices").glob("*.safetensors"))
    if p.stem
    in (
        "hadley",
        "easton",
        "maeve",
        "russell",
        "bXwrkHhURL1VFJdG",
        "LMDIYE0Oa377Qh6Z",
        "6PWnV0Nq4wu7RVBT",
        "_6Aslh2DxfmnRLmP",
    )
]
ptts.set_num_threads(2)
tts, engine = ptts.TTS(str(M), lang="en", quant="q8"), Engine(pathlib.Path(".models"), 2)
for s in S:
    got = collections.Counter()
    for v in V:
        x = tts.synth(spell(s), voice=v)
        n = int(len(x) * 16_000 / 24_000)
        got[
            " ".join(
                str(w.text)
                for w in engine.hear(np.interp(np.arange(n) / 16_000, np.arange(len(x)) / 24_000, x).astype(np.float32))
            )
        ] += 1
    print(f"{s:42} -> " + "  |  ".join(f"{h} x{c}" for h, c in got.most_common()), flush=True)
