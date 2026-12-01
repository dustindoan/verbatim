# ruff: noqa
import concurrent.futures as cf
import json
import os
import sys
import wave

import numpy as np

sys.path.insert(0, os.path.expanduser("~/Dev/personal/verbatim/src"))
import inspect
from pathlib import Path

from verbatim.engine import Engine
from verbatim.words import join

C = os.path.expanduser("~/Dev/personal/perennial/spikes/dictation/clips/")
H = os.path.expanduser("~/Dev/personal/scratch/grey-text/real/")
n = "20261127-134741"
w = wave.open(C + n + ".wav")
x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
eng = (
    Engine(Path(os.path.expanduser("~/Dev/personal/verbatim/.models")), threads=1)
    if "threads" in inspect.signature(Engine.__init__).parameters
    else Engine(Path(os.path.expanduser("~/Dev/personal/verbatim/.models")))
)
stops = [e[3] for e in json.load(open(H + f"nohop-{n}.json"))["events"] if e[1] == "stop"]
wins = []
s = 0.0
for (
    c
) in stops:  # the windows as a final would be heard: from 0.3 s before the last cut's silence to the cut plus its pause
    wins.append((max(0, s - 0.3), min(len(x) / 16000, c + 0.4)))
    s = c


def hear(a, b):
    return join(eng.hear(x[int(a * 16000) : int(b * 16000)], a))


alone = [hear(a, b) for a, b in wins]
again = [hear(a, b) for a, b in wins]
print("alone twice identical:", alone == again, len(wins), "windows")


def pair(i):  # the same window with another hearing running beside it on a second thread
    a, b = wins[i]
    with cf.ThreadPoolExecutor(2) as p:
        o = p.submit(hear, max(0, a - 6), b)
        r = p.submit(hear, a, b)
        t = r.result()
        o.result()
        return t


con = [pair(i) for i in range(len(wins))]
d = [i for i in range(len(wins)) if con[i] != alone[i]]
print("with another hearing alongside, windows whose text changed:", len(d), "of", len(wins))
con2 = [pair(i) for i in range(len(wins))]
print("concurrent run repeatable:", con2 == con)
