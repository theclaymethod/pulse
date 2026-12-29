"""Pre-synthesis duration model for Qwen3 narration, and the tempo search built on it.

The two coefficients are a least-squares fit to the 70 measured lines of the ten
CTX-PROD-322 pitch decks (tests/fixtures/qwen_timing.json). tests/test_timing.py
refits them, holds out each deck in turn, and scores decks the fit never saw.
"""
from __future__ import annotations

import re

from .ir import swiss_beat_seconds

# Seconds at 1x tempo.
SYLLABLE_SECONDS = 0.129
STRESSED_WORD_SECONDS = 0.284

# macOS Samantha, fitted to the 115 measured lines in the CTX-PROD-433 render receipts.
SAY_SYLLABLE_SECONDS = 0.165
SAY_STRESSED_WORD_SECONDS = 0.158

AUTO_TEMPO_RANGE = (1.35, 2.05)
AUTO_TEMPO_WPM = (220, 245)

# Closed-class words that connected speech reduces. They cost their syllables and nothing more.
REDUCED = frozenset(
    "a an the and or but nor of to in on at by for from with into as is are was be it its this that these those "
    "you your my our we i he she they their them his her do does did can could will would should has have had not "
    "no so if than then when while where what which who how per up".split()
)

ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
        "fifteen sixteen seventeen eighteen nineteen").split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
