"""Numbers into words. A wrong number sounds just as sure as a right one, so this is tested by sweeping
whole ranges and reading the words back, as well as by example."""

import random
import re

import pytest

from verbatim.speak.numbers import MONTHS, ONES, SCALES, TENS, cardinal, number, ordinal, spell, year

WORDS = {**{w: i for i, w in enumerate(ONES)}, **{w: i * 10 for i, w in enumerate(TENS) if i > 1}}


def read(said: str) -> int:
    """The number a cardinal's words name, worked out apart from the code that wrote them."""
    total = group = 0
    for word in said.replace("-", " ").split():
        if word == "hundred":
            group *= 100
        elif word in SCALES[1:]:
            total, group = total + group * 1000 ** SCALES.index(word), 0
        elif word != "and":
            group += WORDS[word]
    return total + group


def read_year(said: str) -> int:
    words = said.replace("-", " ").split()
    if "thousand" in words:
        return read(said)
    if words[-1] == "hundred":
        return read(" ".join(words[:-1])) * 100
    split = 2 if WORDS[words[0]] >= 20 and WORDS[words[1]] < 10 and words[1] != "oh" else 1
    return read(" ".join(words[:split])) * 100 + read(" ".join(w for w in words[split:] if w != "oh"))


WORDS["oh"] = 0


def test_every_number_to_twenty_thousand_and_a_sample_beyond_reads_back():
    rng = random.Random(1)
    for n in [*range(20_000), *(rng.randrange(10 ** rng.randint(5, 17)) for _ in range(20_000))]:
        assert read(cardinal(n)) == n, n


def test_every_number_in_a_sentence_reads_back():
    for n in range(10_000):
        assert read(spell(f"There were {n} people.")[len("There were ") : -len(" people.")]) == n
        assert read(spell(f"There were {n:,} people.")[len("There were ") : -len(" people.")]) == n


def test_every_year_reads_back():
    for n in range(1100, 2100):
        assert read_year(year(n)) == n, (n, year(n))
        assert spell(f"It opened in {n}.") == f"It opened in {year(n)}."


def test_every_price_to_a_hundred_dollars():
    for cents in range(1, 10_000):
        said = spell(f"It costs ${cents // 100}.{cents % 100:02}.")
        dollars = re.search(r"costs (?:(.+?) dollars?)?(?: and )?(?:(.+?) cents?)?\.$", said)
        assert dollars, said
        assert read(dollars[1] or "zero") * 100 + read(dollars[2] or "zero") == cents, said


def test_every_minute_of_the_day():
    for minute in range(24 * 60):
        h, m = divmod(minute, 60)
        for text in (f"{h}:{m:02}", f"{h:02}:{m:02}"):
            said = spell(f"Meet at {text}, please.")
            words = re.fullmatch(r"Meet at (.+), please\.", said)[1]
            if m == 0:
                assert words == cardinal(h) + (" o'clock" if 1 <= h <= 12 else " hundred")
            else:
                assert words == f"{cardinal(h)} {'oh ' if m < 10 else ''}{cardinal(m)}"
        half = "am" if h < 12 else "pm"
        assert spell(f"{h % 12 or 12}:{m:02} {half}").endswith(f" {half[0]} m")


def test_every_day_of_the_year_however_written():
    for i, month in enumerate(MONTHS, 1):
        for day in range(1, 32):
            said = f"{month} {ordinal(day)}, twenty twenty-seven"
            for text in (
                f"{month} {day}, 2027",
                f"{month[:3]} {day}, 2027",
                f"{month[:3]}. {day}, 2027",
                f"{month} {ordinal_digits(day)}, 2027",
                f"{day} {month} 2027",
                f"2027-{i:02}-{day:02}",
            ):
                assert spell(f"Due {text}.") == f"Due {said}.", text


