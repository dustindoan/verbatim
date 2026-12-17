"""Are numbers said right? Sentences with random numbers of every kind go through a running verbatim:
it says them, then writes down what it hears. Prints every one that came back different.

usage: VERBATIM_API_KEY=... uv run python spikes/text-to-speech/heard.py http://127.0.0.1:8000 [each] [seed]"""

import collections
import os
import random
import re
import sys

import httpx

from verbatim.speak.numbers import MONTHS, spell

KINDS = {
    "temperature": lambda r: f"Preheat the oven to {r.randrange(100, 500)} degrees.",
    "minutes": lambda r: f"Leave it in for {r.randint(2, 99)} minutes.",
    "price": lambda r: f"The whole thing comes to ${r.randint(1, 400)}.{r.randint(1, 99):02}.",
    "phone": lambda r: f"Her number is {r.randint(200, 999)}-{r.randint(200, 999)}-{r.randrange(10_000):04}.",
    "date": lambda r: f"The meeting is on {r.choice(MONTHS)} {r.randint(1, 28)}, {r.randint(1950, 2049)}.",
    "time": lambda r: f"The boat leaves at {r.randint(1, 12)}:{r.randrange(60):02} pm.",
    "percent": lambda r: f"About {r.randint(2, 99)}.{r.randint(1, 9)}% of them agreed.",
    "year": lambda r: f"The school was built in {r.randint(1850, 2025)}.",
    "dose": lambda r: f"Take {r.randrange(5, 1000, 5)} mg twice a day.",
    "thousands": lambda r: f"The town has {r.randint(1_000, 999_999):,} people.",
    "range": lambda r: f"It takes {(a := r.randint(2, 40))}-{a + r.randint(2, 40)} minutes to walk there.",
    "decimal": lambda r: f"The trail is {r.randint(2, 40)}.{r.randint(1, 9)} km long.",
}
VOICES = ("alba", "vera", "george", "michael", "jane", "stuart_bell")


def words(text: str) -> list[str]:
    """What was said, however it was written. The two sides may also differ in an "and", in "oh" for a
    zero, and in how they spell a kilometre."""
    said = re.sub(r"(\d)[.:](\d\d)\.? ?[Pp]\.?[Mm]\b\.?", r"\1:\2 pm", text.replace("per cent", "percent"))
    said = re.findall(r"[a-z]+", spell(said).lower().replace("kilometer", "kilometre").replace("pm", "p m"))
    return [{"oh": "zero", "o": "zero"}.get(w, w) for w in said if w not in ("and", "clock")]


url, each, seed = sys.argv[1], int((sys.argv[2:3] or [10])[0]), int((sys.argv[3:4] or [1])[0])
rng, right = random.Random(seed), collections.Counter()
with httpx.Client(headers={"Authorization": f"Bearer {os.environ['VERBATIM_API_KEY']}"}, timeout=120) as http:
    for kind, make in KINDS.items():
        for n in range(each):
            text, voice = make(rng), VOICES[n % len(VOICES)]
            body = {"model": "pocket-tts", "input": text, "voice": voice, "response_format": "wav"}
            clip = http.post(f"{url}/v1/audio/speech", json=body).raise_for_status().content
            r = http.post(
                f"{url}/v1/audio/transcriptions",
                data={"model": "parakeet-tdt-0.6b-v2"},
                files={"file": ("a.wav", clip)},
            )
            heard = r.raise_for_status().json()["text"]
            if words(heard) == words(text):
                right[kind] += 1
            else:
                print(f"{kind} ({voice})\n  given: {text}\n  said:  {spell(text)}\n  heard: {heard}", flush=True)
print(
    "\n".join(f"{kind:12} {right[kind]}/{each}" for kind in KINDS), f"\n{'all':12} {right.total()}/{each * len(KINDS)}"
)
