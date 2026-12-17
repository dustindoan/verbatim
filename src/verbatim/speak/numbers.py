"""Numbers, written out in words before they are spoken. Pure: text in, text out.

The voices tried so far misread digits, and sound sure of themselves: "190 degrees" came out as "ninety degrees"
(spikes/text-to-speech, spikes/phonon). Spelled out, they come out right. So `spell` leaves no digit behind: what no
rule recognizes is still read out, as a plain number or digit by digit.

Where a number could be read two ways, the rule picks the reading that can't mislead: "1500" is "one
thousand five hundred" unless a word like "in" or "since" makes it a year."""

import re
import unicodedata
from collections.abc import Callable

ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen"
).split()
TENS = ". . twenty thirty forty fifty sixty seventy eighty ninety".split()
SCALES = ["", "thousand", "million", "billion", "trillion", "quadrillion"]
ORDINALS = {
    "one": "first",
    "two": "second",
    "three": "third",
    "five": "fifth",
    "eight": "eighth",
    "nine": "ninth",
    "twelve": "twelfth",
}
MONTHS = "January February March April May June July August September October November December".split()


def cardinal(n: int) -> str:
    """1250 -> "one thousand two hundred and fifty"."""
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (f"-{ONES[n % 10]}" if n % 10 else "")
    if n < 1000:
        return f"{ONES[n // 100]} hundred" + (f" and {cardinal(n % 100)}" if n % 100 else "")
    groups, rest = [], n
    while rest:
        rest, group = divmod(rest, 1000)
        groups.append(group)
    if len(groups) > len(SCALES):
        return digits(str(n))
    parts = [f"{cardinal(g)} {SCALES[i]}".strip() for i, g in reversed(list(enumerate(groups))) if g]
    if 0 < groups[0] < 100:  # "two thousand and five"
        parts[-1] = f"and {parts[-1]}"
    return " ".join(parts)


def ordinal(n: int) -> str:
    """21 -> "twenty-first"."""
    head, sep, last = re.match(r"(.*?)([ -]?)([a-z]+)$", cardinal(n)).groups()
    if last in ORDINALS:
        return head + sep + ORDINALS[last]
    return head + sep + (last[:-1] + "ieth" if last.endswith("y") else last + "th")


def digits(s: str) -> str:
    """ "0147" -> "zero one four seven"."""
    return " ".join(ONES[int(c)] for c in s if c.isdecimal())


def year(n: int) -> str:
    """2027 -> "twenty twenty-seven"; 2005 -> "two thousand and five"; 1900 -> "nineteen hundred"."""
    if n < 1000 or n > 2999 or n % 1000 < 10:
        return cardinal(n)
    high, low = divmod(n, 100)
    return f"{cardinal(high)} " + ("hundred" if low == 0 else f"oh {ONES[low]}" if low < 10 else cardinal(low))


def number(s: str) -> str:
    """A number as written: "1,250", "12.50", ".5", "007"."""
    whole, point, decimals = s.replace(",", "").partition(".")
    # Nobody says a long run of digits as a quantity, and a leading zero means it isn't one.
    code = "," not in s and (len(whole) > 6 or (len(whole) > 1 and whole[0] == "0"))
    said = digits(whole) if code else cardinal(int(whole or "0"))
    return said + (f" point {digits(decimals)}" if point else "")


def _one(s: str) -> bool:
    return s in ("1", "1.0")


# Written after a number, with or without a space. More than one adds an "s" to the first word.
_UNITS = dict(
    pair.split(" ", 1)
    for pair in (
        "% percent|°C degree Celsius|°F degree Fahrenheit|° degree|km/h kilometre an hour|kph kilometre an hour|"
        "mph mile an hour|m/s metre a second|mg/kg milligram per kilogram|mg/mL milligram per millilitre|"
        "mg/dL milligram per decilitre|mmol/L millimole per litre|mmHg millimetre of mercury|km kilometre|"
        "cm centimetre|mm millimetre|m metre|ft foot|tsp teaspoon|tbsp tablespoon|"
        "lbs pound|lb pound|oz ounce|kg kilogram|mcg microgram|"
        "µg microgram|μg microgram|mg milligram|g gram|mL millilitre|ml millilitre|dL decilitre|L litre|"
        "kWh kilowatt hour|kW kilowatt|W watt|V volt|Hz hertz|kHz kilohertz|MHz megahertz|GHz gigahertz|"
        "KB kilobyte|MB megabyte|GB gigabyte|TB terabyte|ms millisecond|secs second|sec second|mins minute|"
        "min minute|hrs hour|hr hour|h hour"
    ).split("|")
)