def ordinal_digits(n: int) -> str:
    return f"{n}" + ("th" if 10 < n % 100 < 14 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


def test_every_ordinal_is_its_cardinal_with_the_last_word_changed():
    irregular = {"first": "one", "second": "two", "third": "three", "fifth": "five", "eighth": "eight"}
    irregular |= {"ninth": "nine", "twelfth": "twelve"}
    for n in range(1, 2000):
        words = re.split(r"([ -])", ordinal(n))
        last = words[-1]
        words[-1] = irregular.get(last) or (last[:-4] + "y" if last.endswith("ieth") else last[:-2])
        assert read("".join(words)) == n, ordinal(n)
        assert spell(f"the {ordinal_digits(n)} time") == f"the {ordinal(n)} time"


def test_no_digit_is_ever_left_and_no_word_is_lost():
    """Digits thrown together with everything that gives them a meaning: whatever comes out, the words
    around them are kept, and there is nothing left for the voice to misread."""
    rng = random.Random(2)
    pieces = list("0123456789" * 3 + ".,:/-–$€£%°#+=<>~'\"()x×^ ")
    pieces += [
        " pm",
        " a.m.",
        "km",
        " mg",
        "st",
        "th",
        " May ",
        " in ",
        " million",
        "½",
        "²",
        "٣",
        "v",
        "kg",
        "mmHg",
        "s",
        "\n",
    ]
    for _ in range(50_000):
        text = "".join(rng.choice(pieces) for _ in range(rng.randint(1, 14)))
        said = spell(f"before {text} after")
        assert not any(c.isdigit() for c in said), (text, said)
        assert said.startswith("before"), (text, said)
        assert said.endswith("after"), (text, said)


@pytest.mark.parametrize("text", ["No numbers here.", "Two  spaces", "", "  ", "Café – naïve?", "line\nline"])
def test_text_without_a_number_is_not_touched(text):
    assert spell(text) == text


@pytest.mark.parametrize(
    ("text", "said"),
    [
        # What the voices got wrong in the spikes.
        ("Preheat the oven to 190 degrees.", "Preheat the oven to one hundred and ninety degrees."),
        ("Bake at 175 for 45 minutes.", "Bake at one hundred and seventy-five for forty-five minutes."),
        ("Call 250-555-0147.", "Call two five zero, five five five, zero one four seven."),
        ("a $20 bill", "a twenty dollar bill"),
        # Quantities
        ("-5°C", "minus five degrees Celsius"),
        ("1 tsp salt, 2 tbsp oil", "one teaspoon salt, two tablespoons oil"),
        ("1 kg, 2 kg, 1.5 kg", "one kilogram, two kilograms, one point five kilograms"),
        ("6 ft and 1 ft", "six feet and one foot"),
        ("50 km/h", "fifty kilometres an hour"),
        ("7.5 mg/kg", "seven point five milligrams per kilogram"),
        ("99.9%", "ninety-nine point nine percent"),
        ("10-15 minutes", "ten to fifteen minutes"),
        ("pp. 10–12", "pp. ten to twelve"),
        ("about 3.5x", "about three point five times"),
        ("4x6", "four by six"),
        ("5 m²", "five metres squared"),
        ("6'2\"", "six foot two"),
        ("a 12-hour shift", "a twelve-hour shift"),
        ("5 in the morning", "five in the morning"),
        # Fractions, and what only looks like one
        ("1 1/2 cups", "one and a half cups"),
        ("2½ cups", "two and a half cups"),
        ("3/4 cup", "three quarters cup"),
        ("120/80 mmHg", "one hundred and twenty over eighty millimetres of mercury"),
        ("8/10", "eight out of ten"),
        ("24/7", "twenty-four seven"),
        # Money
        ("$1", "one dollar"),
        ("$0.50", "fifty cents"),
        ("$1.5 million", "one point five million dollars"),
        ("$2.5M", "two point five million dollars"),
        ("€3.50", "three euros and fifty cents"),
        ("£1.05", "one pound and five pence"),
        ("-$20", "minus twenty dollars"),
        ("$5-10 each", "five to ten dollars each"),
        # Dates, years and times
        ("March 14-16", "March fourteenth to sixteenth"),
        ("on november 2, 1982", "on November second, nineteen eighty-two"),
        ("Sept. 9", "September ninth"),
        ("you may 2 at a time", "you may two at a time"),
        ("3/14/2027", "three slash fourteen slash twenty twenty-seven"),
        ("in the 1990s", "in the nineteen nineties"),
        ("the '80s", "the eighties"),
        ("2019-2023", "twenty nineteen to twenty twenty-three"),
        ("from 2010 to 2015", "from twenty ten to twenty fifteen"),
        ("1999 steps", "one thousand nine hundred and ninety-nine steps"),
        ("in 1500 mL", "in one thousand five hundred millilitres"),
        ("8-10 a.m. daily", "eight to ten a m daily"),
        ("at 3 p.m. Then go", "at three p m. Then go"),
        ("at 3 p.m. sharp", "at three p m sharp"),
        # Identifiers, read digit by digit
        ("Call 911 or 811.", "Call nine one one or eight one one."),
        ("911 people", "nine hundred and eleven people"),
        ("1-800-555-0199", "one, eight zero zero, five five five, zero one nine nine"),
        ("(250) 555-0147", "two five zero, five five five, zero one four seven"),
        ("007", "zero zero seven"),
        ("order 123456789", "order one two three four five six seven eight nine"),
        ("v0.1.1", "v zero point one point one"),
        ("B12, MP3, H2O, COVID-19", "B twelve, MP three, H two O, COVID nineteen"),
        ("#1", "number one"),
        # Sums
        ("2+2=4", "two plus two equals four"),
        ("10 - 3 = 7", "ten minus three equals seven"),
        ("<5 or ≥18", "less than five or at least eighteen"),
        ("~50", "about fifty"),
        ("1. First\n2. Second", "one. First\ntwo. Second"),
    ],
)
def test_by_example(text, said):
    assert spell(text) == said


def test_a_number_on_its_own():
    assert number("1,250") == "one thousand two hundred and fifty"
    assert number("12.05") == "twelve point zero five"
    assert number(".5") == "zero point five"
