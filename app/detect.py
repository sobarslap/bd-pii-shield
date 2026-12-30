"""Finds Bangladeshi personal data in a message.

Version 1 finds numbers, emails, and a name the customer spells out behind a
cue word. A bare name still needs a language model rather than a pattern, and
addresses are not found at all.

Several of these numbers share a length, so a pattern alone cannot tell them
apart: a 17-digit NID and a birth registration number look identical, and a bare
10-digit number can be an NID, a phone number whose first 0 was left off, or an
order number. Nearby words decide. When nothing nearby helps, we hide the number
anyway and mark it unsure, because a leak cannot be undone but a false alarm can.
"""

import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass

from app.normalise import Normalised, digits_only, normalise

# A run of 10 or more digits. Only a written "+" marks 880 as a country code: a
# bare 8801712345678 is 13 digits, which is also an NID length, so the digits
# stay in the run and the words nearby decide.
# Nine, not ten. A nine-digit run is only kept when an explicit type word
# sits beside it: see the guard in _classify. Without that guard this floor
# would hide routing numbers, dates and reference codes.
NUMBER_RUN = re.compile(r"(?<![\d+])(\+880)?(\d{9,20})(?!\d)")

# A Bangladeshi mobile number, with or without its leading 0.
MOBILE = re.compile(r"0?1[3-9]\d{8}")

# The part after the dot is optional. Someone typing "r12shuvo@gmail" in a
# hurry has still told us their address, and requiring the .com let it
# through in the clear.
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*")

# A one-time code. Four to eight digits, and only ever read as one when the
# word "otp" or "pin" sits beside it, because on its own this shape is a
# price, a year or a reference code. An OTP is a credential, not an
# identifier: hiding it matters more than naming it right.
OTP_RUN = re.compile(r"(?<!\d)\d{4,8}(?!\d)")

# A full date, day and month and year. A bare year is NOT matched: "1995 er
# jaygay 1999" is someone discussing their birth year, and a year alone does
# not identify anybody. A whole date of birth does.
DATE = re.compile(r"(?<!\d)\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}(?!\d)")

# shortcut: we could not confirm the official passport format, so we only read a
# letters-then-digits code as a passport when the word "passport" sits beside it.
# Upgrade once the Department of Immigration and Passports confirms the format.
PASSPORT = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{1,2}\d{6,8}(?![A-Za-z0-9])")

# A mobile number with letters typed into it. "01544-props221" reached the
# model untouched because every pattern above wants a clean run of digits and
# stops at the first letter.
#
# Four things keep this off reference codes, which is the whole difficulty:
# it must open with a real mobile prefix (01[3-9]), end on a digit, hold at
# least one letter, and carry 8 to 13 digits in all - see _is_garbled. Order
# numbers, tracking codes, promo codes and passports all fail the prefix;
# "015 ta" fails the length; "01712345678er" fails the digit ending and is
# left to NUMBER_RUN, which already hides it without swallowing the suffix.
#
# shortcut: a number mangled at its first four characters is still missed, and
# so is one ending in a letter. Upgrade when a labelled set holds either.
GARBLED_MOBILE = re.compile(r"(?<![0-9A-Za-z+])01[3-9][0-9A-Za-z.\-]{3,23}[0-9](?![0-9A-Za-z])")

# A garbled value carries 11 digits at most, so 13 leaves room for a country
# code; below 8 there is not enough of a number left to identify anyone.
GARBLED_DIGITS = range(8, 14)

# A name the customer spells out. Version 1 left names alone, on the grounds
# that a pattern cannot find them. A search of the 200 collected messages
# proved that wrong for the case that matters most: three names in two
# messages, both a customer saying the name on their own NID is wrong, and all
# three went to the model in the clear.
#
# Two things keep this off brands, cities and greetings, which is the whole
# difficulty. The message must carry a name cue word, and the value must be a
# run of capitalised words that does not open a sentence. Across the 200
# collected messages the only mid-sentence capitalised words are the three real
# names, so capitalisation carries real signal here - but only behind the cue
# gate, because a single capitalised "Bkash" would otherwise be a false alarm.
#
# shortcut: a name opening a message or sentence is missed, because every
# sentence opens with a capital, and so is a name written in Bangla letters.
# Upgrade when a labelled set holds either.
NAME_CUES = {"nam", "naam", "name", "names", "naame", "নাম", "নামে", "নামের", "নামটা"}

