# SPIKE: a streaming model for grey text, on the NUC (2026-12-01)

**Question:** can a streaming model show words sooner than verbatim's own grey text, which hears the
growing item again every 0.6 s, without showing more wrong words or slowing the finals?

**Adopt only if**, with one talker on the NUC (written down before the runs):
1. the last words of a sentence show at least 1 s sooner at the median;
2. no more of what it shows is later changed or wrong;
3. it costs at most 1 more core and 1.2 GB;
4. finals get no more than 0.3 s slower at p95;
5. its licence allows a build into an image.

**Method:** Coral's apps VM, isolated (no outside network while running), everything under one 3-core
limit, the same 100 s synthetic clip as `../nuc-capacity`, three runs with one talker and one run with
two. Timed from each scripted sentence's true end (`../realtimestt/sentences.json`). sherpa-onnx 1.13.4,
int8, one thread. Scripts: `grey.py` (the model alone), `live2.py` (verbatim driven live), `phase2.sh`
and `phase2b.sh` (both together, without and with verbatim's own grey text turned off), `combine.py`
(the combined screen), `score.py`.

**Candidates:** `nemotron-speech-streaming-en-0.6b` at 560 ms and 160 ms steps, and
`nemotron-3.5-asr-streaming-0.6b` at 560 ms.

## Results

The model alone, one talker:

| | English 560 ms | 3.5 560 ms | English 160 ms |
| --- | --- | --- | --- |
| Last words shown, p50 / p95 | 0.13 / 0.61 s | 0.23 / 0.55 s | could not keep up (52 s behind) |
| Cores, memory | 0.58, 983 MB | 0.53, 994 MB | 1.0, 995 MB |

English 560 ms, the only one carried on, with verbatim's finals replacing its text at each cut:

| | Today | Streaming, own grey text off |
| --- | --- | --- |
| Last words shown, p50 / p95 | 1.7 / 2.1 s | **0.17 / 0.9 s** |
| Words later changed | 16 to 17% | 14% |
| Screen wrong 0.7 s after a sentence | 21 to 22% | **10 to 11%** |
| Finals, p50 / p95 | 1.73 / 2.17 s | 1.74 / 1.96 s |
| Cores | 1.2 | **0.76** |

- With verbatim's own grey text left on, streaming slowed the finals to 1.98 / 2.71 s. It has to
  replace it, not join it.
- **Two talkers:** finals p95 3.8 s against 2.5 s today, and the streaming text fell 1.5 s behind.
- The text is deterministic: the same clip gave the same words under load.
- Its own mistakes while grey include dropping the first word ("Is a test"), "temperation" for
  "temperature" and "blood press" for "blood pressure". Parakeet's final corrects them.

**On the synthetic clip it passes. On real voices it fails rule 2, so it isn't adopted.** The licence ("NVIDIA Open Model License") allows commercial
use and redistribution with an attribution notice and a copy of the agreement; NVIDIA can revise it.
(Read by a layperson.)

## Real voices (three recordings, on the Mac, natively; counts only, the recordings stay there)

verbatim's own finals are the truth, since there is no script.

| | Today | Streaming |
| --- | --- | --- |
| Words later changed | 23% | **39%** |
| Wrong at +0.7 s | 11.6% | 14.2% |
| ... per clip, fillers removed: changed | 2, 17, 21% | 51, 31, 35% |
| ... wrong | 9.5, 17.4, 6.5% | 12.9, 8.3, 7.4% |
| The model's whole text against Whisper large, fillers removed | | 20.9% wrong; verbatim's finals 12.3% |

- **It writes fillers** (33 in the three clips, where the finals drop most) and gets more words wrong
  than Parakeet, so more of what it shows is replaced.
- **The speed gain on the Mac is small,** because re-hearing is fast there: words show around the
  moment the voice stops either way. The gain was measured on the NUC with synthetic speech.

## Two things the measuring turned up

- **The first pass counted every word after a mid-sentence fix as "changed"** (24 to 27% for today, 8%
  for streaming alone). The figures above count words shown that are gone from the next screen.
- **A completed item can arrive out of order.** Two workers hear finals at once, so a short item can
  finish before the longer one cut before it. With verbatim's own grey text off it happened 6 times
  in 43 finals; with it on, never in 8 runs, but nothing guarantees it. **A client has to place items by
  `previous_item_id`, not by arrival.** My own first scoring joined them by arrival and reported a
  quality loss that wasn't there.

## Not tested

- Other speakers; a larger step (1120 ms) or the multilingual model on real voices.
- Two talkers more than once; background noise; other people's speech; long sessions.
- The new loop itself: this drove a copy of verbatim with its own grey text turned off.
- Memory of verbatim and the model in one process.
