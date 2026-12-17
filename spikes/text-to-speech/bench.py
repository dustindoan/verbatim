# ruff: noqa
# Thrown together for one measurement, and kept as it was run.
"""THROWAWAY SPIKE. Times a speech server, one sentence at a time.
usage: bench.py <pocket|openai> <port> <voice> <label> [runs]   (stdlib only, runs on the box)"""

import http.client, json, pathlib, subprocess, sys, time, uuid, wave

kind, port, voice, label = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
runs = int(sys.argv[5]) if len(sys.argv) > 5 else 3
cont = sys.argv[6] if len(sys.argv) > 6 else None
here = pathlib.Path(__file__).parent
S = json.loads((here / "sentences.json").read_text())


def cpu():
    if not cont:
        return None
    o = subprocess.run(
        ["docker", "exec", cont, "cat", "/sys/fs/cgroup/cpu.stat"], capture_output=True, text=True
    ).stdout
    return int(o.split()[1]) / 1e6


def say(text):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
    if kind == "pocket":
        b = uuid.uuid4().hex
        body = (
            "".join(
                f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
                for k, v in (("text", text), ("voice_url", voice))
            )
            + f"--{b}--\r\n"
        )
        args = ("/tts", body.encode(), {"Content-Type": f"multipart/form-data; boundary={b}"})
    else:
        args = (
            "/v1/audio/speech",
            json.dumps(
                {"model": "kokoro", "voice": voice, "input": text, "response_format": "pcm", "stream": True}
            ).encode(),
            {"Content-Type": "application/json"},
        )
    t = time.monotonic()
    c.request("POST", args[0], args[1], args[2])
    r = c.getresponse()
    if r.status != 200:
        sys.exit(f"{r.status} {r.read()[:300]}")
    data, first = b"", None
    while chunk := r.read1(65536):
        data += chunk
        # First sound: the first audio past a WAV header.
        if first is None and len(data) > 1000:
            first = time.monotonic() - t
    total = time.monotonic() - t
    if data[:4] == b"RIFF":
        data = data[data.index(b"data") + 8 :]
    return first, total, data


say("Warming up.")
rows = []
out = here / "out" / label
out.mkdir(parents=True, exist_ok=True)
for run in range(runs):
    for size, texts in S.items():
        for i, text in enumerate(texts):
            c0 = cpu()
            first, total, pcm = say(text)
            c1 = cpu()
            dur = len(pcm) / 48000
            rows.append(
                dict(
                    label=label,
                    size=size,
                    i=i,
                    run=run,
                    first=round(first, 3),
                    total=round(total, 3),
                    audio=round(dur, 2),
                    cores=round((c1 - c0) / total, 2) if cont else None,
                )
            )
            if run == 0:
                with wave.open(str(out / f"{size}-{i}.wav"), "wb") as w:
                    w.setnchannels(1)
                    w.setsampwidth(2)
                    w.setframerate(24000)
                    w.writeframes(pcm)
(here / "out" / f"{label}.json").write_text(json.dumps(rows))
med = lambda xs: sorted(xs)[len(xs) // 2]
for size in S:
    r = [x for x in rows if x["size"] == size]
    print(
        f"{label:26} {size:6} audio {med([x['audio'] for x in r]):5.2f}s  first {med([x['first'] for x in r]):5.2f}  whole p50 {med([x['total'] for x in r]):5.2f} max {max(x['total'] for x in r):5.2f}  speed {med([x['audio'] / x['total'] for x in r]):4.1f}x (worst {min(x['audio'] / x['total'] for x in r):3.1f}x)  cores {med([x['cores'] for x in r]) if cont else '-'}"
    )