# Up to six capitalised words. A full stop may sit inside the run, for "Md.
# Karim", but never at its end, so a sentence's own stop stays out of the value.
# Six, not four: a shorter cap split "My Name Is Karim Ahmed" across two runs,
# and the same person then got two different tokens.
NAME_RUN = re.compile(r"[A-Z][a-z]+(?:\.?\s[A-Z][a-z]+){0,5}")

# Capitalised words that are not people. Only the ones leading a run are
# dropped, so "My Name Is Karim" still gives up Karim.
NAME_STOPWORDS = {
    "my", "the", "is", "no", "dear", "hello", "hi", "please", "thanks", "thank",
    "sorry", "help", "sir", "madam", "vai", "bhai", "apu", "apa", "name", "names",
    "nam", "naam", "bkash", "nagad", "rocket", "upay", "bank", "account", "app",
    "dhaka", "chittagong", "sylhet", "customer", "care", "agent", "number",
}

WORD = re.compile(r"[0-9a-zA-Z\u0980-\u09FF]+")

# Words that name the kind of number. Checked within 5 words either side.
STRONG_WORDS = {
    "nid": "NID",
    "nids": "NID",
    "nidno": "NID",
    "nidnumber": "NID",
    "national": "NID",
    "nationalid": "NID",
    "voter": "NID",
    "smartcard": "NID",
    "এনআইডি": "NID",
    "জাতীয়": "NID",
    "পরিচয়": "NID",
    "পরিচয়পত্র": "NID",
    "ভোটার": "NID",
    "birth": "BIRTH",
    "brn": "BIRTH",
    "jonmo": "BIRTH",
    "jonmonibondhon": "BIRTH",
    "nibondhon": "BIRTH",
    "nibondhan": "BIRTH",
    "nibandhan": "BIRTH",
    "জন্ম": "BIRTH",
    "নিবন্ধন": "BIRTH",
    "tin": "TIN",
    "etin": "TIN",
    "tinno": "TIN",
    "টিআইএন": "TIN",
    "account": "BANK",
    "accounts": "BANK",
    "bank": "BANK",
    "hisab": "BANK",
    "hisheb": "BANK",
    "branch": "BANK",
    "হিসাব": "BANK",
    "ব্যাংক": "BANK",
    "অ্যাকাউন্ট": "BANK",
    "card": "CARD",
    "cards": "CARD",
    "visa": "CARD",
    "mastercard": "CARD",
    "debit": "CARD",
    "credit": "CARD",
    "কার্ড": "CARD",
    "otp": "OTP",
    "otps": "OTP",
    "otpcode": "OTP",
    "pin": "OTP",
    "ওটিপি": "OTP",
    "পিন": "OTP",
    # Deliberately NOT "code": it sits beside promo codes and reference
    # numbers far more often than beside a one-time code, and it is a strong
    # word, so it would drag nine-digit reference numbers into hiding too.
    "dob": "DOB",
    "birthday": "DOB",
    "birthdate": "DOB",
    # "jonmo" and the Bangla for birth already mark BIRTH, the registration
    # number, and in both languages the same word covers a birth certificate
    # and a birthday. They are not duplicated here; the date pass below
    # accepts either clue instead, which is safe because a seventeen-digit
    # registration number cannot be mistaken for a date.
    "passport": "PASSPORT",
    "passports": "PASSPORT",
    "পাসপোর্ট": "PASSPORT",
    "order": "ORDER",
    "orders": "ORDER",
    "orderno": "ORDER",
    "orderid": "ORDER",
    "invoice": "ORDER",
    "tracking": "ORDER",
    "parcel": "ORDER",
    "shipment": "ORDER",
    "ticket": "ORDER",
    "trx": "ORDER",
    "txn": "ORDER",
    "transaction": "ORDER",
    "অর্ডার": "ORDER",
    "চালান": "ORDER",
    "phone": "PHONE",
    "mobile": "PHONE",
    "mobil": "PHONE",
    "cell": "PHONE",
    "sim": "PHONE",
    "call": "PHONE",
    "sms": "PHONE",
    "whatsapp": "PHONE",
    "imo": "PHONE",
    "bkash": "PHONE",
    "nagad": "PHONE",
    "rocket": "PHONE",
    "upay": "PHONE",
    "hishabpay": "PHONE",
    "ফোন": "PHONE",
    "মোবাইল": "PHONE",
}

