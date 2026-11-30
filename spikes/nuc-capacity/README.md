# SPIKE: verbatim on the NUC (2026-11-30)

**Question:** with verbatim itself (not the 2026-11-27 spike's simpler loop), how soon do words
settle after a pause when 1 to 7 people dictate at once on the NUC, and does anything else on the box
notice?

**Method:** a throwaway container on Coral's apps VM (i7-7567U, 2 cores and 4 threads), capped as
Coral would run it: `--cpus 3 --memory 3g`, read-only, two workers of one thread each.
- `load.py` runs k talkers. Each streams `live.wav` in real time, without stopping, from its own
  point. The clip is the 27th's: synthetic speech from `script.txt` via macOS `say`, 100 s with 15
  pauses of mostly 0.7 s.
- **"Final"** is counted from when the pause is detected (0.5 s after the voice stops), as on the
  27th. It is measured from the `speech_stopped` time, so for an item cut mid-speech it counts from
  the cut.
- **Neighbours:** `probe.sh` is the 27th's.
- **Afterwards:** the container, the images and the files were removed, and nothing in Coral changed.

## Results

**Whole clips:** about 5× real time (30 s in 5.6 to 6.2 s; 100 s, 4 pieces, in 19.7 s).
- That is the 27th's figure for one thread (5.3×), not its two-thread best (9.6×).
- A clip runs on one worker, and a worker has one thread.

**Live, the first run.** Pauses never cut and items ran to 15 s. A pause cut only if two hearings
past it came back while the silence lasted. On the NUC that almost never happens in a 0.7 s pause,
so finals took 5 to 8 s at the median. An item opened by a forced cut in trailing silence also never
closed. Both were fixed (`claude/nuc-pause-cuts`): a pause now stays a place to cut after speech
goes on, and a forced cut keeps the silence it was cut in.

**Live, after the fix:**

| Talking at once | Final p50 / p95 / max | 2026-11-27 loop, p50 / p95 | Grey text every, p50 / p95 | Cores | Cuts at a pause |
| --- | --- | --- | --- | --- | --- |
| 1 | 3.1 / 6.8 / 7.3 s | 1.1 / 1.7 s | 1.4 / 1.9 s | 1.4 | 7 of 10 |
| 2 | 3.7 / 6.7 / 6.8 s | 1.5 / 2.1 s | 1.7 / 2.4 s | 2.1 | 6 to 7 of 9 |
| 3 | 7.1 / 10.0 / 10.9 s | 1.5 / 2.6 s | 1.2 / 3.3 s | 2.2 | 1 to 2 of 9 |
| 4 | 10.2 / 12.3 / 12.9 s | 1.6 / 2.5 s | 1.2 / 3.0 s | 2.2 | 1 to 2 of 9 |
| 6 | 12.8 / 16.1 / 16.9 s | 1.8 / 3.2 s | 1.5 / 5.9 s | 2.2 | |
| 7 | the seventh refused, `server_busy` | | | | |

- **Text held under load.** Each talker wrote 152 to 193 words, and talker 0 wrote the same count
  (155 to 157) at every load.
- **Neighbours, at six talkers against idle:**
  - the status page through the switchboard, p50 / p95 / max: 34 / 44 / 178 ms, against
    29 / 37 / 73 ms idle;
  - Atoll's ping from Proxmox, avg / max: 0.19 / 2.1 ms, against 0.16 / 0.26 ms idle.

## What it means

**Settling by agreement costs too much on this CPU.**
- A pause settles only when two hearings past it agree, where the 27th's loop needed one.
- From three talkers on, hearings are scarce: interims are skipped and pauses stop settling. Items
  then run to the 15 s limit, each hearing gets longer, and finals drift to 10 to 16 s.
- **The CPU isn't the limit:** never more than 2.2 of the 3 cores.

**Levers, not yet tried:**
1. **One hearing per item, like the 27th's loop, but with context on both sides.**
   - Cut at every pause of 0.5 s.
   - Hear the item once more, 1 s after the pause began, keeping the words that start before it. The
     next item hears 2 s before the cut.
   - This is how forced cuts already work, and on Dustin's recordings they lost and repeated nothing.
   - Its cost is one final hearing per item, as on the 27th.
2. **A third worker,** so the third core is used.
3. **Interims only every other hop,** under load.

The raw outputs (`run-*.jsonl`) stay out of the repository with the other spikes', though these
quote only the synthetic clip.

## 2026-11-30, later: one hearing per item, the spike's way (the version in this PR)

The settling was replaced:
- each item is cut at a pause (0.4 s, or 0.16 s once it has run 8 s);
- it is heard once, on its own, to the end of that silence;
- an item with under 0.2 s of speech is dropped.

Dustin set the scope: the NUC serves one person at a time, as a trial host, so only 1 and 2 talkers
were run. "Final" here is counted from when the voice stopped, so it compares with the 27th's figure
plus its 0.5 s pause.

| Talking at once | Final p50 / p95 / max | The 27th's loop, same measure | Grey text every, p50 / p95 | Cores | Words |
| --- | --- | --- | --- | --- | --- |
| 1 | 1.5 / 2.4 / 2.9 s | 1.6 / 2.2 s | 0.73 / 1.24 s | 1.25 | 155 |
| 2 | 1.9 / 2.7 / 2.8 s | 2.0 / 2.6 s | 0.85 / 1.56 s | 2.17 | 155, 156 |

Every cut fell at a pause. No item was left open.
