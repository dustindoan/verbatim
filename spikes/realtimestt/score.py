"""Score a run by sentence: from each scripted sentence's true end to (a) its last word first shown at all
(grey or final), and (b) the final that holds it. Neither depends on how a service cuts speech.
   python score.py sentences.json run.json..."""

import json
import re
import sys
from itertools import pairwise

import numpy as np

NUM = {
    w: str(i)
    for i, w in enumerate(
        (
            "zero one two three four five six seven eight nine ten eleven twelve thirteen "
            "fourteen fifteen sixteen seventeen eighteen nineteen"
        ).split()
    )
}
TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10), strict=True))


def norm(s):
    out = []
    for t in re.findall(r"[a-z0-9]+", s.lower().replace("'", "")):
        out.append(t)
    return out


sents = json.load(open(sys.argv[1]))  # [{"text","end"}]


def lcs_align(a, b):  # index in b each word of a matches, or None
    n, m = len(a), len(b)
    d = np.zeros((n + 1, m + 1), dtype=np.int32)
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            d[i, j] = d[i + 1, j + 1] + 1 if a[i] == b[j] else max(d[i + 1, j], d[i, j + 1])
    out, i, j = [None] * n, 0, 0
    while i < n and j < m:
        if a[i] == b[j]:
            out[i] = j
            i += 1
            j += 1
        elif d[i + 1, j] >= d[i, j + 1]:
            i += 1
        else:
            j += 1
    return out


def pct(x, p):
    return round(float(np.percentile(x, p)), 2) if len(x) else None


agg = {}
for f in sys.argv[2:]:
    r = json.load(open(f))
    ev = r["events"]
    fin = [(t, x) for t, k, i, x in ev if k == "final" and x.strip()]
    fw = [(w, t) for t, x in fin for w in norm(x)]
    script = [(w, si) for si, s in enumerate(sents) for w in norm(s["text"])]
    al = lcs_align([w for w, _ in script], [w for w, _ in fw])
    final_lag, missed = [], 0
    for si, s in enumerate(sents):
        # The final that holds this sentence's end: its last three words that were recognised at all.
        idx = [k for k, (_, x) in enumerate(script) if x == si]
        hit = [al[k] for k in idx[-3:] if al[k] is not None]
        if not hit:
            missed += 1
            continue
        final_lag.append(fw[max(hit)][1] - s["end"])
    # First shown: the earliest event whose text holds the sentence's last recognised word, judged on the
    # whole shown text at that moment (finals so far + newest grey of any item not yet final).
    shown_lag = []
    states, done, grey = [], [], {}
    for t, k, i, x in ev:
        if k == "final":
            done.append(x)
            grey.pop(i, None)
        elif k == "grey":
            grey[i] = x
        else:
            continue
        states.append((t, norm(" ".join(done + list(grey.values())))))
    for si, s in enumerate(sents):
        want = norm(" ".join(x["text"] for x in sents[: si + 1]))
        tail = [w for w in norm(s["text"])][-3:]
        base = len(want)
        for t, words in states:
            if t < s["end"] - 1.5:
                continue
            win = words[-14:]
            if sum(w in win for w in tail) >= 2:
                shown_lag.append(t - s["end"])
                break
    greys = [t for t, k, *_ in ev if k == "grey"]
    gaps = [b - a for a, b in pairwise(greys) if 0.02 < b - a < 5]
    r_ = dict(
        finals=len(fin),
        final=(pct(final_lag, 50), pct(final_lag, 95), round(max(final_lag), 2) if final_lag else None),
        shown=(pct(shown_lag, 50), pct(shown_lag, 95)),
        sentences_without_final=missed,
        grey=(pct(gaps, 50), pct(gaps, 95)),
        cores=round(r["cores"], 2) if r["cores"] else None,
        anon_mb=round(r["anon_peak_mb"]),
    )
    print(f.split("/")[-1], r_)
