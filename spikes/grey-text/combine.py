# ruff: noqa: E501, B007
import contextlib
import importlib.util
import io
import itertools
import json
import os
import sys

import numpy as np

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "")
spec = importlib.util.spec_from_file_location("score", H + "score.py")
sys.argv = ["score", "sentences.json"]
with contextlib.redirect_stdout(io.StringIO()):
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
S, norm, edit, pct = m.S, m.norm, m.edit, m.pct
FULL = {
    e[3]: e[4] for e in json.load(open(H + "p2/full.json"))["runs"][0]["events"]
}  # text -> every token; the text is deterministic


def grey_words(ev):  # (time seen, [(word, audio time)])
    out = []
    for e in ev:
        ws, cur = [], None
        for ts, tok in FULL[e[3]]:
            if tok.startswith("▁") or tok.startswith(" ") or cur is None:
                cur = [tok.replace("▁", "").strip(), ts]
                ws.append(cur)
            else:
                cur[0] += tok
        out.append((e[0], [(w, ts) for w, ts in ws]))
    return out


def final_lat(ev):  # a sentence's final: the first final whose text holds the sentence's end
    done = []
    lat = []
    for t, k, i, x in ev:
        if k == "final":
            done.append((t, x))
    words = []
    at = []
    for t, x in done:
        for w in norm(x):
            words.append(w)
            at.append(t)
    truth = [(w, si) for si, s in enumerate(S) for w in norm(s["text"])]
    # align by longest common subsequence
    a, b = [w for w, _ in truth], words
    n, mm = len(a), len(b)
    d = np.zeros((n + 1, mm + 1), np.int32)
    for i in range(n - 1, -1, -1):
        for j in range(mm - 1, -1, -1):
            d[i, j] = d[i + 1, j + 1] + 1 if a[i] == b[j] else max(d[i + 1, j], d[i, j + 1])
    al, i, j = [None] * n, 0, 0
    while i < n and j < mm:
        if a[i] == b[j]:
            al[i] = j
            i += 1
            j += 1
        elif d[i + 1, j] >= d[i, j + 1]:
            i += 1
        else:
            j += 1
    for si, s in enumerate(S):
        hit = [al[k] for k in [k for k, (_, x) in enumerate(truth) if x == si][-3:] if al[k] is not None]
        if hit:
            lat.append(at[max(hit)] - s["end"])
    return lat


def hybrid(vev, gev):  # screen states over time
    items = {}
    fin = []
    for t, k, i, x in vev:
        if k == "stop":
            items[i] = x
        elif k == "final":
            fin.append((t, items.get(i, None), x))
    gw = grey_words(gev)
    pts = sorted({t for t, *_ in gw} | {t for t, *_ in fin})
    st = []
    for p in pts:
        f = [x for c, x in sorted((c if c is not None else 1e9, x) for t, c, x in fin if t <= p)]
        cuts = [c for t, c, x in fin if t <= p and c is not None]
        cut = max(cuts) if cuts else -1
        g = [x for t, x in gw if t <= p]
        cur = g[-1] if g else []
        tail = [w for w, ts in cur if ts > cut - 0.05]
        st.append((p, norm(" ".join(f) + " " + " ".join(tail)), "x"))
    return st


def metrics(st, lab):
    lag = []
    for s in S:
        tail = norm(s["text"])[-3:]
        for t, w, _ in st:
            if t >= s["end"] - 1.5 and sum(x in w[-14:] for x in tail) >= min(2, len(tail)):
                lag.append(t - s["end"])
                break
    changed = 0
    shown = 0
    for (_t0, a, _), (_t1, b, _) in itertools.pairwise(st):
        k = next(
            (i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), min(len(a), len(b))
        )  # words before here are unchanged
        A, B = a[k:][-70:], b[k:][:90]
        n2, m2 = len(A), len(B)
        if n2:
            d2 = np.zeros((n2 + 1, m2 + 1), np.int32)
            for i in range(n2 - 1, -1, -1):
                for j in range(m2 - 1, -1, -1):
                    d2[i, j] = d2[i + 1, j + 1] + 1 if A[i] == B[j] else max(d2[i + 1, j], d2[i, j + 1])
            changed += n2 - int(d2[0, 0])
        shown = max(shown, len(b))
    werr = wn = 0
    truth = []
    for s in S:
        truth += norm(s["text"])
        w = [w for t, w, _ in st if t <= s["end"] + 0.7]
        if w:
            werr += edit(truth[-45:], w[-1][-45:])
            wn += min(45, len(truth))
    print(
        f"{lab:26s} last words shown p50/p95 {pct(lag, 50)}/{pct(lag, 95)} | changed {changed} of {shown} ({changed / max(shown, 1):.0%}) | wrong at +0.7 s {werr / max(wn, 1):.1%}"
    )


def vstate(ev):
    return [(t, w, k) for t, w, k in m.states([e for e in ev if e[1] in ("grey", "final")])]


def load(n):
    return json.load(open(H + f"p2/{n}.json"))


def pool(name, names, gnames=None):
    L = []
    for n in names:
        L += final_lat(load(n)["events"])
    print(f"{name:44s} finals p50/p95 {pct(L, 50)}/{pct(L, 95)}  n={len(L)}")
    return L


for r in (1, 2, 3):
    metrics(vstate(load(f"base1-{r}-a")["events"]), f"today ({r})")
for r in (1, 2, 3):
    metrics(
        hybrid(load(f"with1-{r}-a")["events"], load(f"grey-with1-{r}")["runs"][0]["events"]),
        f"streaming, hops on ({r})",
    )
for r in (1, 2, 3):
    if os.path.exists(H + f"p2/nohopg1-{r}-a.json"):
        metrics(
            hybrid(load(f"nohopg1-{r}-a")["events"], load(f"grey-nohopg1-{r}")["runs"][0]["events"]),
            f"streaming, hops off ({r})",
        )
pool("today, 1 talker", [f"base1-{r}-a" for r in (1, 2, 3)])
pool("today + streaming, 1 talker", [f"with1-{r}-a" for r in (1, 2, 3)])
if os.path.exists(H + "p2/nohop1-1-a.json"):
    pool("no own grey, 1 talker", [f"nohop1-{r}-a" for r in (1, 2, 3)])
    pool("no own grey + streaming, 1 talker", [f"nohopg1-{r}-a" for r in (1, 2, 3)])
    pool("no own grey, 2 talkers", ["nohop2-a", "nohop2-b"])
    pool("no own grey + streaming, 2 talkers", ["nohopg2-a", "nohopg2-b"])
    for n in ("grey-nohopg1-1", "grey-nohopg2"):
        g = load(n)
        print(n, "lateness", [round(x["late"], 2) for x in g["runs"]], "cores", round(g["cores"], 2))
pool("today, 2 talkers", ["base2-a", "base2-b"])
