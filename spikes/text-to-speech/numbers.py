# ruff: noqa
# Thrown together for one measurement, and kept as it was run.
"""THROWAWAY SPIKE: are numbers said right? Each as written, then spelled out; heard back by a second verbatim."""

import json, pathlib, sys, urllib.request as u, uuid, io, wave

B = uuid.uuid4().hex
PAIRS = [
    ("Preheat the oven to 190 degrees.", "Preheat the oven to one hundred and ninety degrees."),
    ("Bake it at 175 for 45 minutes.", "Bake it at one hundred and seventy-five for forty-five minutes."),
    ("It costs $24.99 plus tax.", "It costs twenty-four dollars and ninety-nine cents plus tax."),
    (
        "The meeting is on March 14, 2027 at 3:30 pm.",
        "The meeting is on March fourteenth, twenty twenty-seven at three thirty p m.",
    ),
    ("Take 500 mg twice a day.", "Take five hundred milligrams twice a day."),
    ("The trail is 12.5 km long.", "The trail is twelve point five kilometres long."),
    ("Call 250-555-0147 after 9.", "Call two five zero, five five five, zero one four seven, after nine."),
    (
        "About 1,250 people voted, or 62%.",
        "About one thousand two hundred and fifty people voted, or sixty-two percent.",
    ),
]


def form(url, fields, files=(), head={}):
    b = b""
    for k, v in fields.items():
        b += f'--{B}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    for k, v in files:
        b += (
            f'--{B}\r\nContent-Disposition: form-data; name="{k}"; filename="a.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode()
            + v
            + b"\r\n"
        )
    return u.urlopen(
        u.Request(url, b + f"--{B}--\r\n".encode(), {"Content-Type": f"multipart/form-data; boundary={B}", **head}),
        timeout=90,
    ).read()


def pocket(t, v):
    d = form("http://127.0.0.1:18881/tts", {"text": t, "voice_url": v})
    pcm = d[d.index(b"data") + 8 :]
    f = io.BytesIO()
    w = wave.open(f, "wb")
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(24000)
    w.writeframes(pcm)
    w.close()
    return f.getvalue()


def kokoro(t, v):
    return u.urlopen(
        u.Request(
            "http://127.0.0.1:18882/v1/audio/speech",
            json.dumps({"model": "kokoro", "voice": v, "input": t, "response_format": "wav", "stream": False}).encode(),
            {"Content-Type": "application/json"},
        ),
        timeout=90,
    ).read()


hear = lambda a: json.loads(
    form(
        "http://127.0.0.1:18883/v1/audio/transcriptions",
        {"model": "parakeet-tdt-0.6b-v2"},
        [("file", a)],
        {"Authorization": "Bearer spike-test-key-not-a-secret"},
    )
)["text"]
keep = pathlib.Path(__file__).parent / "numbers"
keep.mkdir(exist_ok=True)
for n, (raw, spelled) in enumerate(PAIRS):
    print("\n" + raw)
    for name, f, t in [("pocket alba, as written", pocket, raw), ("pocket alba, spelled out", pocket, spelled)]:
        a = f(t, "alba")
        (keep / f"{n}-{name.split()[-1]}.wav").write_bytes(a)
        print(f"   {name:26}", hear(a))
    print(f"   {'pocket george, as written':26}", hear(pocket(raw, "george")))
    print(f"   {'pocket george, spelled out':26}", hear(pocket(spelled, "george")))
    a = kokoro(raw, "af_heart")
    (keep / f"{n}-kokoro.wav").write_bytes(a)
    print(f"   {'kokoro, as written':26}", hear(a))