# "Number" on its own says nothing: an order has one too. It counts only when no
# strong word is nearby.
WEAK_WORDS = {
    "number": "PHONE",
    "nombor": "PHONE",
    "nomber": "PHONE",
    "nambar": "PHONE",
    "নম্বর": "PHONE",
    "নাম্বার": "PHONE",
}

NEARBY_WORDS = 5

# For shapes that are indistinguishable from a price or a year, the naming
# word has to be beside the value, not merely in the sentence. Two, because
# Bangla puts a word between: "জন্ম তারিখ <date>" is birth, date, value.
BESIDE = 2


class Words:
    """The words of one message, ready to look up by position.

    Walking the whole list for every number made the cost grow with the square
    of the message length, so the positions are searched rather than scanned.
    """

    def __init__(self, text: str):
        self.found = list(WORD.finditer(text))
        self.starts = [word.start() for word in self.found]
        self.ends = [word.end() for word in self.found]

    def around(self, start: int, end: int, within: int = NEARBY_WORDS) -> list[re.Match]:
        before = bisect_right(self.ends, start)
        after = bisect_left(self.starts, end)
        return (
            self.found[max(0, before - within) : before]
            + self.found[after : after + within]
        )


@dataclass(frozen=True)
class Entity:
    type: str
    """PHONE, NID, BIRTH_REG, TIN, BANK, CARD, PASSPORT, EMAIL, OTP, DOB, NAME,
    or NUMBER when we cannot tell what it is."""
    start: int
    """Where it sits in the original message."""
    end: int
    value: str
    """The data alone, so the same value always gets the same token."""
    score: float


def detect(message: str) -> list[Entity]:
    found = [Entity("EMAIL", m.start(), m.end(), m.group(), 0.95) for m in EMAIL.finditer(message)]

    words = Words(message)
    for match in PASSPORT.finditer(message):
        # Nearby, not nearest. "Passport ta EB7654321, NID nai" put NID closer
        # than passport, the nearest word won, and the number went out in the
        # clear. The pattern here is specific enough to carry that weight.
        if "PASSPORT" in _clues_near(words, match.start(), match.end()):
            found.append(Entity("PASSPORT", match.start(), match.end(), match.group(), 0.85))

    # The message is read two ways. Once with the spaces and dashes inside
    # numbers removed, so "01712-345678" reads as one number. Once with nothing
    # removed, so "01712345678 01812345678" stays as two: joining those made a
    # single 22-digit run, which matched no pattern, and both numbers went out
    # in the clear. Whatever either reading finds is hidden.
    for reading in (normalise(message), digits_only(message)):
        # Built once per reading, not once per number.
        nearby = Words(reading.text)
        for match in NUMBER_RUN.finditer(reading.text):
            entity = _classify(reading, match, nearby)
            if entity is not None:
                found.append(entity)

        # Both of these are too short for NUMBER_RUN's floor, so they need
        # their own pass, and both are gated on an explicit word. They run
        # inside this loop rather than over the raw message so that a code
        # written in Bangla digits is read as the digits it is.
        for pattern, kind, clues in (
            (OTP_RUN, "OTP", {"OTP"}),
            (DATE, "DOB", {"DOB", "BIRTH"}),
        ):
            for match in pattern.finditer(reading.text):
                # Two words, not the usual five. These shapes are also prices
                # and years, so the clue has to be right there. "keu 5000 niye
                # gese ami otp diyi nai" is someone saying money went missing
                # and they gave no code: at five words the 5000 was read as
                # the code and hidden, which is a false alarm on an amount.
                if clues & _clues_near(nearby, match.start(), match.end(), BESIDE):
                    found.append(_spanning(reading, match, kind, 0.85))

    # Read once over the untouched reading, not the joined one: the value has
    # letters in it, so there is nothing to join, and every position still
    # lines up with the original message. NUMBER, never PHONE - a garbled value
    # is not a confirmed mobile number, and only [PHONE_n] may change a phone,
    # so this reaches the customer's own yes instead of being acted on.
    plain = digits_only(message)
    for match in GARBLED_MOBILE.finditer(plain.text):
        if _is_garbled(match.group()):
            found.append(_spanning(plain, match, "NUMBER", 0.6))

    # Names are read off the raw message. They hold no digits, so the readings
    # above would only move their positions about. The cue gate is checked once
    # for the whole message, not per name: in "naam vul ache, Karim er jaygay
    # Korim" the cue sits four words from the first name and six from the
    # second, so a nearby-words test would have missed both.
    if NAME_CUES & {word.lower() for word in WORD.findall(message)}:
        for match in NAME_RUN.finditer(message):
            where = _name_in(message, match)
            if where is not None:
                start, end = where
                # 0.6, not 0.9. A capitalised word behind a cue word is a good
                # guess, not a confirmed name, and NAME is on no tool's field
                # list, so it is hidden and never acted on.
                found.append(Entity("NAME", start, end, message[start:end], 0.6))

    return _without_overlaps(found)


