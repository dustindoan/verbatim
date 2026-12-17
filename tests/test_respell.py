import pytest

from verbatim.speak.respell import respell


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("ok, that's ok. Ok?", "okay, that's okay. Okay?"),
        ("OK!", "Okay!"),
        ("C’mon, let's go get 'em.", "Come on, let's go get them."),
        ("Bring a coat, e.g. a warm one.", "Bring a coat, for example a warm one."),
        ("Awwww. Shhhh, er… sorry.", "Aw. Shush, um... sorry."),
        ("IMPORTANT: NO salt. WOW!", "Important: No salt. Wow!"),
        # What it says right already, and words that only contain one on the list.
        ("NASA and the CEO use a USB port, ASAP.", "NASA and the CEO use a USB port, ASAP."),
        ("The US is NOT the UK.", "The US is NOT the UK."),
        ("A book token, a wok, and OKRs.", "A book token, a wok, and OKRs."),
        ("The player era: them, NOW, AWOL.", "The player era: them, NOW, AWOL."),
        ("Don't. It's the dogs' bowl.", "Don't. It's the dogs' bowl."),
        ("", ""),
    ],
)
def test_respell(written, said):
    assert respell(written) == said
