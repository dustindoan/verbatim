"""The parts with no model: words, settling, cut points, the form reader and audio decoding."""

import asyncio
import io

import av
import numpy as np
import pytest
from fakes import tone, wav

from verbatim.audio import AudioTooLong, InvalidAudio, Pcm, decode
from verbatim.live import FRAME, GRID, quietest
from verbatim.multipart import BadForm, TooLarge, read_form
from verbatim.settle import Hearing, Item
from verbatim.vad import split_points
from verbatim.words import Word, common_prefix, from_tokens, join, normalize


def w(text: str, start: float, end: float | None = None) -> Word:
    return Word(text, start, start + 0.2 if end is None else end)


# ── words ────────────────────────────────────────────────────────────────────────────────────────


def test_tokens_become_words_with_times():
    tokens = [" The", " qu", "ick", " is", " ", "4", "4", "-", "9", "."]
    times = [0.0, 0.16, 0.32, 0.48, 0.64, 0.72, 0.8, 0.88, 0.96, 1.04]
    words = from_tokens(tokens, times, offset=10.0, duration=1.2)
    assert [x.text for x in words] == ["The", "quick", "is", "44-9."]
    assert [x.start for x in words] == [10.0, 10.16, 10.48, 10.64]
    assert words[-1].end == 11.2  # the last word runs to the end of the audio
    assert join(words) == "The quick is 44-9."


def test_agreement_ignores_case_and_punctuation():
    assert normalize("This.") == normalize("this")
    a = [w("I'd", 0), w("like", 1), w("this.", 2)]
    b = [w("I'd", 0), w("like", 1), w("this", 2), w("now", 3)]
    assert common_prefix(a, b) == 3


# ── settling and cuts ────────────────────────────────────────────────────────────────────────────


def test_settled_is_what_the_last_two_hearings_agree_on():
    item = Item()
    item.add(Hearing([w("Quinn", 1.0)], end=1.5))
    assert item.settled() == []
    item.add(Hearing([w("Qwen", 1.0), w("three", 1.6)], end=2.1))
    assert item.settled() == []  # they disagree from the first word
    item.add(Hearing([w("Qwen", 1.0), w("three", 1.6), w("for", 2.2)], end=2.6))
    assert [x.text for x in item.settled()] == ["Qwen", "three"]
    assert item.text == "Qwen three for"


def test_an_older_hearing_arriving_late_is_dropped():
    item = Item()
    assert item.add(Hearing([w("a", 0)], end=2.0))
    assert not item.add(Hearing([w("b", 0)], end=1.0))
    assert item.text == "a"


def test_a_pause_cuts_only_when_both_hearings_heard_past_it_and_agree():
    words = [w("go", 0.0), w("home", 0.5)]
    item = Item()
    item.add(Hearing(words, end=0.9))
    item.add(Hearing(words, end=1.4))
    assert item.at_pause(1.0) is None  # the earlier hearing ended before the pause began
    item.add(Hearing(words, end=1.9))
    assert [x.text for x in item.at_pause(1.0)] == ["go", "home"]
    item.add(Hearing([*words, w("now", 1.6)], end=2.4))
    assert item.at_pause(1.0) is None  # a word after the pause: speech went on


def test_a_forced_cut_holds_back_the_last_word_when_nothing_follows_it():
    item = Item()
    words = [w("one", 0.0), w("two", 0.4), w("three", 0.8)]
    item.add(Hearing(words, end=1.0))
    item.add(Hearing(words, end=1.6))
    kept, cut = item.at_last_settled()
    assert [x.text for x in kept] == ["one", "two"]
    assert cut == pytest.approx(0.8 - 0.08)  # a frame before "three" starts