SCALES = ((10**12, "trillion"), (10**9, "billion"), (10**6, "million"), (1000, "thousand"), (100, "hundred"))
UNITS = {
    "%": "percent", "x": "times", "ms": "milliseconds", "s": "seconds", "mm": "millimeters", "cm": "centimeters",
    "km": "kilometers", "hz": "hertz", "khz": "kilohertz", "kb": "kilobytes", "mb": "megabytes", "gb": "gigabytes",
    "db": "decibels", "deg": "degrees", "k": "thousand", "m": "million", "b": "billion",
    "st": "", "nd": "", "rd": "", "th": "",
}
TOKEN = re.compile(r"\d[\d,]*(?:\.\d+)?|%|[A-Za-z]+(?:'[a-z]+)?")
CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z]{2})|[A-Z]?[a-z']+|[A-Z]+")


def number_words(value: int) -> list[str]:
    if value < 20:
        return [ONES[value]]
    if value < 100:
        tens, rest = divmod(value, 10)
        return [TENS[tens - 2]] + ([ONES[rest]] if rest else [])
    for size, name in SCALES:
        if value >= size:
            head, rest = divmod(value, size)
            return number_words(head) + [name] + (number_words(rest) if rest else [])
    raise ValueError(value)


def _numeral_words(token: str) -> list[str]:
    whole, _, decimals = token.replace(",", "").partition(".")
    spoken = number_words(int(whole)) if len(whole) <= 15 else [ONES[int(d)] for d in whole]
    return spoken + (["point"] + [ONES[int(d)] for d in decimals] if decimals else [])


def is_spelled(token: str) -> bool:
    """Whether an all-caps token is read letter by letter (CRC, API) rather than as a word (NOAA, WOFF)."""
    return token.isupper() and (len(token) <= 3 or not re.search("[AEIOUY]", token))


def syllables(word: str) -> int:
    word = re.sub("[^a-z]", "", word.lower())
    if not word:
        return 0
    stem = re.sub(r"(?<=[^aeiou])e(?=(?:ly|ment|less|ful)$)|(?<=ic)al(?=ly$)", "", word)
    count = len(re.findall("[aeiouy]+", stem))
    if re.search(r"[^aeiouy]e$", stem) and not re.search(r"[^aeiouy]le$", stem):
        count -= 1
    elif re.search(r"[^aeiouytd]ed$", stem) and not re.search(r"[bcdfgkpt][rl]ed$", stem):
        count -= 1
    elif re.search(r"[^aeiouysxzcg]es$", stem) and not re.search(r"([^aeiouy]l|[cs]h)es$", stem):
        count -= 1
    # Vowel pairs that split across syllables: aud-i-o, lin-e-ar, man-u-al.
    count += len(re.findall(r"i[ao](?!us|n)|[^aeiougq]ua|eo(?!u)|iu", stem))
    return max(1, count)


def words(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9][\w.'²%+/-]*", str(text)))


def spoken_words(text: str) -> list[tuple[int, bool]]:
    """(syllables, stressed) for each word as the voice reads it: numerals expanded, acronyms spelled out."""
    out: list[tuple[int, bool]] = []
    after_number = False
    for token in TOKEN.findall(str(text)):
        numeral = token[0].isdigit()
        if numeral:
            out += [(syllables(word), True) for word in _numeral_words(token)]
        elif token == "%" or (after_number and token.lower() in UNITS):
            if unit := UNITS[token.lower()]:
                out.append((syllables(unit), True))
        else:
            for part in CAMEL.findall(token):
                if len(part) > 1 and is_spelled(part):
                    out.append((sum(3 if letter == "W" else 1 for letter in part), True))
                else:
                    out.append((syllables(part), part.lower() not in REDUCED))
        after_number = numeral
    return out


def _modeled_seconds(text: str, tempo: float, syllable: float, stressed_word: float) -> float:
    spoken = spoken_words(text)
    return (syllable * sum(count for count, _ in spoken) + stressed_word * sum(stressed for _, stressed in spoken)) / tempo


def qwen_seconds(text: str, tempo: float) -> float:
    """Predicted Qwen3 narration length, silences trimmed, before any audio exists."""
    return _modeled_seconds(text, tempo, SYLLABLE_SECONDS, STRESSED_WORD_SECONDS)


def say_seconds(text: str, tempo: float) -> float:
    """Predicted macOS `say` narration length, silences trimmed."""
    return _modeled_seconds(text, tempo, SAY_SYLLABLE_SECONDS, SAY_STRESSED_WORD_SECONDS)


NUMBER_WORDS = {word: n for n, word in enumerate(ONES)} | {word: 20 + 10 * n for n, word in enumerate(TENS)}


def spelled_number(text: str) -> float | None:
    """The value of a written-out number such as `two point three four` or `one hundred and five`."""
    whole, point, decimals = " ".join(re.findall("[a-z]+", text.lower())).partition(" point ")
    total = group = 0
    for word in whole.split():
        if word == "and":
            continue
        if word in NUMBER_WORDS:
            group += NUMBER_WORDS[word]
        elif (size := next((size for size, name in SCALES if name == word), None)) is None:
            return None
        elif size == 100:
            group = max(1, group) * 100
        else:
            total, group = total + max(1, group) * size, 0
    digits = decimals.split()
    if any(word not in ONES[:10] for word in digits):
        return None
    return total + group + (float("0." + "".join(str(ONES.index(word)) for word in digits)) if point else 0)


def deck_wpm(lines: list[tuple[str, float]]) -> int:
    """Words per minute of screen time over (text, beat seconds) pairs."""
    clock = sum(seconds for _, seconds in lines)
    return round(sum(words(text) for text, _ in lines) / clock * 60) if clock else 0


def auto_tempo(lines: list[tuple[str, str, float]]) -> float:
    """Pick the Qwen3 tempo for (kind, text, line limit) beats.

    Stay inside AUTO_TEMPO_WPM first, then leave the fewest lines over their limit, then sit
    closest to the middle of the band so synthesis variance does not push the deck out of it.
    The choice ignores the voice cache, so `check` and `build` always agree.
    """
    low, high = AUTO_TEMPO_WPM

    def cost(tempo: float) -> tuple[float, int, float]:
        speech = [qwen_seconds(text, tempo) for _, text, _ in lines]
        wpm = deck_wpm([(text, swiss_beat_seconds(kind, sec)) for (kind, text, _), sec in zip(lines, speech)])
        overruns = sum(sec > limit for (_, _, limit), sec in zip(lines, speech))
        return max(low - wpm, wpm - high, 0), overruns, abs(wpm - (low + high) / 2)

    first, last = (round(edge * 100) for edge in AUTO_TEMPO_RANGE)
    return min((step / 100 for step in range(first, last + 1)), key=cost)
