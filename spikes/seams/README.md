# SPIKE: where live items meet (2026-11-29)

**Question:** how close does live text come to Parakeet v2 hearing the same clip whole, and what goes
wrong where one live item ends and the next begins?

**Method:** `eval.py` streams Dustin's three recordings from Perennial's dictation spike (30, 61 and
112 s) through a running `verbatim`, in real time. It diffs the completed text against v2 int8
hearing each clip whole (Perennial's `v3-compare.jsonl`), and counts fillers (um, uh, mm-hmm) apart
from content. The runs were on an M1 Pro whose load average was 25 to 38, so timings mean nothing
here; the text does.

The recordings are someone's voice: they stay in Perennial's folder and are never copied here.

## What was found, in order

| Version | What went wrong at the seams | Edits / fillers |
| --- | --- | --- |
| Cut at the last settled word, the next item from there | Words twice across a cut: "mention that in / In Campbell River", "And / And my name". With only one word settled, the cut fell inside audio still being spoken. | not measured |
| Cut in the window's quietest moment, final hearing up to the cut | "uh use a couple names" with no context became "I'm gonna use a couple names"; more ums; a 32 ms quiet frame inside a word was chosen as the cut | not measured |
| + 2 s of left context for the next item, keeping words that start after the cut | Seams cleaner; but "seven four" of a health number vanished: neither item kept it | 35 / 22 |
| + 1 s of right context for the item cut | Still lost: the two hearings put "seven" on either side of the cut, because each hearing's 80 ms frame grid started where its audio did | (same) |
| **+ every hearing and cut on one 80 ms grid, and a quiet run of at least 0.22 s to cut in** | **The health number whole, all nine digits; whole-clip v2 dropped a nine. No words twice, none lost.** | **30 / 11** |

**Of the last run's 30 edits over 258 words,** most are formatting: numbers in words where the whole
clip has digits, "gonna" for "going to", "on board" for "onboard". The rest
are things v2 varies on by itself: "that" for "this", a "you know" or "a like a" kept or dropped, and
an "and" or "so" that was said.

**Fillers come back in shorter hearings.** v2 heard 112 s whole and wrote no ums. Heard in the
service's pieces of 15 s or less (live) or 30 s (whole clips), it writes some. The last run wrote 11
over the three clips.

The raw outputs of the two measured runs (`run-*.txt`) stay out of the repository, because they
quote the recordings.
