# ruff: noqa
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
norm, edit, pct = m.norm, m.edit, m.pct


def items(ev):
    stop = {i: x for t, k, i, x in ev if k == "stop"}
    return sorted(
        [(t, stop.get(i), x) for t, k, i, x in ev if k == "final"], key=lambda z: z[1] if z[1] is not None else 1e9
    )


def today(ev):  # grey replaces per item; finals ordered by where they were cut
    stop = {i: x for t, k, i, x in ev if k == "stop"}
    done, grey, st = [], {}, []
    for t, k, i, x in ev:
        if k == "final":
            done.append((stop.get(i, 1e9), x))
            grey.pop(i, None)
        elif k == "grey":
            grey[i] = x
        else:
            continue
        st.append((t, norm(" ".join(x for _, x in sorted(done)) + " " + " ".join(grey.values())), k))
    return st


def hybrid(vev, gev):
    fin = [(t, c, x) for t, c, x in items(vev)]
    gw = []
    for e in gev:
        ws, cur = [], None
        for ts, tok in e[4]:
            if tok.startswith("▁") or tok.startswith(" ") or cur is None:
                cur = [tok.replace("▁", "").strip(), ts]
                ws.append(cur)
            else:
                cur[0] += tok
        gw.append((e[0], ws))
    st = []
    for p in sorted({t for t, *_ in gw} | {t for t, *_ in fin}):
        f = [x for c, x in sorted((c if c is not None else 1e9, x) for t, c, x in fin if t <= p)]
        cuts = [c for t, c, x in fin if t <= p and c is not None]
        cut = max(cuts) if cuts else -1
        g = [x for t, x in gw if t <= p]
        st.append((p, norm(" ".join(f) + " " + " ".join(w for w, ts in (g[-1] if g else []) if ts > cut - 0.05)), "x"))
    return st


def metrics(st, its):
    lag, werr, wn = [], 0, 0
    truth = []
    for _t, c, x in its:
        tw = norm(x)
        truth += tw
        if c is None:
            continue
        if len(tw) >= 3:
            for a, w, _ in st:
                if a >= c - 1.5 and sum(z in w[-14:] for z in tw[-3:]) >= 2:
                    lag.append(a - c)
                    break
        cur = [w for a, w, _ in st if a <= c + 0.7]
        if cur:
            werr += edit(truth[-25:], cur[-1][-25:])
            wn += min(25, len(truth))
    changed = shown = 0
    for (_, a, _), (_, b, _) in itertools.pairwise(st):
        k = next((i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), min(len(a), len(b)))
        A, B = a[k:][-70:], b[k:][:90]
        if A:
            d = np.zeros((len(A) + 1, len(B) + 1), np.int32)
            for i in range(len(A) - 1, -1, -1):
                for j in range(len(B) - 1, -1, -1):
                    d[i, j] = d[i + 1, j + 1] + 1 if A[i] == B[j] else max(d[i + 1, j], d[i, j + 1])
            changed += len(A) - int(d[0, 0])
        shown = max(shown, len(b))
    return lag, werr, wn, changed, shown


def show(lab, rows):
    L = [x for r in rows for x in r[0]]
    print(
        f"{lab:26s} shown after the voice stops p50/p95 {pct(L, 50)}/{pct(L, 95)} (n={len(L)}) | changed {sum(r[3] for r in rows)} of {sum(r[4] for r in rows)} ({sum(r[3] for r in rows) / max(sum(r[4] for r in rows), 1):.0%}) | wrong at +0.7 s {sum(r[1] for r in rows) / max(sum(r[2] for r in rows), 1):.1%}"
    )


A, B, G, per = [], [], [], []
for n in ("20261127-134108", "20261127-134336", "20261127-134741"):
    b = json.load(open(H + f"real/base-{n}.json"))["events"]
    v = json.load(open(H + f"real/nohop-{n}.json"))["events"]
    g = json.load(open(H + f"real/grey-{n}.json"))["runs"][0]
    A.append(metrics(today(b), items(b)))
    B.append(metrics(hybrid(v, g["events"]), items(v)))
    per.append(
        (
            n[-6:],
            "cores",
            round(json.load(open(H + f"real/grey-{n}.json"))["cores"], 2),
            "stream lateness",
            round(g["late"], 2),
            "finals base/nohop",
            len(items(b)),
            len(items(v)),
        )
    )
show("today", A)
show("streaming + finals", B)
print(per)
# does the final text stay the same with verbatim's own re-hearing off?
for n in ("20261127-134108", "20261127-134336", "20261127-134741"):
    b = " ".join(x for _, _, x in items(json.load(open(H + f"real/base-{n}.json"))["events"]))
    v = " ".join(x for _, _, x in items(json.load(open(H + f"real/nohop-{n}.json"))["events"]))
    print(n[-6:], "finals identical:", b == v, "| edits", edit(norm(b), norm(v)), "of", len(norm(b)))
print("\n--- with fillers removed everywhere, per clip")
FILL = {"um", "uh", "er", "ah", "mm", "hmm", "mmhmm", "uhm", "like"} - {"like"}
orig = m.norm


def nofill(t):
    return [w for w in orig(t) if w not in FILL]


norm = nofill
m.norm = nofill
for n in ("20261127-134108", "20261127-134336", "20261127-134741"):
    b = json.load(open(H + f"real/base-{n}.json"))["events"]
    v = json.load(open(H + f"real/nohop-{n}.json"))["events"]
    g = json.load(open(H + f"real/grey-{n}.json"))["runs"][0]["events"]
    show(f"{n[-6:]} today", [metrics(today(b), items(b))])
    show(f"{n[-6:]} streaming", [metrics(hybrid(v, g), items(v))])
print("\n--- against Whisper large's whole-clip text (an independent reference), no fillers")
C = os.path.expanduser("~/Dev/personal/perennial/spikes/dictation/clips/results.jsonl")
refs = {}
for l in open(C):
    d = json.loads(l)
    if "results" in d:
        for r in d["results"]:
            if r["label"] == "Whisper large-v3-turbo":
                refs[d["clip"][:-4]] = r["text"]
tot = {"stream": 0, "base finals": 0, "nohop finals": 0}
N = 0
for n in refs:
    w = nofill(refs[n])
    N += len(w)
    s = nofill(json.load(open(H + f"real/grey-{n}.json"))["runs"][0]["events"][-1][3])
    tot["stream"] += edit(w, s)
    for k, f in (("base finals", "base"), ("nohop finals", "nohop")):
        tot[k] += edit(w, nofill(" ".join(x for _, _, x in items(json.load(open(H + f"real/{f}-{n}.json"))["events"]))))
print({k: f"{v} edits ({v / N:.1%})" for k, v in tot.items()}, "over", N, "words")
g = json.load(open(H + "real/grey-20261127-134741.json"))["runs"][0]["events"][-1][3]
print(
    "fillers the streaming model wrote, all clips:",
    sum(
        sum(
            w in {"um", "uh", "uhm"}
            for w in orig(json.load(open(H + f"real/grey-{n}.json"))["runs"][0]["events"][-1][3])
        )
        for n in refs
    ),
)
