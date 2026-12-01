# ruff: noqa: E501
"""Score grey text. Each run: shown-words timing per scripted sentence, how much shown text was later changed, and how
much of it was wrong when seen. Same truth, same measure for a streaming model and for verbatim's saved runs.
   python score.py sentences.json run.json..."""

import itertools
import json
import re
import sys

import numpy as np

ONES = {
    w: i
    for i, w in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
    )
}
TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10), strict=False))


def norm(t):
    t = re.sub(r"<[^>]*>", " ", t.lower().replace("'", ""))
    t = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", t)
    t = re.sub(r"(\d)/(\d)", r"\1 over \2", t)
    t = re.sub(r"(?<=\w)-(?=\w)", " ", t)
    t = re.sub(r"(\d)\.(\d)", r"\1 point \2", t).replace("%", " percent ").replace("&", " and ")
    out, cur = [], None
    for w in re.findall(r"[a-z]+|\d+", t):
        if w in ONES or w in TENS or w == "hundred":
            v = ONES.get(w, TENS.get(w))
            if w == "hundred":
                cur = (cur or 1) * 100
            elif cur is None:
                cur = v
            elif (cur % 100 == 0 and cur) or (cur % 10 == 0 and 20 <= cur % 100 <= 90 and v < 10):
                cur += v
            else:
                out.append(str(cur))
                cur = v
            continue
        if w == "and" and cur is not None:
            continue
        if cur is not None:
            out.append(str(cur))
            cur = None
        out.append({"mg": "milligrams"}.get(w, w))
    if cur is not None:
        out.append(str(cur))
    return out


def edit(a, b):
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        p, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (x != y))
    return d[-1]


S = json.load(open(sys.argv[1]))


def pct(x, p):
    return round(float(np.percentile(x, p)), 2) if len(x) else None


def states(ev):
    done, grey, st = [], {}, []
    for t, k, i, x in ev:
        if k == "final":
            done.append(x)
            grey.pop(i, None)
        else:
            grey[i] = x
        st.append((t, norm(" ".join(done + list(grey.values()))), k))
    return st


def score(name, ev, rate=None):
    st = states(ev)
    lag, _seen_ok = [], 0
    for s in S:
        tail = norm(s["text"])[-3:]
        for t, w, _ in st:
            if t < s["end"] - 1.5:
                continue
            if sum(x in w[-14:] for x in tail) >= min(2, len(tail)):
                lag.append(t - s["end"])
                break
    # Shown then changed: words in one state that the next state no longer has at that place.
    changed = shown = 0
    for (_t0, a, _), (_t1, b, _) in itertools.pairwise(st):
        lcp = next((i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), min(len(a), len(b)))
        changed += len(a) - lcp if len(a) > lcp else 0
        shown = max(shown, len(b))
    # Wrong when seen: 0.7 s after each sentence ends, the text on screen against the script so far.
    werr = wn = 0
    truth = []
    for s in S:
        truth += norm(s["text"])
        w = [w for t, w, _ in st if t <= s["end"] + 0.7]
        if w:
            e = edit(truth[-45:], w[-1][-45:])
            werr += e
            wn += min(45, len(truth))
    last = st[-1][1]
    print(
        f"{name:34s} shown p50/p95 {pct(lag, 50)}/{pct(lag, 95)} (of {len(lag)}) | changed words {changed} of {shown} shown ({changed / max(shown, 1):.0%}) | wrong at +0.7 s {werr / max(wn, 1):.1%} | final-ish WER {edit(norm(' '.join(x['text'] for x in S)), last) / len(norm(' '.join(x['text'] for x in S))):.1%}"
    )


for f in sys.argv[2:]:
    r = json.load(open(f))
    if "events" in r:
        score("verbatim " + f.split("/")[-1][:-5], r["events"])
    else:
        for _k, x in enumerate(r["runs"][:1]):
            score(f.split("/")[-1][:-5], x["events"])
            print(
                f"{'':34s} cores {r['cores']:.2f}  memory {r['rss_mb']:.0f} MB  load {r['load_s']:.1f} s  worst lateness {max(y['late'] for y in r['runs']):.2f} s"
            )
