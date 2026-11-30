"""Fetch the model's weights at image build time: pinned revisions, sha256 checked (README: The model).

python fetch_weights.py /models
"""

import hashlib
import shutil
import sys
from pathlib import Path

from huggingface_hub import hf_hub_download

FILES = {
    "parakeet": (
        "istupakov/parakeet-tdt-0.6b-v2-onnx",
        "0bbb45a3365852604aef28b538a8f066f4ccaa85",
        {
            "config.json": "666903c76b9798caf2c210afd4f6cd60b08a8dbf9800ec8d7a3bc0d2148ac466",
            "vocab.txt": "ec182b70dd42113aff6c5372c75cac58c952443eb22322f57bbd7f53977d497d",
            "decoder_joint-model.int8.onnx": "a449f49acd68979d418651dd2dcb737cc0f1bf0225e009e29ee326354edbf7d3",
            "encoder-model.int8.onnx": "3e0581fda6ab843888b51e56d7ee78b6d5bc3237ec113af1f732d1d5286aa155",
        },
    ),
    "silero": (
        "istupakov/silero-vad-onnx",
        "b3e3ee3cce4c11ceb63b1a0b229d916069c1ddf6",
        {"silero_vad.onnx": "1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3"},
    ),
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(dest: Path) -> None:
    for folder, (repo, revision, files) in FILES.items():
        (dest / folder).mkdir(parents=True, exist_ok=True)
        for name, expected in files.items():
            got = Path(hf_hub_download(repo, name, revision=revision))
            if sha256(got) != expected:
                raise SystemExit(f"{repo}@{revision}/{name}: sha256 mismatch")
            shutil.copyfile(got, dest / folder / name)
            print(f"{folder}/{name} ok")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
