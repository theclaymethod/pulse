"""Pre-TTS spoken-form normalizer for Pulse narration lines.

Rewrites raw digits, ordinals, decimals, percentages, units, HTTP status
classes, technical acronyms, and known Qwen3-TTS pronunciation pitfalls into
unambiguous spoken English. Applied ONLY to the TTS synthesis input string so
on-screen typography stays crisp (e.g. "WOFF2", "T3", "4 added, 6 updated").
"""
from __future__ import annotations

import re

_ONES = (
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
    "seventeen", "eighteen", "nineteen",
)
_TENS = ("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
_SCALES = (
    (10**12, "trillion"),
    (10**9, "billion"),
    (10**6, "million"),
    (1000, "thousand"),
    (100, "hundred"),
)

_ORDINAL_IRREGULAR = {
    "one": "first",
    "two": "second",
    "three": "third",
    "five": "fifth",
    "eight": "eighth",
    "nine": "ninth",
    "twelve": "twelfth",
}

# Explicit unit table: lowercase key -> (singular, plural)
UNIT_MAP: dict[str, tuple[str, str]] = {
    "ms": ("millisecond", "milliseconds"),
    "us": ("microsecond", "microseconds"),
    "ns": ("nanosecond", "nanoseconds"),
    "sec": ("second", "seconds"),
    "secs": ("second", "seconds"),
    "min": ("minute", "minutes"),
    "mins": ("minute", "minutes"),
    "hr": ("hour", "hours"),
    "hrs": ("hour", "hours"),
    "kb": ("kilobyte", "kilobytes"),
    "mb": ("megabyte", "megabytes"),
    "gb": ("gigabyte", "gigabytes"),
    "tb": ("terabyte", "terabytes"),
    "kib": ("kibibyte", "kibibytes"),
    "mib": ("mebibyte", "mebibytes"),
    "gib": ("gibibyte", "gibibytes"),
    "fps": ("frame per second", "frames per second"),
    "db": ("decibel", "decibels"),
    "dbfs": ("decibel full scale", "decibels full scale"),
    "dbtp": ("decibel true peak", "decibels true peak"),
    "lufs": ("L U F S", "L U F S"),
    "wpm": ("word per minute", "words per minute"),
    "bpm": ("beat per minute", "beats per minute"),
    "hz": ("hertz", "hertz"),
    "khz": ("kilohertz", "kilohertz"),
    "mhz": ("megahertz", "megahertz"),
    "ghz": ("gigahertz", "gigahertz"),
    "mm": ("millimeter", "millimeters"),
    "cm": ("centimeter", "centimeters"),
    "km": ("kilometer", "kilometers"),
    "px": ("pixel", "pixels"),
    "tok": ("token", "tokens"),
}

# Units that are only expanded when directly attached to a number (e.g. "5.6s", "1.65x", "0.6B").
_ATTACHED_ONLY_UNITS: dict[str, tuple[str, str]] = {
    "s": ("second", "seconds"),
    "x": ("times", "times"),
    "k": ("thousand", "thousand"),
    "m": ("million", "million"),
    "b": ("billion", "billion"),
}

# Technical acronyms & alphanumeric tokens that TTS models frequently mangle.
ACRONYM_MAP: dict[str, str] = {
    "WOFF2": "woff two",
    "WOFF": "woff",
    "GSUB": "G sub",
    "GPOS": "G pos",
    "COLR": "color",
    "T3": "T three",
    "CRC": "C R C",
    "API": "A P I",
    "APIs": "A P Is",
    "GPU": "G P U",
    "GPUs": "G P Us",
    "CPU": "C P U",
    "CPUs": "C P Us",
    "CLI": "C L I",
    "CLIs": "C L Is",
    "JSONL": "J S O N L",
    "MCP": "M C P",
    "RL": "R L",
    "ODE": "O D E",
    "ODEs": "O D Es",
    "SHA": "S H A",
    "FFT": "F F T",
    "FSK": "F S K",
    "DSP": "D S P",
    "ASR": "A S R",
    "TTS": "T T S",
    "WER": "W E R",
    "VAD": "V A D",
    "LUFS": "L U F S",
    "WPM": "W P M",
    "FPS": "F P S",
    "UI": "U I",
    "UX": "U X",
    "CI": "C I",
    "HTML": "H T M L",
    "CSS": "C S S",
    "SVG": "S V G",
    "PNG": "P N G",
    "PNGs": "P N Gs",
    "PDF": "P D F",
    "PDFs": "P D Fs",
    "URL": "U R L",
    "URLs": "U R Ls",
    "HTTP": "H T T P",
    "HTTPS": "H T T P S",
    "SDK": "S D K",
    "SFX": "S F X",
    "SNR": "S N R",
    "SSIM": "S S I M",
    "OCR": "O C R",
    "RGB": "R G B",
    "BFG": "B F G",
    "HUD": "H U D",
    "JS": "J S",
    "LLM": "L L M",
    "LLMs": "L L Ms",
    "MLX": "M L X",
    "BPC": "B P C",
    "fframes": "F frames",
    "DSL": "D S L",
    "TTFP": "T T F P",
    "UTF": "U T F",
}

# Apply before acronym expansion so "live UI" still has its noun. Avoid
# respelling the verb in "we live here" or changing captions and ASR references.
HOMOGRAPHS = {
    re.compile(r"\blive(?=[ -](?:demos?|fonts?|ternary|UI|streams?|captures?|previews?|pages?|video|data|feeds?|updates?|shows?|broadcasts?)\b)", re.I): "lyve",
}

# Known Qwen3-TTS pronunciation pitfalls documented in DIRECTOR_AUDIT.md.
# Applied only to TTS synthesis input (not to ASR reference canonicalization).
QWEN3_PITFALLS: dict[str, str] = {
    "LoRA": "Laura",
    "forte": "for-tay",
    "Hann": "Hahn",
    "checksum": "check sum",
    "checksums": "check sums",
    "Chromium": "Chrome-ium",
}

_CURRENCY_MAP = {
    "$": ("dollar", "dollars"),
    "€": ("euro", "euros"),
    "£": ("pound", "pounds"),
}

_HYPHEN_MODIFIERS = (
    "tone|bit|pin|key|note|digit|way|step|boss|pass|stage|frame|pixel|"
    "second|minute|hour|day|week|month|year|point|star|line|byte|word|"
    "card|beat|layer|tier|core|channel|track|fold|part|item|row|col"
)

_HTTP_CLASS_RE = re.compile(r"\b([1-5])[xX]{2}\b")
_ALNUM_PREFIX_RE = re.compile(r"\b(CRC|UTF|SHA|ISO|RFC|MP|AV|VP|ES|CSS|HTML)-?(\d+)\b")
_H26X_RE = re.compile(r"\bH\.?26([45])\b", re.I)
_HTTP_VER_RE = re.compile(r"\bHTTP/(\d+(?:\.\d+)?)\b")
_DIM_RE = re.compile(r"\b([23])D\b")
_VERSION_RE = re.compile(r"\bv(\d+(?:\.\d+)+)\b")
_ASPECT_RE = re.compile(r"\b(1:1|4:3|3:2|16:9|9:16|16:10|21:9)\b")
_CURRENCY_RE = re.compile(r"(?<![A-Za-z0-9_])([$€£])(\d[\d,]*(?:\.\d+)?)([KMB])?(?![A-Za-z0-9_])")
_ORDINAL_RE = re.compile(r"\b(\d+)(st|nd|rd|th)\b", re.I)
_PERCENT_RE = re.compile(r"(?<![A-Za-z0-9_])([+-])?(\d[\d,]*(?:\.\d+)?)%")

_SPACE_UNIT_ALT = "|".join(sorted(UNIT_MAP.keys(), key=len, reverse=True))
_ATTACHED_UNIT_ALT = "|".join(sorted((*UNIT_MAP.keys(), *_ATTACHED_ONLY_UNITS.keys()), key=len, reverse=True))

_NUM_ATTACHED_UNIT_RE = re.compile(
    rf"(?<![A-Za-z0-9_])([+-])?(\d[\d,]*(?:\.\d+)?)({_ATTACHED_UNIT_ALT})\b",
    re.I,
)
_NUM_SPACE_UNIT_RE = re.compile(
    rf"(?<![A-Za-z0-9_])([+-])?(\d[\d,]*(?:\.\d+)?)\s+({_SPACE_UNIT_ALT})\b",
    re.I,
)
_HYPHEN_MOD_RE = re.compile(rf"\b(\d[\d,]*)-({_HYPHEN_MODIFIERS})\b", re.I)
_RANGE_RE = re.compile(r"\b(\d[\d,]*(?:\.\d+)?)-(\d[\d,]*(?:\.\d+)?)\b")
_BARE_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])([+-])?(\d[\d,]*(?:\.\d+)?)(?![A-Za-z0-9_])")

