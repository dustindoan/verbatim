# SPIKE: RealtimeSTT against verbatim on the NUC (2026-11-30, rerun)

**Question:** could the off-the-shelf [RealtimeSTT](https://github.com/KoljaB/RealtimeSTT) 1.2.0
(Apache-2.0) replace verbatim's live loop, for one person at a time on the trial NUC?

**This replaces an earlier run whose numbers were wrong.** That one timed 3 finals from the wrong
pauses, read a memory peak that counted the install, and concluded from them. Do not reuse its
figures.

**Method** (`run.sh`, `client.py`, `score.py`, `check.py`):
- **Same conditions:** one server at a time in a throwaway container on Coral's apps VM, `--cpus 3`,
  6 GB, on an idle box. Each streamed the whole 100 s synthetic clip in real time, three times, and
  was timed by the same client code.
- **Timing:** from each of the 16 scripted sentences' true end in the audio (`sentences.json`). This
  doesn't depend on how a service cuts speech.
- **Cost:** CPU from the container's cgroup over the clip; memory is its process memory (`anon`), not
  the page cache.
- **RealtimeSTT's setup:** its FastAPI server, Parakeet v2 int8 finals (2 threads) and Nemotron 0.6B
  streaming grey text (1 thread), both sherpa-onnx, CPU-only PyTorch, 0.4 s pause.
  - **A:** as shipped. Its WebRTC detector ends speech, and the server has no option to change that.
  - **B:** A with the recorder's `silero_deactivity_detection=True` (`Dockerfile.silero`, one line).
    Its other server, `stt-server`, defaults to this.
- **C:** verbatim as merged (v. `c54cf61`).

## Results

Ranges are over the three runs. Each sentence is counted from its true end.

| | A: as shipped | B: Silero ends speech | C: verbatim |
| --- | --- | --- | --- |
| Finals in 16 sentences | 4 to 6 | 16 | 16 |
| Final text, p50 | 6.6 to 13.3 s | 1.83 to 1.87 s | 1.65 to 1.71 s |
| Final text, p95 | 23.6 to 28.0 s | 2.5 to 2.6 s | 1.9 to 2.1 s |
| Last words first shown (grey or final), p50 | 0.3 to 0.4 s | **0.3 to 0.4 s** | 1.6 to 1.8 s |
| Last words first shown, p95 | 0.9 to 8.4 s | 2.0 to 2.9 s | 1.9 to 2.1 s |
| Shown text that rewrote itself, over the clip (one run) | | 5 of 133 updates | 31 of 89 |
| Cores | 1.3 to 1.6 | 1.8 to 1.9 | **1.3** |
| Memory (process) | 2.5 to 2.9 GB | 2.2 to 2.3 GB | **1.3 GB** |
| Installed, unpacked | 1.4 GB of Python, 1.7 GB of models | same | 0.3 GB of app, 0.6 GB of models |
| Text, edits against the 308-word script | 50 (words lost) | 13 to 14 | 13 |

- **B and C write the same text.** Their edits are the same ones (digits for "four one seven", "mg").
  Both finish with Parakeet v2.
- **A is not usable.** It didn't cut at pauses, finals came up to 31 s late, sentences were lost, and
  it warned that its per-session audio buffer was full.
- **B's finals are slightly slower than C's:** 0.2 s at the median, about 0.6 s at p95.
- **B's grey text is much sooner.** Its streaming model takes new audio in 560 ms steps (from its name).
  verbatim hears the growing piece again about every 0.6 s, so the last words often arrive only with
  the final (checked by hand on six sentences).
- **Two sentences end in a number** that the scorer couldn't match, in both B and C. They are left out
  of the timings, not counted as misses.
- **B costs more:** about 0.5 core and 1 GB, and it needs a source patch.

## What it would take to use it

- **The protocol is its own,** with no auth and no OpenAI-style route. `stt-server` binds to localhost.
  New API couldn't front it without an adapter.
- **There is no whole-clip route** in that server, which Open WebUI's dictation needs.
- **The server is an example** of 4,321 lines, and B needs a patch to it, since its detector isn't an
  option.
- **Sessions do share the models** through its scheduler, from its source. An earlier note here said
  each session loads its own, which was wrong for this server.
- **In the library itself, `silero_deactivity_detection` is a constructor option,** so a service built on
  `AudioToTextRecorder` directly would need no patch. Whether separate recorders share models was not
  tested.

## Real voices (Dustin's three recordings, on his Mac, natively, RealtimeSTT's Silero setup B)

Words against Parakeet v2 hearing each clip whole, and against Whisper large-v3-turbo. The two
references themselves differ by 38 edits over 258 words, which is the noise floor. Counts only: the
recordings and their text stay on the Mac. Each run streams in real time.

| | B: RealtimeSTT | C: verbatim |
| --- | --- | --- |
| Edits vs Parakeet whole, all three clips, two runs | 46, 48 | 46, 46 |
| Edits vs Whisper large, two runs | 39, 49 | 37, 37 |
| Longest clip, repeated: edits vs Parakeet whole | 22 to 29 over ten runs | 30 in all six |
| Dictated nine-digit number intact, over the runs of that clip | **8 of 10** | **6 of 6** |
| Distinct texts over those runs | 10 | 1 |
| Finals that came back empty | 2 | 0 |

- **On words it is a tie,** within the noise. RealtimeSTT has slightly fewer edits on the longest clip.
- **RealtimeSTT lost two digits of the number in 2 of 10 runs.** Both runs also had an
  `empty_final`: Parakeet returned nothing for a short piece, so whatever it held was gone. The server
  reports it as an error event, but the words are not recovered.
- **It is not repeatable.** RealtimeSTT times silence by the wall clock, so cuts move with timing.
  verbatim counts audio, and wrote the same text six times.

**Weigh this with:**
- **verbatim's rules were tuned on these same recordings,** so 6 of 6 is one deterministic outcome on
  data it has seen, not six independent trials. A different recording could go the other way.
- It was one clip with one number, and the Mac was running about 57 other containers, which could make
  wall-clock cuts worse than on a quiet box.
- **No tuning was done** beyond the one pause-detector setting, so a fix for empty finals may exist.

## What it means

By the rule set before the test ("text no worse"), RealtimeSTT did not pass: it loses spoken digits in some runs.
Words, finals at the median and the cost of adapting it would otherwise have made it a fair choice.

**The part worth borrowing is its streaming grey text:** words about 1.3 s sooner, for about half a
core and 1 GB. sherpa-onnx's streaming recogniser could feed verbatim's interim events without changing
how finals are cut. Not built.

## Not tested

- **Other people's voices.** One speaker's recordings, on one Mac.
- Two people talking at once, background noise, and unsupervised use for hours.
- RealtimeSTT's other servers, and other models for grey text.
