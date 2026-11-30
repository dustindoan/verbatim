# SPIKE: RealtimeSTT on the NUC, for one person (2026-11-30)

**Question:** could an off-the-shelf live transcriber replace verbatim's live loop on the NUC? The
NUC is a trial host for one person at a time, not production hardware.
[RealtimeSTT](https://github.com/KoljaB/RealtimeSTT) 1.2.0 was the candidate.
- It does live transcription in two passes on a CPU: a streaming model writes grey text as you talk,
  and Parakeet writes the final text at each pause.
- It is Apache-2.0.

**Method:**
- **The container:** a throwaway one on Coral's apps VM, capped like verbatim (`--cpus 3`), with
  `pip install "RealtimeSTT[server,sherpa-onnx]"`.
- **Final text:** sherpa-onnx's Parakeet TDT **0.6B v2** int8, 2 threads.
- **Grey text:** Nemotron 3.5 ASR streaming 0.6B int8, 1 thread.
- **Pause detection:** the recorder's own (Silero and WebRTC), with a 0.4 s pause to match verbatim.
- **Audio:** `bench.py` fed `AudioToTextRecorder` the first 60 s of `../nuc-capacity/live.wav` in
  real time, the same audio as verbatim's single talker on the same day.
- **Afterwards:** the container, its volume and its image were removed, and nothing in Coral
  changed.

## Results

| | RealtimeSTT | verbatim (PR #2) |
| --- | --- | --- |
| Final text after the voice stops, p50 / p95 / max | **1.07** / 4.26 / 4.61 s | 1.5 / **2.4** / 2.9 s |
| Utterances ended in 60 s | 3 | 10 |
| Grey text every, p50 / p95 | **0.50 / 0.67 s** | 0.73 / 1.24 s |
| Cores | **0.8** | 1.25 |
| Memory, peak | 4.0 GB (the container's cap) | **1.4 GB** |
| Installed size | 5.7 GB of Python, PyTorch included, plus 1 GB of models | **1.7 GB image**, weights included |
| Word edits against the clip's script (first 182 words) | 33 | 34 |

**What the numbers say:**
- **Both write effectively the same text.** Both finish with Parakeet v2, and almost every edit is
  a number written as digits ("42" for "forty two"). RealtimeSTT wrote "ramapril" where verbatim
  got "ramipril".
- **Grey text: RealtimeSTT is smoother and cheaper.** It streams new audio into Nemotron rather than
  hearing the growing piece again.
- **Finals: RealtimeSTT is faster at the median and slower at p95.** Its recorder ended only three
  utterances in 60 s, so a final often hears a long stretch.

## What stands in the way

- **Its server leaves the pause to the client.** The production WebSocket server "does not
  instantiate a recorder or use VAD to decide turn finals": the client sends `finalize`.
  - Perennial's mic would have to find the pauses, which is the opposite of what Coral's
    `docs/SPEECH.md` settled.
  - Its protocol is its own, not OpenAI's Realtime one.
  - Only the library's recorder finds pauses itself, as used here. Wrapping that is what a verbatim
    built on RealtimeSTT would be: verbatim's routes, key and limits around one recorder per session.
- **Size.** It installs PyTorch. Building it needed PortAudio's headers and a compiler (for
  PyAudio), and its peak memory is about three times verbatim's.
- **Its pinned model download was broken on the day.** The Parakeet v3 bundle no longer matched the
  installer's size and SHA-256, and the installer refused it, correctly. v2 came from sherpa-onnx's
  own release instead.
- **One recorder per session loads its own models**, so each extra person costs another 4 GB. That
  is fine for one person, not for many.

## Not tested

- Dustin's real recordings: they stay on the Mac.
- How good the grey text is. Nemotron's own text had ums and language tags in LocalAI's spike, but
  here it is replaced by Parakeet's final.
- Tuning its pause detection so it ends utterances more often.