def test_quietest_needs_a_long_enough_quiet_run_and_lands_on_the_grid():
    frames = [i * FRAME for i in range(1, 400)]
    short = [f for f in frames if 100 <= f // FRAME < 103]  # 3 frames, about 0.1 s
    assert quietest(short, 0, 400 * FRAME) is None
    long = short + [f for f in frames if 200 <= f // FRAME < 210]  # 10 frames
    cut = quietest(long, 0, 400 * FRAME)
    assert cut % GRID == 0
    assert 200 * FRAME <= cut <= 210 * FRAME


def test_a_long_clip_is_cut_in_its_longest_silence():
    frames_per_second = 16_000 / FRAME
    probs = [0.9] * int(70 * frames_per_second)
    for i in range(int(25 * frames_per_second), int(26 * frames_per_second)):  # silence at 25-26 s
        probs[i] = 0.0
    cuts = split_points(probs, piece_seconds=30)
    assert 25 <= cuts[0] <= 26
    assert all(b - a <= 30 for a, b in zip([0, *cuts], [*cuts, 70], strict=True))


# ── the form reader ──────────────────────────────────────────────────────────────────────────────


def form_body(fields: dict, file: bytes | None) -> tuple[str, bytes]:
    b = "XyZ123"
    parts = [f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items()]
    if file is not None:
        parts.append(
            f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\n'
            "Content-Type: audio/wav\r\n\r\n".encode()
            + file
            + b"\r\n"
        )
    return f"multipart/form-data; boundary={b}", b"".join(parts) + f"--{b}--\r\n".encode()


async def chunks(data: bytes, size: int = 1000):
    for i in range(0, len(data), size):
        yield data[i : i + size]


def test_form_keeps_fields_and_the_file_in_memory():
    data = bytes(range(256)) * 50  # binary, with CR and LF in it
    ctype, body = form_body({"model": "m", "language": "en"}, data)
    form = asyncio.run(read_form(ctype, str(len(body)), chunks(body), max_file_bytes=1 << 20))
    assert form.fields == {"model": "m", "language": "en"}
    assert form.files["file"] == data


def test_form_refuses_an_oversized_file_while_it_streams():
    ctype, body = form_body({}, b"\0" * 5000)
    with pytest.raises(TooLarge):
        asyncio.run(read_form(ctype, None, chunks(body), max_file_bytes=4000))


def test_form_must_be_multipart():
    with pytest.raises(BadForm):
        asyncio.run(read_form("application/json", None, chunks(b"{}"), max_file_bytes=1000))


# ── audio ────────────────────────────────────────────────────────────────────────────────────────


def encode(audio: np.ndarray, fmt: str, codec: str, rate: int) -> bytes:
    buf = io.BytesIO()
    pcm = (audio * 32767).astype("<i2")
    with av.open(buf, "w", format=fmt) as c:
        s = c.add_stream(codec, rate=rate)
        s.layout = "mono"
        r = av.AudioResampler(format=s.format.name, layout="mono", rate=rate)
        frame = av.AudioFrame.from_ndarray(pcm.reshape(1, -1), format="s16", layout="mono")
        frame.sample_rate = 16_000
        for f in r.resample(frame) + r.resample(None):
            for p in s.encode(f):
                c.mux(p)
        for p in s.encode(None):
            c.mux(p)
    return buf.getvalue()


@pytest.mark.parametrize(
    ("fmt", "codec", "rate"),
    [("webm", "libopus", 48_000), ("ogg", "libopus", 48_000), ("mp4", "aac", 16_000), ("mp3", "libmp3lame", 16_000)],
)
def test_each_container_decodes_in_memory_to_16k(fmt, codec, rate):
    # mp4 from PyAV puts its index at the end of the file: the case that once needed a temp file.
    audio = tone([(0.2, 1.0)], 2.0)
    out = decode(encode(audio, fmt, codec, rate), max_seconds=60)
    assert out.dtype == np.float32
    assert abs(len(out) - len(audio)) < 0.1 * 16_000


def test_decode_refuses_junk_and_long_audio():
    with pytest.raises(InvalidAudio):
        decode(b"not audio at all" * 100, max_seconds=60)
    with pytest.raises(AudioTooLong):
        decode(wav(np.zeros(16_000 * 3, dtype=np.float32)), max_seconds=2)


def test_pcm_24k_becomes_16k_in_pieces_of_any_size():
    pcm = Pcm(24_000)
    raw = (np.sin(np.arange(24_000) / 7) * 8000).astype("<i2").tobytes()
    out = [pcm.feed(raw[i : i + 333]) for i in range(0, len(raw), 333)]  # odd sizes split samples
    assert abs(sum(len(x) for x in out) - 16_000) < 200
