"""Turns a message into a plain form the detector can scan, while remembering
where each character sat in the original message.

Two jobs: Bangla digits become English digits, and the spaces and dashes people
type inside a long number are removed, so "01712-345678" and "017 1234 5678"
both become "01712345678".
"""

from dataclasses import dataclass

BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

# The space and dash characters people type inside a number.
SEPARATORS = " \t\u00a0-\u2010\u2011\u2012\u2013\u2014"


@dataclass(frozen=True)
class Normalised:
    text: str
    source_index: list[int]
    """source_index[i] is where text[i] sat in the original message."""


def normalise(message: str) -> Normalised:
    plain = message.translate(BANGLA_DIGITS)

    text: list[str] = []
    source_index: list[int] = []
    for i, character in enumerate(plain):
        if character in SEPARATORS and _sits_between_digits(plain, i):
            continue
        text.append(character)
        source_index.append(i)

    return Normalised("".join(text), source_index)


def _is_digit(character: str) -> bool:
    return "0" <= character <= "9"


def _sits_between_digits(text: str, i: int) -> bool:
    return _digit_before(text, i) and _digit_after(text, i)


def _digit_before(text: str, i: int) -> bool:
    j = i - 1
    while j >= 0 and text[j] in SEPARATORS:
        j -= 1
    return j >= 0 and _is_digit(text[j])


def _digit_after(text: str, i: int) -> bool:
    j = i + 1
    while j < len(text) and text[j] in SEPARATORS:
        j += 1
    return j < len(text) and _is_digit(text[j])
