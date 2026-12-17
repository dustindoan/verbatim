# SPIKE: can the NUC speak? (2026-12-17)

**Question:** can Coral's NUC turn a chat reply into speech soon enough to be pleasant, without slowing
down dictation or Atoll? And should that code live in verbatim?

**Answer: yes, with Pocket TTS. Kokoro is too slow there. Numbers must be spelled out first.**

*Phonon replaced Pocket TTS the same day, before anything was released: see [../phonon](../phonon/README.md).*

## Method

Throwaway containers on Coral's apps VM (i7-7567U, 2 cores and 4 threads), with the household's own
services running as usual.
- **Pocket TTS:** Kyutai's ready-made Linux program (3.3.0, from release v4.0.1, checksum checked), with
  no Python or PyTorch. Code is MIT, weights are CC-BY-4.0.
- **Kokoro:** `ghcr.io/remsky/kokoro-fastapi-cpu:v0.10.0`.
- `bench.py` asks for one sentence at a time, 9 sentences of three lengths (`sentences.json`), 3 runs.
  - *First sound* is the first audio back.
  - *Whole sentence* is the last. **Open WebUI and New API both wait for the whole clip**, so it is the
    delay a person hears there.
- The target, set before the test: under 1.5 s, and faster than it plays.
- Afterwards the containers, images and files were removed. Nothing in Coral changed.

## Speed

Medium sentence (about 4 to 5 s of speech), medians. `timings.jsonl` has every request.

| Setup (CPU cap) | First sound | Whole sentence, p50 / max | Against real time | Memory |
| --- | --- | --- | --- | --- |
| **Pocket main, 8-bit, 1 thread (2)** | 0.18 s | **1.11 / 1.44 s** | 3.8× | not measured |
| Pocket main, 8-bit, 2 threads (2) | 0.11 s | 1.16 / 1.42 s | 3.6× | 316 MB |
| Pocket main, 8-bit, 1 thread (1) | 0.18 s | 1.95 / 2.31 s | 2.2× | |
| Pocket main, full precision, 2 threads (2) | 0.13 s | 1.91 / 2.12 s | 2.3× | 671 MB |
| Pocket 18M, 1 thread (2) | 0.04 s | 0.35 / 0.39 s | 12× | 153 MB |
| Pocket 7M, 2 threads (2) | 0.02 s | 0.39 / 0.52 s | 11× | 209 MB |
| Kokoro (2) | 2.92 s | 2.93 / 3.76 s | 1.6× | 1.3 GB |
| Kokoro (3) | 3.46 s | 3.46 / 3.96 s | 1.5× | 1.2 GB |

- A long sentence (about 8 s of speech) takes the first setup 1.95 s, over the target.
- Idle, it uses no measurable CPU.
- It starts and speaks with `--network none`, read-only, as an ordinary user with every capability
  dropped, given a config that names local files. With only a Hugging Face cache and no
  `HF_HUB_OFFLINE=1` it tried the network and stopped (that run also had no CA certificates).

## Speaking and hearing at once

One person dictating without stopping (a second verbatim, capped at 3 CPUs) while Pocket TTS speaks
without stopping (the first setup). Real use mostly takes turns, so this is the worst case for one
person.

| | Alone | Together, two runs |
| --- | --- | --- |
| Dictated words settle, p50 / p95 | 1.56 / 1.81 s | 2.42 / 3.19 and 2.72 / 3.52 s |
| Words written | 155 | 155 and 155 |
| Spoken sentence, whole, p50 / p95 | 1.03 / 1.97 s | 1.43 / 2.63 and 1.44 / 2.78 s |
| Coral's status name through Atoll, p50 / p95 | 137 / 154 ms (idle) | 138 / 173 and 136 / 168 ms |
| Atoll's ping from Proxmox, p95 / max | 0.21 / 0.23 ms (idle) | 0.28 / 1.85 and 0.56 / 2.09 ms |

Only the number of words was compared, not the words themselves.

## It gets some numbers wrong

Heard back by a second verbatim. Both voices tried, Alba and George, made the same mistakes:

| Written | Spoken |
| --- | --- |
| 190 degrees | "ninety degrees" |
| at 175 for 45 minutes | "at seventy five for forty five minutes" |
| 250-555-0147 | "two fifty five five five five zero one forty seven" (Alba) |
| a $20 bill | "a twenty bill" |

- **It sounds sure of itself, and a wrong oven temperature or dose is a real harm.**
- It isn't the listener: the same sentences **spelled out in words** all came back right, for both voices.
  500 mg, 12.5 km, $24.99, 62%, 1,250 and a date were right either way.
- So whatever ships must spell numbers out before speaking. Eight sentences are not enough to trust
  that step: it needs a much larger test of its own.
- Kokoro read these numbers correctly as written, as far as verbatim can tell.

## Numbers again, spelled out by the service

`heard.py`, run on a Mac against the service built from this spike: sentences with random numbers of 12
kinds, in 6 voices. The service says each one, then writes down what it hears.
- **294 of 300 came back the same, and none of the other six was a wrong number from the voice:**
  - 2 lost a repeated digit (977, 677). The ear did that: said again 12 times each, the same words came
    back whole except when they were written in numerals, and those clips were as long as the rest.
    Parakeet's loss of repeated digits is a known flaw.
  - 2 were only written differently ("829 p.m.", "november 2").
  - 1 was "reheat" for "Preheat", and 1 was "P. man" for "p m": the only slips that may be the voice's.
- A first run of 120 had 4 differences, all of them in how it was written ("1.19pm", "per cent").

## The built service on the NUC

The image built from this spike, run as Coral runs verbatim: read-only, uid 10001, `cpus: 3`, 3 GB, on a
network with no way out.
- Ready 8 s after it starts, both sides checked.
- A 5 s sentence: first sound 0.2 s, whole 1.2 s as MP3 or PCM, 1.3 s as WAV. A 3.6 s one: 0.8 s whole.
- With the voice killed, hearing still answered, `/healthz` said 503, and the voice was back after 7 s.
- None of the text was in its log.

Both sides at once inside the one limit (`together-built.sh`, 60 s each):

| | Alone | Together, two runs |
| --- | --- | --- |
| Dictated words settle, p50 / p95 | 1.46 / 2.13 s | 2.72 / 3.78 and 2.79 / 3.56 s |
| Words written | 155 | 155 and 155 |
| Spoken sentence, whole, p50 / p95 | 1.02 / 1.23 s | 1.43 / 2.05 and 1.38 / 1.96 s |

## Not tested

- How it sounds: that is for a person to judge.
- Open WebUI or New API in the path.
- Any language but English; more than one listener at once.
- The official Python package, and sherpa-onnx's build of the January model.

## Voices

Alba, and the VCTK voices (Anna, George, Jane, Michael, Vera, Paul) are CC-BY-4.0. Peter and Stuart are
CC0. **Jean is non-commercial only** (from EARS), so leave it out of anything public.