_ACRONYM_RE = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in sorted(ACRONYM_MAP.keys(), key=len, reverse=True)) + r")\b"
)
_PITFALL_RE = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in sorted(QWEN3_PITFALLS.keys(), key=len, reverse=True)) + r")\b"
)


def int_to_words(value: int) -> str:
    """Convert a non-negative integer into spoken English words."""
    if value < 0:
        return "minus " + int_to_words(-value)
    if value < 20:
        return _ONES[value]
    if value < 100:
        tens, rest = divmod(value, 10)
        return _TENS[tens - 2] + (f" {_ONES[rest]}" if rest else "")
    for size, name in _SCALES:
        if value >= size:
            head, rest = divmod(value, size)
            tail = f" {int_to_words(rest)}" if rest else ""
            return f"{int_to_words(head)} {name}{tail}"
    raise ValueError(value)


def ordinal_to_words(value: int) -> str:
    """Convert a positive integer into its English ordinal (1 -> 'first', 21 -> 'twenty first')."""
    if value <= 0:
        return int_to_words(value)
    parts = int_to_words(value).split()
    last = parts[-1]
    if last in _ORDINAL_IRREGULAR:
        parts[-1] = _ORDINAL_IRREGULAR[last]
    elif last.endswith("y"):
        parts[-1] = last[:-1] + "ieth"
    else:
        parts[-1] = last + "th"
    return " ".join(parts)