def _name_in(message: str, match: re.Match) -> tuple[int, int] | None:
    """Where the name sits inside a run of capitalised words, or None."""
    before = message[: match.start()].rstrip()
    if not before or before[-1] in ".!?":
        return None
    for word in re.finditer(r"[A-Z][a-z]+", match.group()):
        if word.group().lower() not in NAME_STOPWORDS:
            return match.start() + word.start(), match.end()
    return None


def _is_garbled(value: str) -> bool:
    """A mobile number with letters typed into it, rather than a code that
    merely starts with digits."""
    return any(character.isalpha() for character in value) and (
        sum(character.isdigit() for character in value) in GARBLED_DIGITS
    )


def _spanning(normalised: Normalised, match: re.Match, kind: str, score: float) -> Entity:
    """An entity at the match's place in the ORIGINAL message. The readings
    move characters about, so a span taken from one of them points at the
    wrong thing unless it is mapped back."""
    start = normalised.source_index[match.start()]
    end = normalised.source_index[match.end() - 1] + 1
    return Entity(type=kind, start=start, end=end, value=match.group(), score=score)


def _classify(normalised: Normalised, match: re.Match, words: "Words") -> Entity | None:
    country_code, digits = match.group(1), match.group(2)

    def entity(type_: str, value: str, score: float) -> Entity:
        start = normalised.source_index[match.start()]
        end = normalised.source_index[match.end() - 1] + 1
        return Entity(type=type_, start=start, end=end, value=value, score=score)

    if (country_code or len(digits) == 11) and MOBILE.fullmatch(digits):
        return entity("PHONE", _mobile_value(digits), 0.95)

    clue = _clue(words, match.start(), match.end())

    # Short runs are mostly prices, dates, years, OTPs, reference codes and
    # routing numbers, and hiding those is a false alarm. One is only kept
    # when a strong, explicit type word names it: "tin 445-882-990" is the
    # person telling us what it is.
    if len(digits) < 10 and _strong_clue(words, match.start(), match.end()) is None:
        return None

    if clue == "ORDER" and len(digits) == 10:
        return None
    if clue == "BIRTH" and len(digits) == 17:
        return entity("BIRTH_REG", digits, 0.9)
    if clue == "NID" and len(digits) in (10, 13, 17):
        return entity("NID", digits, 0.9)
    if clue == "TIN" and 9 <= len(digits) <= 12:
        # A TIN is twelve digits. Accepting nine to twelve because someone who
        # writes "tin" beside a number has said what it is, and a mistyped one
        # is exactly when they most need it hidden. Lower score when the
        # length is wrong.
        return entity("TIN", digits, 0.9 if len(digits) == 12 else 0.6)
    if clue == "BANK":
        return entity("BANK", digits, 0.85)
    if clue == "CARD" and _passes_luhn(digits):
        return entity("CARD", digits, 0.9)
    if clue == "CARD" and len(digits) in (15, 16):
        # Says "card", right length, fails the checksum. Luhn is there to stop
        # us calling any sixteen digits a card; it is not there to overrule
        # the word "card" sitting next to them. A mistyped card number is
        # still a card number. It was being hidden as an unclear NUMBER,
        # which was safe but told the audit log the wrong thing.
        return entity("CARD", digits, 0.6)
    if clue == "PHONE" and (phone := _mobile_value(digits)):
        return entity("PHONE", phone, 0.85)

    if len(digits) == 16 and _passes_luhn(digits):
        return entity("CARD", digits, 0.9)
    if len(digits) == 13:
        # 880 then a mobile number is also 13 digits, so this may be either.
        return entity("NID", digits, 0.7 if _mobile_value(digits) else 0.9)
    if len(digits) == 17:
        # A birth registration number is also 17 digits, so this may be either.
        return entity("NID", digits, 0.7)

    # Any other long run is hidden as an unclear number: safe, but it will show
    # up as a false alarm when the writer meant something harmless.
    return entity("NUMBER", digits, 0.5)


