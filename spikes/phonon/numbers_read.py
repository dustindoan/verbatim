# ruff: noqa: E501
"""THROWAWAY SPIKE. Does Phonon read numbers right by itself? Compares its own reading of random sentences with
this repo's numbers.py, as text only: no sound. Prints the ones that differ.

uv run --with ptts==0.9.0 python spikes/phonon/numbers_read.py [each] [seed]"""

import collections
import random
import re
import sys

import ptts

from verbatim.speak.numbers import MONTHS, spell

KINDS = {
    "temperature": lambda r: f"Preheat the oven to {r.randrange(100, 500)} degrees.",
    "fahrenheit": lambda r: f"It is {r.randrange(-30, 40)}°C outside and {r.randrange(150, 450)}°F inside.",
    "minutes": lambda r: f"Leave it in for {r.randint(2, 99)} minutes.",
    "price": lambda r: f"The whole thing comes to ${r.randint(1, 400)}.{r.randint(1, 99):02}.",
    "big price": lambda r: f"It sold for ${r.randint(1_000, 9_999_999):,}.",
    "phone": lambda r: f"Her number is {r.randint(200, 999)}-{r.randint(200, 999)}-{r.randrange(10_000):04}.",
    "date": lambda r: f"The meeting is on {r.choice(MONTHS).capitalize()} {r.randint(1, 28)}, {r.randint(1950, 2049)}.",
    "iso date": lambda r: f"It expires on {r.randint(1990, 2049)}-{r.randint(1, 12):02}-{r.randint(1, 28):02}.",
    "time": lambda r: f"The boat leaves at {r.randint(1, 12)}:{r.randrange(60):02} pm.",
    "24h": lambda r: f"The boat leaves at {r.randint(13, 23)}:{r.randrange(60):02}.",
    "percent": lambda r: f"About {r.randint(2, 99)}.{r.randint(1, 9)}% of them agreed.",
    "year": lambda r: f"The school was built in {r.randint(1850, 2025)}.",
    "dose": lambda r: f"Take {r.randrange(5, 1000, 5)} mg twice a day.",
    "thousands": lambda r: f"The town has {r.randint(1_000, 999_999):,} people.",
    "range": lambda r: f"It takes {(a := r.randint(2, 40))}-{a + r.randint(2, 40)} minutes to walk there.",
    "decimal": lambda r: f"The trail is {r.randint(2, 40)}.{r.randint(1, 9)} km long.",
    "ordinal": lambda r: (
        f"She came {(n := r.randint(1, 120))}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')} in the race."
    ),
    "fraction": lambda r: f"Add {r.randint(1, 4)}/{r.choice([2, 3, 4, 8])} cup of sugar.",
    "postcode": lambda r: f"The cafe is at {r.randint(100, 9999)} Dogwood Street.",
}


def words(text: str) -> list[str]:
    said = text.lower().replace("per cent", "percent").replace("kilometer", "kilometre")
    said = re.sub(r"\b([ap])\.?\s?m\b\.?", r"\1 m", said)
    return [
        {"oh": "zero", "o": "zero"}.get(w, w) for w in re.findall(r"[a-z]+|\d+", said) if w not in ("and", "a", "clock")
    ]


if __name__ == "__main__":
    each, rng = int((sys.argv[1:2] or [200])[0]), random.Random(int((sys.argv[2:3] or [1])[0]))
    for rewrites in ("default", "all"):
        same, shown = collections.Counter(), collections.Counter()
        print(f"--- rewrites={rewrites}")
        for kind, make in KINDS.items():
            for _ in range(each):
                text = make(rng)
                theirs, ours = ptts.normalize(text, lang="en", rewrites=rewrites), spell(text)
                if words(theirs) == words(ours):
                    same[kind] += 1
                    continue
                shown[kind] += 1
                if shown[kind] <= 2:
                    print(f"  {kind}: {text}\n     phonon: {theirs}\n     ours:   {ours}")
        print("  " + ", ".join(f"{k} {same[k]}/{each}" for k in KINDS))