def decimal_to_words(raw: str, *, sign: str | None = None) -> str:
    """Convert an integer or decimal numeric string (with optional commas/sign) to spoken words."""
    cleaned = raw.replace(",", "")
    prefix = ""
    if sign == "-":
        prefix = "minus "
    elif sign == "+":
        prefix = "plus "
    whole_str, dot, frac_str = cleaned.partition(".")
    if len(whole_str) <= 15:
        whole_words = int_to_words(int(whole_str))
    else:
        whole_words = " ".join(_ONES[int(ch)] for ch in whole_str)
    if not dot:
        return prefix + whole_words
    frac_words = " ".join(_ONES[int(ch)] for ch in frac_str)
    return f"{prefix}{whole_words} point {frac_words}"


def _is_singular(raw_num: str, sign: str | None) -> bool:
    if sign == "-":
        return False
    cleaned = raw_num.replace(",", "")
    return cleaned == "1"


def _allow_sign(text: str, start: int, sign: str | None) -> str | None:
    """Only treat leading '-' or '+' as a numeric sign when not attached to a preceding word."""
    if not sign:
        return None
    if start == 0:
        return sign
    prev = text[start - 1]
    if prev in " \t\n([{:;,=<>\"'":
        return sign
    return None


def _replace_unit(match: re.Match[str], full_text: str, lookup: dict[str, tuple[str, str]]) -> str:
    raw_sign, num_str, unit_raw = match.group(1), match.group(2), match.group(3)
    # Disambiguate lowercase "m" or "b" only when appropriate; case-sensitive check for scale suffixes.
    unit_key = unit_raw.lower()
    if unit_raw == "m" and unit_key in _ATTACHED_ONLY_UNITS:
        # Lowercase attached "m" like "5m" is ambiguous (meters vs minutes); prefer "million" for uppercase "M".
        singular, plural = ("meter", "meters")
    elif unit_raw == "b" and unit_key in _ATTACHED_ONLY_UNITS:
        singular, plural = ("byte", "bytes")
    else:
        singular, plural = lookup[unit_key]
    sign = _allow_sign(full_text, match.start(), raw_sign)
    prefix = "" if sign or not raw_sign else raw_sign
    spoken_num = decimal_to_words(num_str, sign=sign)
    unit_word = singular if _is_singular(num_str, sign) else plural
    return f"{prefix}{spoken_num} {unit_word}"