def _units(symbol: str, one: bool = False) -> str:
    first, _, rest = _UNITS[symbol].partition(" ")
    if not one and first != "percent" and not first.endswith("hertz"):
        first = "feet" if first == "foot" else first + "s"
    return f"{first} {rest}".strip()


_MONEY = {"$": ("dollar", "cent"), "€": ("euro", "cent"), "£": ("pound", "pence")}
_FRACTIONS = dict(zip("½¼¾⅓⅔⅛⅜⅝⅞", "1/2 1/4 3/4 1/3 2/3 1/8 3/8 5/8 7/8".split(), strict=True))

N = r"(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?![\d])"  # a number as written
START = r"(?<![\w.,])"  # not inside a word or a longer number
# In lower case too, as people type them, but for "may": "you may 2 at a time".
_MONTH = "|".join(f"{m}|{m[:3]}" for m in MONTHS) + "|Sept|" + "|".join(m.lower() for m in MONTHS if m != "May")
_UNIT = "|".join(re.escape(u) for u in sorted(_UNITS, key=len, reverse=True))
_SIGN = r"(?:(?<![\w)\]])[-−])?"
_DAY = r"(?:3[01]|[12]\d|[1-9])(?:st|nd|rd|th)?(?!\d)"
_HALF = r"(?:[ap]m\b|[ap]\.m\.?)"
# "a $20 bill", not "a twenty dollars bill".
_PRICED = r"(?= (?:bill|note|coin|gift|fee|deposit|credit|coupon|fine|ticket|refund|charge|discount)\b)"


def _int(day: str) -> str:
    return re.match(r"\d+", day)[0]


def _month(name: str) -> str:
    return next(m for m in MONTHS if m.startswith(name[:3].capitalize()))


def _signed(s: str) -> str:
    return f"minus {number(s[1:])}" if s[0] in "-−" else number(s)


def _money(m: re.Match) -> str:
    amount, priced = m["amount"], m["priced"]
    unit, small = _MONEY[m["symbol"]]
    scale = m["scale"] or {"k": "thousand", "K": "thousand", "M": "million", "B": "billion"}.get(m["letter"])
    whole, _, cents = amount.partition(".")
    if scale:
        said = f"{number(amount)} {scale} {unit}" + ("" if priced is not None else "s")
    elif len(cents) == 2 and "." in amount:
        parts = []
        if int(whole.replace(",", "") or "0") or not int(cents):
            parts.append(f"{number(whole or '0')} {unit}" + ("" if _one(whole) else "s"))
        if int(cents):
            parts.append(f"{cardinal(int(cents))} {small}" + ("" if int(cents) == 1 or small == "pence" else "s"))
        said = " and ".join(parts)
    else:
        said = f"{number(amount)} {unit}" + ("" if priced is not None or _one(amount) else "s")
    return ("minus " if m["sign"] else "") + said


def _time(m: re.Match) -> str:
    hour, minute, half = int(m["hour"]), int(m["minute"] or "0"), m["half"]
    if hour > 24 or minute > 59:
        return f"{cardinal(hour)} {cardinal(minute)}"
    said = cardinal(hour)
    if minute:
        said += f" oh {ONES[minute]}" if minute < 10 else f" {cardinal(minute)}"
    elif not half:
        said += " o'clock" if 1 <= hour <= 12 else " hundred"
    if not half:
        return said
    # The last full stop of "p.m." may also end the sentence.
    ends = half.endswith(".") and re.match(r"\s*$|\s+[A-Z]", m.string[m.end() :])
    return f"{said} {half[0].lower()} m" + ("." if ends else "")


def _fraction(m: re.Match) -> str:
    whole, top, bottom = m["whole"], int(m["top"]), int(m["bottom"])
    if (top, bottom) == (24, 7):
        return "twenty-four seven"
    if bottom == 10 and not whole:  # a rating
        return f"{cardinal(top)} out of ten"
    if not 2 <= bottom <= 20 or top >= bottom:  # a blood pressure: "120/80"
        said = f"{cardinal(top)} over {cardinal(bottom)}"
        return f"{cardinal(int(whole))}, {said}" if whole else said
    part = {2: "half", 4: "quarter"}.get(bottom) or ordinal(bottom)
    if top > 1:
        part = "halves" if bottom == 2 else part + "s"
    if whole:
        return f"{cardinal(int(whole))} and {'a' if top == 1 and bottom in (2, 4) else cardinal(top)} {part}"
    return f"{cardinal(top)} {part}"


def _unit(m: re.Match) -> str:
    return f"{_signed(m['n'])} {_units(m['unit'], _one(m['n']))}"


