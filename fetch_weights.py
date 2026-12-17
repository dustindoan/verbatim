"""Fetch both models at image build time: pinned revisions, sha256 checked (README: The model, The voice).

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
        "adf8a747f5575a5305f17542fba5c695b2adea18",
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
    "phonon": (
        "gradium/phonon-31m-en",
        "0a1604157a6c659480e779361a61f809451d0d49",
        {
            "model.q8.gguf": "a7d9aad2cd6dc66473f24a08bc6d2939030ef4d751ef82349361fbef3272dbae",
            "tokenizer.json": "691a00068fa7b989f2f3e5ae5daa2d1a5bb319f2d5360deafcfb19a8bb6e7936",
            "config.json": "b5d0f88353638370d94035b7d73d7d6577c0554d78f8d7ecfd40490aae39ae85",
        },
    ),
}

# Every English voice that comes ready-made, by the name it is asked for here: (its file, sha256).
VOICES_REPO = ("gradium/phonon-voices", "48cc4f312168a83651a71485b58640f09ad4bc36")
VOICES = {
    "alfie": ("X6NceqF285Gr04gb", "4de75497fff3030168e8aa6dca23ffeb332b1bc8c25d0bf3507ceadac953ae9c"),
    "azgorath": ("dGyGDKo2osj7h3s7", "83900e020c14946426614c6553c5a138ba6277e1aaa69832223bd0f0f8b73893"),
    "brooklyn": ("D6COLz20Hw7uh3UK", "b7bf782fc1bc8b4f6200becee34d2b40f97a11bdcea0d0385e0880a3d70fda8f"),
    "bryony": ("gfP44RlHwr2kEwk7", "bcc207a73b7885e45b49ab633d3377a10158292e3a7cef9cd6764ad107f1cb9b"),
    "captain-silas-blackwater": (
        "xPDpsV3F592srkjA",
        "a09f615b0084980ebc4076d71550bf73ccd8d4df076bbbee4a9beb523a1379d9",
    ),
    "delia": ("nGzMHMPAWGaJFHOo", "a0c3dcb91b2247eca56536be9ae8e8becc1c807b1136c5fe101552d6a155b24a"),
    "easton": ("LMDIYE0Oa377Qh6Z", "45c582673cb20edb04ddcca2b5a8865ddfb0a82599efadb269021e87d20fbdd4"),
    "edwin": ("zUCxzrOrugTSis03", "ff1d0735b8b45710462b1d1f846da040f970c6eb62c7c2f36dbfb8e5bde74f1e"),
    "elodie-rose": ("y9bQqIDnyxwqK01t", "21eade9d83b2e66b9364e1b6cd999a3a6704c000a71f27f34e05ace5cdfd58bb"),
    "everly": ("vjFyp2BcCyTlUmYb", "958ea94da14f46dd48c7f64adac11ed2ad2aa45f7ccd165dfebab5272664402e"),
    "fairy-godmother": ("QXNr0SvkukLB4wPq", "f390c09f5e279c0f2171995a534b92f5ca5c83443906879da68fc27445f89d89"),
    "fennick-the-young-elf": ("cXoIXJ2llS8S0WOW", "a05944e4c69d61d10d66f689175ba0b081930df2d77b22f04d00ac40d3d69ecb"),
    "freya": ("GgfEkEJtxZR7gnpy", "eb3cd47418349e618408c16bea7153988b3ad04b41a6033039dd474a9a4dcd23"),
    "grub-the-ogre": ("cYtsRSxV5q9IMehn", "b30fa847686ec1eb6be8c5bea4b6a5c5076ea66c3ff053cf98210a155d8aad1e"),
    "hadley": ("bXwrkHhURL1VFJdG", "a879938aa9a2df0a8220bdadef88137929f71e887bd91e7db205bd5fa11661d2"),
    "harper": ("4SZHfMpw-p46Ywgs", "6b3da6e2d796a20c51af892c482bd6509fb88267a221aff83c870843dee2a123"),
    "hugh": ("YyKcxPG7iIgS3jsK", "3169d74b47a54d1eb15e4c243f56393abe9fe90c7e1c308ecf96ee67618b152a"),
    "imogen": ("gDT1nz7Ie36ZhL-C", "1980ab3c35fa98a25b5f3b5e643fd852e14ca8a12a4a26b06aaf1abf2a8c68b1"),
    "juniper": ("NIWIOv5vTi5eRMj8", "444378eb06b7c492b86e8fc7d13e4db1a3c0cf3e68891a960bf6f0a41a13ef35"),
    "lottie": ("m9MxpY6IUGXtWp76", "a906ebf17e43fded12b3d6bd077abb2df33bc86eff51c1beeb82e5d416527db3"),
    "maeve": ("6PWnV0Nq4wu7RVBT", "56494ee67d533ad227ff0dfd0b1c13ff5aa91f1ad6e596e66c2986ba3005e844"),
    "marlowe": ("Bla6SbVMczYnOhfK", "f739e8c4c76ee7f92e7c94a82002748c8cd22e99582ac49f7b9b94cd63786e18"),
    "master-aldric": ("gSgG5Tor0GPEnqzC", "a83430cc022b85c83753f859f9e44f406651646dab994fced8ef7a9a88005971"),
    "micah": ("40QrMVgAxFiUnP9f", "0de1098d1051686a138d068e83ff09deb5053328bc74ec9541a1fdb90bfc24da"),
    "miles": ("d9XCyhjo4JhkHF1d", "eab20e4f159b48cfbc01b1885804e24f681f80e7a64f909182763a4e3361bee8"),
    "morwenna-of-the-deep": ("nOykTmcH9ydsGGIc", "2ff2db91e70648623df8d42c0dcd7c336b2f14cb4362d602a20f292a4d862154"),
    "old-mortlake": ("lX3LavMNdlIbgEHH", "d3f9429205e5906dcd3c78edaf7c9d5148c7e389e34c82c86f72f154adb5d923"),
    "pippa": ("uem82D50GRv2Dwma", "d41a8f01d6e33450f1ce062d332914da10beee99e585dab531750706f187c48a"),
    "preston": ("qIxlZ7Ei8KvWlyQH", "6e04b84d3ae8751b22bca0a4f63936f9cb648f4f2182b2d0788071ea1c0b68a1"),
    "reuben": ("CF0NgaMwHMMrHZn0", "dc537478eaadc1a5257fcda2e3501ab81e14c111a5d95a5838f350db2afd0f1a"),
    "russell": ("_6Aslh2DxfmnRLmP", "beae9e4030efce0a935fcb0f807dc0784d598bcaa87ad4aacb047436b1eaa411"),
    "sir-bramwell": ("y2eiKxtQo2B67deU", "b3cea6789aeb58822af16ba08c4e5105d7febb840dcb67b47f426c19d1a8f209"),
    "spencer": ("JOW0vchyswkQUMDS", "cc9ac1107b0ffce282374a19beb7bfa95847724e6b7afbac991b4ae4277d5e6d"),
    "sterling": ("6MFfc37kq0sBjBjy", "0447c106505097813fd0101518973934e288341b187adbfb2d0bf9b4c9a0c02e"),
    "teddy": ("Zn7g6NxLqXlJb7Qi", "baea0ea9506f3237a5ebfc61afb7c72dbd189c5603b199ef42fbb00dbda379e0"),
    "the-snow-queen": ("NIWoEurJHMJjyUTe", "bc8a8fcb95bb4f32d2d4376aa69d81b186b3ba2f8e9b6cb6a403b2b194590e85"),
    "the-thing-under-the-stairs": (
        "GXaSqMEmOg12OIYb",
        "bfa37bac98aefbb9de80f792c47d01a0f9e3b94e73776169040c249c8b722759",
    ),
    "tilly": ("4rdlkbxRv4m3UQTW", "1825368996affd46d115dc77a8e3b0b07dbc375e86109f8e3db44897d842c079"),
    "toby": ("dME3IWyZBvmh1n1q", "09ab315c7f4b72b4d71e66cb756184cedfb1f14d222d096e115bf95bfe7b29dc"),
    "trevor": ("0zLApsZfVLLNaEGl", "dc1341c8937af5534e6bbcc5c0fc5e7c10312229b59061228074f93683fe2261"),
    "vyrmathrax-the-ancient": ("xO8xQo3BrB8FuI6J", "63ab4b15427844a804480a1603774262e8903dee33cb279e2749860dbfaedd10"),
    "zoey": ("NbpkqMVS3CJeq2j8", "97c7f8c253413574406ab80dd23f49c3ebb2517163b00a9bf86b9c4cf43e7e23"),
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch(repo: str, revision: str, name: str, to: Path, expected: str) -> None:
    got = Path(hf_hub_download(repo, name, revision=revision))
    if sha256(got) != expected:
        raise SystemExit(f"{to}: sha256 mismatch")
    to.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(got, to)
    print(f"{to} ok")


def main(dest: Path) -> None:
    for folder, (repo, revision, files) in FILES.items():
        for name, expected in files.items():
            fetch(repo, revision, name, dest / folder / name, expected)
    for voice, (file, expected) in VOICES.items():
        to = dest / "phonon" / "voices" / f"{voice}.safetensors"
        fetch(*VOICES_REPO, f"voices/{file}.safetensors", to, expected)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