def _mobile_value(digits: str) -> str | None:
    """The 11-digit mobile number this run holds, or None if it is not one.
    A leading 880 is read as the country code."""
    for candidate in (digits, digits.removeprefix("880")):
        if MOBILE.fullmatch(candidate):
            return candidate if candidate.startswith("0") else "0" + candidate
    return None


def _passes_luhn(digits: str) -> bool:
    total = 0
    for position, character in enumerate(reversed(digits)):
        digit = int(character)
        if position % 2:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def _clues_near(words: "Words", start: int, end: int, within: int = NEARBY_WORDS) -> set[str]:
    """Every naming word nearby, not only the nearest one.

    Used where the pattern itself is specific enough that the word only has to
    be in the neighbourhood. A number run is not: for those, the nearest word
    decides, or a message naming two document types would label both the same.
    """
    kinds = set()
    for word in words.around(start, end, within):
        kind = STRONG_WORDS.get(word.group().lower()) or WEAK_WORDS.get(word.group().lower())
        if kind is not None:
            kinds.add(kind)
    return kinds


def _strong_clue(words: "Words", start: int, end: int) -> str | None:
    """The nearest explicit type word, ignoring the weak ones.

    "number" is weak: it sits beside routing numbers and order numbers as
    readily as beside a phone. Short runs need more than that.
    """
    for word in words.around(start, end):
        kind = STRONG_WORDS.get(word.group().lower())
        if kind is not None:
            return kind
    return None


def _clue(words: "Words", start: int, end: int) -> str | None:
    """What the nearest naming word says this value is."""
    best: str | None = None
    best_rank = None
    for word in words.around(start, end):
        written = word.group().lower()
        kind = STRONG_WORDS.get(written) or WEAK_WORDS.get(written)
        if kind is None:
            continue
        distance = start - word.end() if word.end() <= start else word.start() - end
        # A strong word always beats a weak one, however far away it is.
        rank = (0 if written in STRONG_WORDS else 1, distance)
        if best_rank is None or rank < best_rank:
            best, best_rank = kind, rank
    return best


def _without_overlaps(found: list[Entity]) -> list[Entity]:
    """Keeps the longest match where two overlap, so masking cannot cut a value
    in half. An email holding a phone number is one email, not both."""
    kept: list[Entity] = []
    for entity in sorted(found, key=lambda e: (e.start - e.end, e.start)):
        if any(entity.start < other.end and other.start < entity.end for other in kept):
            continue
        kept.append(entity)
    return sorted(kept, key=lambda e: e.start)
