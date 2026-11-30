"""SPIKE: how close is live text to Parakeet v2 hearing the same clip whole? Streams each clip live in
real time through a running verbatim, then diffs its completed text against the whole-clip text, with
fillers (um, uh, mm-hmm) counted apart from content errors. It answers a question; it is not a test.

    uv run python spikes/seams/eval.py ws://127.0.0.1:8765 KEY

The clips are Dustin's own recordings from Perennial's dictation spike. They are someone's voice, so
they are read from there and never copied into this repository.
"""

import asyncio
import difflib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from liveclient import completed_text, read_wav, stream

CLIPS = Path.home() / "Dev/personal/perennial/spikes/dictation/clips"
NAMES = ["20261127-134108", "20261127-134336", "20261127-134741"]
FILLERS = {"um", "uh", "er", "ah", "mm", "hmm", "mmhmm"}


def words(text: str) -> list[str]:
    return [w for w in (re.sub(r"[^\w']", "", t.lower()) for t in text.split()) if w]


def diff(ref: list[str], hyp: list[str]) -> list[str]:
    out = []
    for op, a1, a2, b1, b2 in difflib.SequenceMatcher(a=ref, b=hyp, autojunk=False).get_opcodes():
        if op != "equal":
            out.append(f"{op}: {' '.join(ref[a1:a2])!r} -> {' '.join(hyp[b1:b2])!r}")
    return out


async def main(url: str, key: str) -> None:
    refs = {
        json.loads(line)["clip"]: json.loads(line)["text"]
        for line in (CLIPS / "v3-compare.jsonl").open()
        if json.loads(line)["model"] == "v2 8-bit"
    }
    total = {"ref": 0, "edits": 0, "fillers": 0}
    for name in NAMES:
        events = await stream(url, key, read_wav(str(CLIPS / f"{name}.wav")))
        live = words(completed_text(events))
        fillers = sum(w in FILLERS for w in live)
        content = [w for w in live if w not in FILLERS]
        ref = [w for w in words(refs[f"{name}.wav"]) if w not in FILLERS]
        changes = diff(ref, content)
        edits = sum(max(len(c.split("'")[1].split()), len(c.split("'")[3].split())) for c in changes)
        total["ref"] += len(ref)
        total["edits"] += edits
        total["fillers"] += fillers
        items = sum(e["type"] == "input_audio_buffer.committed" for e in events)
        print(f"== {name}: {len(ref)} words whole, {edits} word edits apart, {fillers} fillers, {items} items")
        for c in changes:
            print("   ", c)
    print(
        f"TOTAL: {total['edits']} edits over {total['ref']} words ({total['edits'] / total['ref']:.1%}), "
        f"{total['fillers']} fillers"
    )


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2]))
