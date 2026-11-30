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

## 2026-11-30: one hearing per item

**Question:** can each item be settled by one hearing at its pause, as Perennial's dictation spike did?
On the NUC, agreement (two hearings past a pause) settled words in 3 to 13 s.

**Results.** Every run below cut only at pauses. Edits are recounted the same way for every run; the
first count broke on words with an apostrophe.

| How the item at a pause is heard | Edits / 258 | Fillers | The health number |
| --- | --- | --- | --- |
| Agreement, from the run above | 33 | 11 | whole |
| Once, to 1 s past the pause | 33 | 12 | lost "seven four" |
| Once, to 1 s past the pause; a 0.16 s pause after 8 s | 35 | 15 | lost "seven four" |
| Once, at the pause; the next item hears 2 s before it | 34 | 13 | lost "seven four" |
| Once, at the pause, alone: the spike's way | 49 | 20 | whole |
| The same, with the spike's 0.4 s pause and 0.2 s of minimum speech (this PR) | 49 | 26 | whole |

**Why "seven four" was lost:** the context, not the phrase's length. The coral speech session probed
84 windows around the phrase:

| Window | Heard both words |
| --- | --- |
| From after the nines to the end of its pause | 34 of 36 |
| Ending inside or past the next "um" | 17 of 36 (many came back empty) |
| Starting back in the nines | 6 of 24 |

**Heard alone,** pieces lose that context, and the rest of the text gets worse. "we'll see how that
goes" became "let's see", and "go from there" became "for now".

**With the spike's rules matched** (a 0.4 s pause, and items under 0.2 s of speech dropped), "we'll see
how that goes" came back right. "go from there" was still heard as "for now". This is the version in
this PR. Its NUC numbers are in `spikes/nuc-capacity/README.md`.