def normalize_for_tts(
    text: str,
    *,
    custom_lexicon: dict[str, str] | None = None,
    phonetic_pitfalls: bool = True,
) -> str:
    """Rewrite `text` into unambiguous spoken English for TTS synthesis only.

    Leaves on-screen strings untouched when callers pass only the TTS payload.
    Set `phonetic_pitfalls=False` to produce canonical dictionary-spelled words
    suitable for ASR reference alignment.
    """
    out = str(text)
    if not out.strip():
        return out

    # Normalize em/en dashes to spoken comma pauses.
    out = re.sub(r"\s*[—–]\s*", ", ", out)

    # 1. Explicit alphanumeric/domain identifiers before general number expansion.
    out = _HTTP_CLASS_RE.sub(lambda m: f"{int_to_words(int(m.group(1)))} hundred", out)
    out = _H26X_RE.sub(lambda m: f"H two sixty {int_to_words(int(m.group(1)))}", out)
    out = _HTTP_VER_RE.sub(lambda m: f"H T T P {decimal_to_words(m.group(1))}", out)
    out = _DIM_RE.sub(lambda m: f"{int_to_words(int(m.group(1)))} D", out)

    def _alnum_prefix(m: re.Match[str]) -> str:
        prefix, digits = m.group(1), m.group(2)
        spoken_prefix = ACRONYM_MAP.get(prefix, " ".join(prefix))
        return f"{spoken_prefix} {int_to_words(int(digits))}"

    out = _ALNUM_PREFIX_RE.sub(_alnum_prefix, out)

    def _version_sub(m: re.Match[str]) -> str:
        parts = m.group(1).split(".")
        return "version " + " point ".join(int_to_words(int(p)) for p in parts)

    out = _VERSION_RE.sub(_version_sub, out)

    def _aspect_sub(m: re.Match[str]) -> str:
        a, b = m.group(1).split(":")
        joiner = "to" if a == b else "by"
        return f"{int_to_words(int(a))} {joiner} {int_to_words(int(b))}"

    out = _ASPECT_RE.sub(_aspect_sub, out)

    # 2. Acronyms with embedded digits or fixed pronunciation before bare numbers.
    out = re.sub(r"\bWOFF2\b", "woff two", out)
    out = re.sub(r"\bT3\b", "T three", out)

    # 3. Currency ($0, $42.50, $12M).
    def _currency_sub(m: re.Match[str]) -> str:
        sym, num_str, scale = m.group(1), m.group(2), m.group(3)
        singular, plural = _CURRENCY_MAP[sym]
        spoken_num = decimal_to_words(num_str)
        if scale:
            scale_word = {"K": "thousand", "M": "million", "B": "billion"}[scale]
            return f"{spoken_num} {scale_word} {plural}"
        unit = singular if _is_singular(num_str, None) else plural
        return f"{spoken_num} {unit}"

    out = _CURRENCY_RE.sub(_currency_sub, out)

    # 4. Ordinals (1st, 2nd, 3rd, 21st).
    out = _ORDINAL_RE.sub(lambda m: ordinal_to_words(int(m.group(1))), out)

    # 5. Percentages (5%, 95.2%, -10%).
    def _pct_sub(m: re.Match[str]) -> str:
        sign = _allow_sign(out, m.start(), m.group(1))
        prefix = "" if sign or not m.group(1) else m.group(1)
        return f"{prefix}{decimal_to_words(m.group(2), sign=sign)} percent"

    out = _PERCENT_RE.sub(_pct_sub, out)

    # 6. Numbers with units (attached first, then space-separated).
    combined_units = {**UNIT_MAP, **_ATTACHED_ONLY_UNITS}
    out = _NUM_ATTACHED_UNIT_RE.sub(lambda m: _replace_unit(m, out, combined_units), out)
    out = _NUM_SPACE_UNIT_RE.sub(lambda m: _replace_unit(m, out, UNIT_MAP), out)

    # 7. Hyphenated numeric modifiers ("16-tone", "64-bit", "4-boss") and numeric ranges ("3-5").
    out = _HYPHEN_MOD_RE.sub(lambda m: f"{int_to_words(int(m.group(1).replace(',', '')))} {m.group(2)}", out)
    out = _RANGE_RE.sub(lambda m: f"{decimal_to_words(m.group(1))} to {decimal_to_words(m.group(2))}", out)

    # 8. Remaining standalone numbers & decimals ("4 added, 6 updated", "8 dishes", "-14.0").
    def _bare_num_sub(m: re.Match[str]) -> str:
        sign = _allow_sign(out, m.start(), m.group(1))
        prefix = "" if sign or not m.group(1) else m.group(1)
        return f"{prefix}{decimal_to_words(m.group(2), sign=sign)}"

    out = _BARE_NUMBER_RE.sub(_bare_num_sub, out)

    if phonetic_pitfalls:
        for pattern, pronunciation in HOMOGRAPHS.items():
            out = pattern.sub(pronunciation, out)

    # 9. Standalone technical acronyms (WOFF, GSUB, COLR, CRC, API, GPU, CLI, JSONL, MCP, RL, ODE, ...).
    out = _ACRONYM_RE.sub(lambda m: ACRONYM_MAP[m.group(1)], out)

    # 10. Known Qwen3 pronunciation pitfalls (TTS-only phonetic guidance).
    if phonetic_pitfalls:
        out = _PITFALL_RE.sub(lambda m: QWEN3_PITFALLS[m.group(1)], out)

    # 11. Optional caller-provided lexicon overrides.
    if custom_lexicon:
        lex_re = re.compile(
            r"\b(" + "|".join(re.escape(k) for k in sorted(custom_lexicon.keys(), key=len, reverse=True)) + r")\b"
        )
        out = lex_re.sub(lambda m: custom_lexicon[m.group(1)], out)

    # Normalize spacing cleanly while preserving punctuation.
    out = re.sub(r"[ \t]{2,}", " ", out).strip()
    return out
