"""Turns a message into a plain form the detector can scan, while remembering
where each character sat in the original message.

Two jobs: Bangla digits become English digits, and the spaces and dashes people
type inside a long number are removed, so "01712-345678" and "017 1234 5678"
both become "01712345678".
"""

from dataclasses import dataclass

BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

# The characters that can sit inside a number: spaces, every kind of dash, a
# full stop, and the invisible ones. The invisible characters matter most. A
# value pasted with a zero-width space inside it used to defeat every pattern
# and reach the AI in the clear.
#
# Line breaks are here too. On their own they would be dangerous, because
# joining a list of numbers into one long run hides it from us rather than from
# the AI. It is safe only because the detector also reads the message a second
# way, with nothing joined. See digits_only below.
SEPARATORS = (
    " \t\r\n\u00a0-.\u2010\u2011\u2012\u2013\u2014"  # spaces, line breaks, dashes, full stop
    "\u00ad\u200b\u200c\u200d\u2060\ufeff"  # soft hyphen and zero-width characters
)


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


def digits_only(message: str) -> Normalised:
    """The same message with Bangla digits converted and nothing removed, so
    every position is unchanged.

    The detector reads the message this way as well as the joined way. Joining
    is needed for "01712-345678"; not joining is needed for "01712345678
    01812345678", which joining turns into one 22-digit run that matches no
    pattern at all.
    """
    plain = message.translate(BANGLA_DIGITS)
    return Normalised(plain, list(range(len(plain))))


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
