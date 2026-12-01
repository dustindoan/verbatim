# verbatim

Speech in, the words as heard out: live, while someone talks, and for whole clips.

`verbatim` hears English with NVIDIA's Parakeet TDT 0.6B v2 on an ordinary CPU, and speaks
OpenAI's speech routes:
- `POST /v1/audio/transcriptions` for a clip;
- `/v1/realtime?intent=transcription` for a live stream.

While someone talks it sends their words as **interim** text that may still change, then
**settles** them at a pause. It does that by hearing the recent audio again every 0.6 s and cutting
only once the words before a pause have stopped changing.

It has one key and no accounts. It's built to sit **behind a gateway** that gives people their own
keys, such as [New API](https://github.com/QuantumNous/new-api). It keeps no audio and no text.

*Status: **built 2026-11-29, not yet deployed.** Its tests pass, and it has heard real recordings
live on a Mac. Its first deployment will be Coral's Intel NUC, behind New API at
`ai-gateway.{BASE_DOMAIN}`; the design and the NUC measurements are in Coral Stack's
[docs/SPEECH.md](https://github.com/dustindoan/coralstack-infra/blob/main/docs/SPEECH.md).*

## What it is not

- **Not a gateway.** One key, no accounts, no per-person limits, no TLS. Put it on a private
  network, behind something that issues keys. It never learns who is speaking.
- **Not a recorder.** Audio lives in memory only until its words settle, and a dropped connection
  drops it. Logs never hold audio, text or caller identity.
- **Not an editor.** No tidy-up, no summaries. It writes what was said, without filler: Parakeet v2
  leaves out most ums by itself.
- **Not a voice assistant.** No chat model, no speech out, no turn-taking for a reply. Its live
  session is OpenAI's *transcription* session, not a conversation.
- **Not multilingual, yet.** English only. Parakeet v3, its multilingual sibling, is a one-line
  switch for later.
- **Not GPU software.** It runs on the CPU's onnxruntime execution provider.

## What it owns, calls, exposes

| | |
|---|---|
| **Owns** | The model and its pinned revision, baked into the image; finding pauses (Silero VAD) and settling words; its key; its global limits; a built-in test clip for `/healthz` |
| **Calls** | Nothing at run time: the weights are in the image, so a start needs no network, and onnxruntime's telemetry is switched off |
| **Exposes** | On one port (8000): `POST /v1/audio/transcriptions`, `GET /v1/models`, `WS /v1/realtime?intent=transcription`, `GET /healthz`; and a Dockerfile |

```
caller (an app) ──its own key──▶ gateway (e.g. New API) ──VERBATIM_API_KEY──▶ verbatim:8000
                                 issues people's keys,                       hears, settles,
                                 terminates TLS, logs who                     forgets
```

## The contract

### Authentication

`Authorization: Bearer <VERBATIM_API_KEY>` on every route except `/healthz`.
- A missing or wrong key gets **401**.
- On the live route the key, the intent and the model are checked **before** the WebSocket
  upgrade. A refused upgrade is a plain HTTP error: 401, 400, or 503 while the model loads.
- There is one key. A gateway is its only expected caller.

### Models

`GET /v1/models` lists the one model:

```json
{"object": "list", "data": [{"id": "parakeet-tdt-0.6b-v2", "object": "model", "owned_by": "verbatim"}]}
```

A request naming any other model gets a **400** (`model_not_found`).

### A whole clip

`POST /v1/audio/transcriptions`, OpenAI's route and shape. Multipart:

| Field | |
|---|---|
| `file` | WAV, WebM, Ogg, M4A or MP3 |
| `model` | `parakeet-tdt-0.6b-v2` |
| `language` | optional; only `en` |
| `response_format` | `json` (default) → `{"text": "…"}`, or `text` → the text alone |

- **Limits:** 25 MB per file, OpenAI's own limit, and 10 minutes of audio.
- **A clip over 30 s is cut at pauses** into pieces of 30 s or less. That keeps memory near
  1.6 GB, where hearing 120 s at once took 2.8 GB.
  - Each piece is heard with a second of audio either side, and keeps the words that start within it.
  - The model writes a word at the very edge of what it hears badly, or not at all.
- **Decoding is in memory.** That includes an M4A whose index is at the end of the file.
- **Whole clips wait in a short queue behind live finals.** When the queue is full the answer is
  503 `server_busy`, with `Retry-After`.

### Live

`/v1/realtime?intent=transcription`, modelled on OpenAI's Realtime transcription session.
- It accepts `model` in the query, and checks it if present, because gateways route on it.
- It uses OpenAI's event names wherever the meaning is the same, and adds **one event of its own**
  where it isn't.
- OpenAI's beta shape (`transcription_session.update`, `input_audio_format: "pcm16"`) is also
  accepted.

| Direction | Event | Meaning |
| --- | --- | --- |
| → client | `session.created` / `session.updated` | the effective settings, at connect and after each update |
| ← client | `session.update` | optional: `audio.input.format` `{type: "audio/pcm", rate: 24000 \| 16000}`, `transcription.language: "en"`. Turn detection is always the service's own, and a client's turn-detection settings are ignored. |
| ← client | `input_audio_buffer.append` | `audio`: base64 PCM16, little-endian, mono, at the session's rate. 24 kHz is the default, as OpenAI's; 16 kHz is Parakeet's own and saves a third of the upload. |
| ← client | `input_audio_buffer.commit` | "I've stopped": settle everything heard so far, now (the mic button released). With no speech heard, it does nothing. |
| ← client | `input_audio_buffer.clear` | drop the item being heard; answered with `input_audio_buffer.cleared` |
| → client | `input_audio_buffer.speech_started` / `speech_stopped` / `committed` | as OpenAI's, each with its `item_id` |
| → client | **`conversation.item.input_audio_transcription.interim`** | **the extension:** `{item_id, transcript}`, the whole item's text so far. **It may still change.** Each one replaces the last. |
| → client | `conversation.item.input_audio_transcription.completed` | `{item_id, content_index: 0, transcript}`: the item's settled text, which replaces its interim |
| → client | `conversation.item.input_audio_transcription.failed` | `{item_id, content_index: 0, error}`: the item couldn't be heard |
| → client | `error` | `{error: {type, code, message}}` |

- **A `completed` can arrive out of order.** Finals are heard by more than one worker, so a short item
  can finish before a longer one cut before it. Place items by `previous_item_id` in `committed`, not by
  arrival.
- **No `…transcription.delta` events.** OpenAI's deltas only append, but interim text here can
  change ("Quinn" becomes "Qwen" once "three" is heard), so it needs an event of its own.
- **A client written for OpenAI ignores the extension** and still gets every `completed`.

**A session is one connection.**
- Its audio lives only in memory, and only until its words settle.
- **Closing the connection drops all of it,** whether or not a close frame arrives. A gateway may
  drop the upstream socket without one.
- **It ends after 60 s without audio** (`session_expired`), or after 30 minutes in all.

**Live sessions are capped for the whole service** (2 by default; see
[Capacity](#capacity)). A connection over the cap is accepted, sent `error` `server_busy`, and closed
with code 1013 ("try again later").

### Errors

- **Over HTTP:** OpenAI's shape, `{"error": {"message", "type", "code"}}`.
- **Live:** the `error` event, and the session carries on unless the code says it ended.

| Status / where | `code` | When |
| --- | --- | --- |
| 401 | `invalid_api_key` | missing or wrong key |
| 400 | `invalid_request` | not multipart/form-data, a field too long, or no `file` |
| 400 | `unsupported_response_format` | `response_format` other than `json` or `text` |
| 400 (handshake) | `unsupported_intent` | `intent` other than `transcription` |
| 400 | `model_not_found` | any model but `parakeet-tdt-0.6b-v2` |
| 400 | `unsupported_language` | a language other than `en` |
| 400 | `invalid_audio` | the file can't be decoded, or is empty |
| 400 | `audio_too_long` | over 10 minutes |
| 413 | `file_too_large` | over 25 MB |
| 503 | `server_busy` | the whole-clip queue is full (`Retry-After` set) |
| 503 | `not_ready` | the model is still loading, or its self-test failed (`/healthz` says which) |
| live | `server_busy` | over the live-session cap, at connect; then closed |
| live | `session_expired` | 60 s without audio, or 30 minutes in all; then closed |
| live | `invalid_event` | an event it doesn't know, or malformed; the session carries on |

### Health

`GET /healthz` needs no key.
- It answers **200 only once the model has loaded and has heard the built-in test clip as that
  clip's expected words.** Until then it answers 503.
- That makes it a data-aware check, not a "process is up" check.
- The image's Docker healthcheck calls it in Python, because slim images have no curl.

## Behind a gateway

What a gateway in front can rely on, and what it must do:

- **One key, held by the gateway.** People's keys, limits per person and the record of who called
  are the gateway's. `verbatim` limits only the whole service.
- **Events pass through untouched.** A gateway must forward event types it doesn't know, the
  `…interim` extension above all.
  - New API v1.0.0-rc.52 was checked for this on 2026-11-29: unknown events, the query string and
    whole clips all came through unchanged.
  - New API routes the live socket by `?model=`, so callers put the model in the URL.
- **TLS is the gateway's.** `verbatim` speaks plain HTTP on a private network.

## How it hears

This is the service's own business and can change without any client changing. The cut rules are
Perennial's dictation spike's, which the NUC measured fastest.

1. **Silero VAD** marks speech and silence as audio arrives: about a millisecond per 32 ms frame.
2. **An item opens when speech starts,** from 0.3 s before it, and never from before the last cut.
   - It is announced (`speech_started`) once it holds 0.2 s of speech.
   - Anything shorter, a breath or a click, is dropped without a word.
3. **While someone talks,** the item is heard again every 0.6 s, on its own. The result is the
   `interim`, which may still change.
4. **A pause ends the item:** 0.4 s of silence, or 0.16 s once the item has run 8 s.
   - It is cut where the silence began.
   - It is heard once more, alone, to the end of that silence. Those words are `completed`.
   - That one hearing is all a pause costs.
5. **15 s without a pause cuts the item mid-speech, in its quietest moment.** That is rare, because
   the shorter pause after 8 s usually comes first.
   - The cut goes in a quiet run of at least 0.22 s.
   - The item cut is heard with 1 s past the cut, and the next item with 2 s before it.
   - Each keeps the words that start on its side, all on one 80 ms grid, so no word is lost or
     heard twice.
6. **A `commit` settles at once:** the item is heard to the newest audio.
7. **At a cut,** the item's audio is dropped from memory.

**Priority:** finals first, then whole clips, then interims. Under load an interim is skipped, not
queued: grey text updates less often, and nobody falls behind.

**Why each item is heard alone** ([spikes/seams](spikes/seams/README.md)):
- **Context around an item was tried, three ways.** It made Parakeet drop words it heard fine on its
  own: "seven four" from a dictated health number disappeared every time.
  - With 1 s after the pause, the window caught the start of the next "um", and Parakeet wrote
    nothing.
  - With 2 s before the item, the window reached back into the number's "nine nine nine", and
    Parakeet heard only those.
- **Agreement between two hearings got everything right, but slowly.** On the NUC it settled words
  in 3 s for one talker and 13 s for six.
- **Heard alone, on Dustin's three recordings,** the number came out whole. The text was 49 word
  edits over 258 words from v2 hearing each clip whole.
  - Most of the edits are numbers written in words, and repeats and ums that were really said.
  - One ending was misheard: "go from there" became "for now".
- **What's left open:** a phrase split by a short pause can come out differently from how it would
  have been heard whole ("Quinn" / "three").

## The model

**Parakeet TDT 0.6B v2,** int8, through [onnx-asr](https://github.com/istupakov/onnx-asr) 0.12.0
(`nemo-parakeet-tdt-0.6b-v2`, `quantization="int8"`) on onnxruntime 1.32.0.
- **The weights are baked into the image at build time,** from the ONNX conversion
  `istupakov/parakeet-tdt-0.6b-v2-onnx` pinned to a full commit, with its sha256 checked. The
  revision measured was `0bbb45a3…`.
- The image is about 1.7 GB: the weights are 663 MB, and PyAV's FFmpeg and onnxruntime most of the rest.
- It writes punctuation and capitals itself.
- **It leaves out most ums when it hears a long stretch at once,** and writes more in short ones.
  - Heard live (items of 15 s at most) or in a long clip's 30 s pieces, some ums come back.
  - Numbers are more often written as words: "four four four" for 444.
- **Known flaw: a run of repeated digits can lose one.** A dropped digit still looks right, so **a
  dictated identifier has to be confirmed by the person.** That belongs in the caller's UI; the
  service can't fix it.

**Attribution:** Parakeet TDT 0.6B v2 is © NVIDIA, licensed under
[CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/). The model card is
[nvidia/parakeet-tdt-0.6b-v2](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2). The ONNX
conversion is by istupakov.

## Capacity

**The NUC is a trial host, for one person at a time,** not production hardware. Measured
2026-11-30 (`spikes/nuc-capacity/`):
- **Host:** an Intel i7-7567U, 2 cores and 4 threads.
- **Limits:** capped at `cpus: 3`, two workers of one thread each.
- **Audio:** each talker spoke without stopping.

| Talking at once | Settled words after the voice stops, p50 / p95 | Grey text every, p50 | Cores |
| --- | --- | --- | --- |
| 1 | 1.5 / 2.4 s | 0.7 s | 1.3 |
| 2 | 1.9 / 2.7 s | 0.9 s | 2.2 |

- **Whole clips:** about 5× real time, on one worker's single thread.
- **Memory:** 1.1 GB loaded, 1.4 GB in use.
- **The live cap defaults to 2,** the most measured with this loop.
- **The earlier agreement loop,** for comparison, settled words in 3 to 13 s from 1 to 6 talkers.

## Configuration

| Variable | Default | |
|---|---|---|
| `VERBATIM_API_KEY` | (required) | It won't start without one |
| `VERBATIM_PORT` | `8000` | |
| `VERBATIM_WORKERS` | `2` | Hearings run at once |
| `VERBATIM_THREADS` | `1` | onnxruntime threads per worker |
| `VERBATIM_MAX_LIVE_SESSIONS` | `2` | The live cap: two talkers were measured on the NUC |
| `VERBATIM_MAX_QUEUED_CLIPS` | `4` | Whole clips waiting; not yet measured |
| `VERBATIM_MODEL_DIR` | `/models` | Holds `parakeet/` and `silero/`; the image bakes them in |

Hop, window and silence lengths are constants in the code, set from the measurement, not settings.

## How to run

```sh
docker build -t verbatim .
docker run --rm -p 127.0.0.1:8000:8000 -e VERBATIM_API_KEY=$(openssl rand -hex 24) \
  --read-only --security-opt no-new-privileges verbatim
```

- **The container runs as non-root, read-only, with no volumes and no tmpfs.** Uploads and decoding
  stay in memory.
- **Outside a container:** `VERBATIM_API_KEY=… VERBATIM_MODEL_DIR=… uv run python -m verbatim`, with
  the model directory laid out as the image has it.
- **In Coral it's built on the box** from this repo at a pinned tag, and reached only over the
  internal network.

## How to test

```sh
uv run pytest                                  # everything but the real model
VERBATIM_MODEL_DIR=/path/to/models uv run pytest -m model
uv run ruff check . && uv run ruff format --check .
```

- **Without the model** (`tests/test_core.py`, `tests/test_service.py`):
  - **What's tested:** settling, cuts, the form reader and decoding, then the whole contract against
    a real server.
  - **The fake engine:** in `tests/fakes.py`, a tone is speech, each burst is a word named by when it
    starts, and loudness stands in for the VAD.
  - **So a transcript can be checked exactly** against the whole clip: no word lost at a cut, none
    heard twice.
- **With the model** (`tests/test_model.py`): the self-test, a fixture's words, and a live session in
  real time.
- **`tests/liveclient.py`** streams a WAV live as a microphone would, by hand or in tests.
- **Fixtures are synthetic,** made with macOS `say`. **Never commit a real person's voice.**
- **Quality and capacity are measured, not unit-tested,** in `spikes/`. `spikes/seams/` compares live
  text with whole-clip text on recordings kept outside the repository.

## Decisions

- **Built, not taken off the shelf** (2026-11-28, tested 2026-11-29):
  - **LocalAI** streams live only with cache-aware models. Its two fall short of v2: Nemotron 0.6B
    writes every um and leaves language tags in the text; the 120M model has no punctuation and
    heard "prescribe" as "proceed". With v2 it gives a phrase at a time with plain cuts, and it
    refuses a client's commit while its VAD runs.
  - **Speaches** has no revisable interim text, and its docs say real-time needs CUDA.
- **v2, not v3** (2026-11-28):
  - v2 leaves out ums, and v3 wrote every one.
  - On the same synthetic clip, v2's text on the NUC and on a Mac differed by one comma; v3's
    differed in 7 places, among them a dropped "perhaps".
- **CPU only:** in its first deployment the GPU belongs to the chat model, and two CPU cores were
  measured to serve six people talking at once.
- **One key, behind a gateway** (2026-11-29): a credential belongs to a person, and the gateway
  holds people's keys. A key page inside `verbatim` would be a second concern.

## Known limits, and not now

- English only; no word timestamps, speakers or translation; no tidy-up.
- **Per-person limits:** none here, and the gateway's limits don't cap live sessions. One person
  could hold every live session.
- No browser-facing key (OpenAI's `openai-insecure-api-key` subprotocol): every caller is a server.
- **An um said on its own, between pauses,** becomes an item of its own ("Um."). Heard whole, that
  stretch would have left it out.
- **Not yet measured:**
  - this service's own loop on the NUC;
  - many real voices at once;
  - whole clips arriving during heavy live use.

## Licence

Apache-2.0 (`LICENSE`). The model's own licence and attribution are above.
