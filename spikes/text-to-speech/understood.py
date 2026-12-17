# ruff: noqa
# Thrown together for one measurement, and kept as it was run.
"""THROWAWAY SPIKE: have a second verbatim (test key) write down every clip; count word errors."""

import json, pathlib, re, sys, urllib.request as u, uuid

here = pathlib.Path(__file__).parent
S = json.loads((here / "sentences.json").read_text())
NUM = {"190": "one hundred and ninety"}


def norm(t):
    t = t.lower().replace("’", "'")
    for a, b in NUM.items():
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9' ]", " ", t).replace(" and ", " ").split()


def hear(p):
    b = uuid.uuid4().hex
    body = (
        (
            f'--{b}\r\nContent-Disposition: form-data; name="model"\r\n\r\nparakeet-tdt-0.6b-v2\r\n--{b}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\nContent-Type: audio/wav\r\n\r\n'
        ).encode()
        + p.read_bytes()
        + f"\r\n--{b}--\r\n".encode()
    )
    return json.load(
        u.urlopen(
            u.Request(
                "http://127.0.0.1:18883/v1/audio/transcriptions",
                body,
                {
                    "Authorization": "Bearer spike-test-key-not-a-secret",
                    "Content-Type": f"multipart/form-data; boundary={b}",
                },
            ),
            timeout=60,
        )
    )["text"]


def dist(a, b):
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        p, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (x != y))
    return d[-1]


for d in sorted(x for x in (here / "out").iterdir() if x.is_dir()):
    e = n = 0
    bad = []
    for size, ts in S.items():
        for i, t in enumerate(ts):
            h = hear(d / f"{size}-{i}.wav")
            k = dist(norm(t), norm(h))
            e += k
            n += len(norm(t))
            if k:
                bad.append(f"{size}-{i}: {h}")
    print(f"{d.name}: {e} of {n} words wrong")
    [print("    ", b) for b in bad]
for p in sorted((here / "listen").glob("*.wav")):
    print(p.stem, "|", hear(p))
