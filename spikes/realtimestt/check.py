import difflib
import json
import re
import sys

OUT = sys.argv[1].rstrip("/") + "/"
sents = json.load(open(OUT + "sentences.json"))
ONES = {
    w: i
    for i, w in enumerate(
        (
            "zero one two three four five six seven eight nine ten eleven twelve thirteen "
            "fourteen fifteen sixteen seventeen eighteen nineteen"
        ).split()
    )
}
TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10), strict=True))
ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "fourteenth": 14}


def toks(t):
    t = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", t.lower().replace("'", ""))
    t = re.sub(r"(\d)/(\d)", r"\1 over \2", t)
    t = re.sub(r"(?<=\w)-(?=\w)", " ", t)
    t = re.sub(r"(\d)\.(\d)", r"\1 point \2", t).replace("%", " percent ")
    out, cur = [], None
    for w in re.findall(r"[a-z]+|\d+", t):
        if w in ORD:
            w = str(ORD[w])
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
        out.append(w)
    if cur is not None:
        out.append(str(cur))
    return out


ref = toks(" ".join(s["text"] for s in sents))
print("script words", len(ref))
for n in ("A-live-1", "B-live-1", "B-live-2", "B-live-3", "C-live-1", "C-live-2", "C-live-3"):
    r = json.load(open(OUT + n + ".json"))
    hyp = toks(" ".join(x for _, k, _, x in r["events"] if k == "final"))
    ops = [
        (o, " ".join(ref[a:b]), " ".join(hyp[c:d]))
        for o, a, b, c, d in difflib.SequenceMatcher(a=ref, b=hyp, autojunk=False).get_opcodes()
        if o != "equal"
    ]
    e = sum(max(len(a.split()), len(b.split())) for _, a, b in ops)
    print(n, "words", len(hyp), "edits", e, f"({e / len(ref):.1%})")
    if n.endswith("-1"):
        print("   ", ops[:14])
print("--- by hand: when each sentence's last words first show, and as what")
for n in ("B-live-1", "C-live-1"):
    r = json.load(open(OUT + n + ".json"))
    print(n)
    for s in sents[:6]:
        w = [x for x in re.findall(r"[a-z0-9]+", s["text"].lower())][-1]
        hits = [
            (round(t - s["end"], 2), k, x[-45:])
            for t, k, i, x in r["events"]
            if k in ("grey", "final") and s["end"] - 2 < t < s["end"] + 4 and re.search(rf"\b{w}\b", x.lower()[-30:])
        ]
        print(
            "  end",
            s["end"],
            "last word",
            repr(w),
            "->",
            hits[0] if hits else None,
            "| final:",
            next(((round(t - s["end"], 2)) for t, k, i, x in r["events"] if k == "final" and t > s["end"] - 1), None),
        )