def _decade(m: re.Match) -> str:
    n = int(m["tens"])
    tens = TENS[n // 10][:-1] + "ies" if n >= 20 else "tens" if n == 10 else "hundreds"
    return f"{cardinal(int(m['century']))} {tens}" if m["century"] else tens


def _phone(m: re.Match) -> str:
    return ", ".join(digits(g) for g in re.findall(r"\d+", m[0]))


def _range(m: re.Match) -> str:
    a, b = m["a"], m["b"]
    years = all(re.fullmatch(r"(?:1[1-9]|20)\d\d", x) for x in (a, b))
    say = (lambda x: year(int(x))) if years else number
    unit = f"{_MONEY[m['symbol']][0]}s" if m["symbol"] else _units(m["unit"]) if m["unit"] else ""
    return f"{say(a)} to {say(b)} {unit}".rstrip()


def _apart(m: re.Match, said: str) -> str:
    """Letters written against a number are kept apart from its words: "B12" is "B twelve"."""
    before, after = m.string[: m.start()], m.string[m.end() :]
    return f"{' ' if before[-1:].isalnum() else ''}{said}{' ' if after[:1].isalnum() else ''}"


def _date(month: str, day: str, yr: str | None, last: str | None = None) -> str:
    said = f"{_month(month)} {ordinal(int(day))}" + (f" to {ordinal(int(last))}" if last else "")
    return said + (f", {year(int(yr))}" if yr else "")


def _iso(m: re.Match) -> str:
    month, day = int(m["mo"]), int(m["d"])
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return ", ".join(digits(g) for g in m[0].split("-"))
    return _date(MONTHS[month - 1], m["d"], m["y"])


# In order: the most particular way of writing a number first.
_RULES: list[tuple[str, Callable[[re.Match], str]]] = [
    (r"(?i)\b(?P<w>call|dial|phone|text|ring|contact|or) (?P<n>[2-9]11|988)\b", lambda m: f"{m['w']} {digits(m['n'])}"),
    (rf"{START}(?P<y>\d{{4}})-(?P<mo>\d\d)-(?P<d>\d\d)(?!\d)", _iso),
    (
        rf"\b(?P<mo>{_MONTH})\.? (?P<d>{_DAY})(?: ?[-–] ?(?P<d2>{_DAY}))?(?:,? (?P<y>\d{{4}}))?(?![\w:%]|[-–.,/]\d)",
        lambda m: _date(m["mo"], _int(m["d"]), m["y"], m["d2"] and _int(m["d2"])),
    ),
    (
        rf"{START}(?P<d>{_DAY}) (?:of )?(?P<mo>{_MONTH})\b(?:,? (?P<y>\d{{4}})\b)?",
        lambda m: _date(m["mo"], _int(m["d"]), m["y"]),
    ),
    (rf"\b(?P<mo>{_MONTH})\.? (?P<y>[12]\d{{3}})\b", lambda m: f"{_month(m['mo'])} {year(int(m['y']))}"),
    (r"(?<![\w.,-])(?:\+?1[-. ])?(?:\(\d{3}\) ?|\d{3}[-. ])\d{3}[-. ]\d{4}(?![\w-]|[.,]\d)", _phone),
    (r"(?<![\w.,-])\d{3}-\d{4}(?![\w-]|[.,]\d)", _phone),
    (r"(?<![\w.,-])\d+(?:-\d+){2,}(?![\w-])", _phone),
    (rf"(?<=\d) ?[-–] ?(?=\d\d?(?::\d\d| ?{_HALF}))", lambda m: " to "),  # "8-10 a.m."
    (rf"{START}(?P<hour>\d\d?):(?P<minute>\d\d)(?: ?(?P<half>{_HALF}))?(?![\d:])", _time),
    (rf"(?<![\w.,:])(?P<hour>1[0-2]|[1-9])(?P<minute>) ?(?P<half>{_HALF})", _time),
    (
        rf"{START}(?P<symbol>[$€£])?(?P<a>{N}) ?[-–—] ?[$€£]?(?P<b>{N})"
        rf"(?: ?(?P<unit>{_UNIT})(?![\w/]))?(?![\w$]|[-–/]\d| ?=)",
        _range,
    ),
    (
        rf"(?P<sign>(?<![\w)\]])[-−])?(?P<symbol>[$€£]) ?(?P<amount>{N})"
        rf"(?:(?P<letter>[kKMB]\b)|[ -](?P<scale>thousand|million|billion|trillion)\b)?(?P<priced>{_PRICED})?",
        _money,
    ),
    (rf"{START}(?P<a>{N}) ?[x×] ?(?P<b>{N})\b", lambda m: f"{number(m['a'])} by {number(m['b'])}"),
    (rf"{START}(?P<a>{N})[x×](?!\w)", lambda m: f"{number(m['a'])} times"),
    (
        r"(?<!\w)(?P<ft>\d)['’′] ?(?P<in>1[01]|\d)(?:[\"”″]|(?!\w))",
        lambda m: f"{ONES[int(m['ft'])]} foot {ONES[int(m['in'])]}",
    ),
    (r"(?<=/\d\d) ?mmHg\b", lambda m: f" {_units('mmHg')}"),
    (r"(?<![\w./])\d+(?:/\d+){2,}(?![\w/])", lambda m: " slash ".join(_part(p) for p in m[0].split("/"))),
    (r"(?<![\w./,])(?:(?P<whole>\d+) )?(?P<top>\d+)/(?P<bottom>\d+)(?![\w/]|[.,]\d)", _fraction),
    (r"(?<![\d.])\d+(?:\.\d+){2,}(?!\w)", lambda m: _apart(m, " point ".join(map(number, m[0].split("."))))),
    (r"(?<!\w)(?P<century>1[1-9]|20)(?P<tens>\d0)'?s\b", _decade),
    (r"(?<!\w)['’]?(?P<century>)(?P<tens>[2-9]0)'?s\b", _decade),
    (rf"(?<![\w.,])(?P<n>{_SIGN}{N})[ -]?(?P<unit>{_UNIT})(?![\w/])", _unit),
    (rf"{START}(?P<n>\d{{1,3}}(?:,\d{{3}})+|\d+)(?:st|nd|rd|th)\b", lambda m: ordinal(int(m["n"].replace(",", "")))),
    (
        r"(?<=[a-z] )(?P<a>(?:1[1-9]|20)\d\d) (?P<w>to|and) (?P<b>(?:1[1-9]|20)\d\d)(?![\w-]|[.,]\d| [a-z])",
        lambda m: f"{year(int(m['a']))} {m['w']} {year(int(m['b']))}",
    ),
    (
        r"(?i)\b(?P<w>in|since|until|till|before|after|during|by|year|circa|from) (?P<y>(?:1[1-9]|20)\d\d)"
        r"(?![\w-]|[.,]\d| (?:people|more|other|different|times|steps|years|days|hours|words|calories|of)\b)",
        lambda m: f"{m['w']} {year(int(m['y']))}",
    ),
    (r"\((?P<y>(?:1[1-9]|20)\d\d)\)", lambda m: f"({year(int(m['y']))})"),
    (rf"(?<!\w)#(?={N})", lambda m: "number "),
    (rf"(?<=\d) ?([+=<>≤≥÷×*^]) ?(?={_SIGN}{N})", lambda m: f" {_SYMBOLS[m[1]]} "),
    (rf"(?<=\d) [-−] (?={N})", lambda m: " minus "),
    (rf"[~≈] ?(?={N})", lambda m: "about "),
    (rf"([<>≤≥]) ?(?={N})", lambda m: f"{_SYMBOLS[m[1]]} "),
    (rf"(?<=\w)[-–](?={N})", lambda m: " "),  # "COVID-19"
    (rf"(?<![\w)\]])[-−](?={N})", lambda m: "minus "),
    (N, lambda m: _apart(m, number(m[0]))),  # whatever no rule above knew
    (r"\d", lambda m: f" {digits(m[0])} "),  # nothing should be left; if something is, it is still read out
]
_SYMBOLS = {
    "+": "plus",
    "=": "equals",
    "<": "less than",
    ">": "more than",
    "≤": "at most",
    "≥": "at least",
    "÷": "divided by",
    "×": "times",
    "*": "times",
    "^": "to the power of",
}


def _part(p: str) -> str:
    return year(int(p)) if len(p) == 4 else cardinal(int(p))


_COMPILED = [(re.compile(pattern), say) for pattern, say in _RULES]


def spell(text: str) -> str:
    """`text` with every number in words. Text without a number comes back as it was."""
    for glyph, plain in _FRACTIONS.items():
        text = re.sub(rf"(?<=\d) ?{glyph}", f" {plain}", text).replace(glyph, plain)
    text = text.replace("²", " squared").replace("³", " cubed")
    # Other scripts' digits, and the likes of "①", as ordinary ones.
    text = "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() else c for c in text)
    if not any(c.isdigit() for c in text):
        return text
    for pattern, say in _COMPILED:
        text = pattern.sub(say, text)
    return re.sub(r" {2,}", " ", text).strip()
