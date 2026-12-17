"""Words the voice misreads, spelled the way it says them right. Pure: text in, text out.

Phonon says "okay" and "OK" as they should be, but "ok" as "oak", "c'mon" as "Simon" and "IMPORTANT" as "I
important" (spikes/phonon). This is the list of what was found, not a set of rules for English: most words, short
forms and initials it was given came out right, and are left alone."""

import re

SAID_AS = {
    "ok": "okay",
    "c'mon": "come on",
    "'em": "them",
    "e.g.": "for example",
    "aww": "aw",
    "er...": "um...",
    "shh": "shush",
}
SHOUTED = ("WOW", "NO", "LOOK", "OUT", "OKAY")  # short ones it trips on; other short capitals may be initials

# As written here, however long the last letter is held ("awwww", "shhhh").
_WORDS = re.compile(
    r"(?<![\w'])(?:" + "|".join(re.escape(w) + (f"{w[-1]}*" if w[-1].isalpha() else "") for w in SAID_AS) + r")(?!\w)",
    re.IGNORECASE,
)
_SHOUTS = re.compile(rf"(?<![\w'])(?:{'|'.join(SHOUTED)}|[A-Z]{{6,}})(?!\w)")


def _said(match: re.Match) -> str:
    written = match[0]
    key = written.lower()
    while key not in SAID_AS:
        key = key[:-1]
    return SAID_AS[key].capitalize() if written[0].isupper() else SAID_AS[key]


def respell(text: str) -> str:
    text = text.replace("’", "'").replace("…", "...")
    return _WORDS.sub(_said, _SHOUTS.sub(lambda m: m[0].capitalize(), text))
