# SPIKE: Phonon or Pocket TTS? (2026-12-17)

**Question:** Phonon grew out of Pocket TTS and sounds good in a browser. Should it replace Pocket TTS here?

**Answer: yes.** It is as quick on the NUC and uses as much memory, with more voices, one licence, a fifth of the
download and no second program to look after. **It still needs its numbers spelled out, and a few words too.**

## Speed

On the NUC (i7-7567U), each in a container with 2 CPUs and no network (`bench.py`):

| | Phonon, 1 thread | Phonon, 2 threads | Pocket TTS, 1 thread |
| --- | --- | --- | --- |
| A sentence of 4 to 5 s, whole, p50 / max | 1.17 / 1.41 s | 0.97 / 1.12 s | 0.94 / 1.15 s |
| First sound | 0.07 s | 0.05 s | 0.17 s |
| Faster than it plays | 4.4 times | 5.3 times | 4.4 times |
| Memory, peak | 299 MB | 331 MB | 255 MB |

Phonon's readings of the same sentence are longer, so it has more to make.

## The built service on the NUC

Run as Coral runs verbatim: read-only, uid 10001, `cpus: 3`, 3 GB, on a network with no way out. Ready 6 s after it
starts, both sides checked. None of the text was in its log. Both sides at once inside the one limit
(`together-built.sh`, 60 s each):

| | Alone | Together, two runs |
| --- | --- | --- |
| Dictated words settle, p50 / p95 | 1.60 / 2.15 s | 2.74 / 3.41 and 2.73 / 3.10 s |
| Words written | 155 | 155 and 155 |
| Spoken sentence, whole, p50 / p95 | 1.22 / 1.58 s | 1.66 / 2.83 and 1.58 / 2.35 s |

## Numbers

228 sentences of 19 kinds, 6 voices, read back by Parakeet (`numbers_heard.py`, `numbers_read.py`):
- **As written,** 202 came back right. The rest held real errors: "930 mg" as "9000 mg", "May 5" as "May 3", "1/2 cup"
  as "1 talv".
- **Spelled out by `speak/numbers.py`,** 211 did, and the other 17 differ only in how they were written down.
- Five of the wrong ones, ten times each (`repeats.py`): as written 16 of 50 right, spelled out 48 of 50.

## Words

About 100 sentences of informal words, short forms, initials and shouting, in 4 or 6 voices (`awkward.py`):
- **Wrong every time or nearly:** "ok" (as "oak"), "c'mon" ("Simon"), "'em" ("him"), "er..." ("error"), "aww" ("oh
  well"), "IMPORTANT" ("I important"). **Often:** "e.g.", "shh", "WOW", "LOOK OUT", "NO", "OKAY".
- `speak/respell.py` lists those. It takes 0.3 ms on a text of 4,000 characters; spelling the numbers takes 5 ms.
- **Right already:** "gonna", "y'all", "Dr.", "St.", "etc.", "vs.", "approx.", "Feb.", NASA, FAQ, PDF, USB, "Wi-Fi", "w/o",
  "24/7", and emphasis such as NOT, NEVER and FIRST.
- **Left as it is:** bare noises ("argh", "psst", "tsk") come out as odd noises.

## Not tested

- How it sounds in this service: that is for a person to judge.
- Open WebUI or New API in the path.
