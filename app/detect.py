"""Finds Bangladeshi personal data in a message.

Version 1 finds phone numbers and NID numbers only. Names and addresses are not
found, because they need a language model rather than a pattern.

The hard case is a bare 10-digit number. It can be an NID, a phone number whose
first 0 was left off, or an order number. Nearby words decide. When nothing
nearby helps, we hide it anyway and say we are unsure, because a leak cannot be
undone but a false alarm can.
"""

import re
from dataclasses import dataclass

from app.normalise import Normalised, normalise

# A run of 10 or more digits, with the country code when the writer typed one.
NUMBER_RUN = re.compile(r"(?<![\d+])(\+?880)?(\d{10,20})(?!\d)")

# A Bangladeshi mobile number, with or without its leading 0.
MOBILE = re.compile(r"0?1[3-9]\d{8}")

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


@dataclass(frozen=True)
class Entity:
    type: str
    """PHONE, NID, or NUMBER when we cannot tell what it is."""
    start: int
    """Where it sits in the original message."""
    end: int
    value: str
    """The digits alone, so the same number always gets the same token."""
    score: float


def detect(message: str) -> list[Entity]:
    normalised = normalise(message)

    found = []
    for match in NUMBER_RUN.finditer(normalised.text):
        entity = _classify(normalised, match)
        if entity is not None:
            found.append(entity)
    return found


def _classify(normalised: Normalised, match: re.Match) -> Entity | None:
    country_code, digits = match.group(1), match.group(2)

    def entity(type_: str, value: str, score: float) -> Entity:
        start = normalised.source_index[match.start()]
        end = normalised.source_index[match.end() - 1] + 1
        return Entity(type=type_, start=start, end=end, value=value, score=score)

    if (country_code or len(digits) == 11) and MOBILE.fullmatch(digits):
        return entity("PHONE", _phone_value(digits), 0.95)

    if len(digits) == 13:
        return entity("NID", digits, 0.9)

    if len(digits) == 17:
        # A birth registration number is also 17 digits. Feature 3 tells them apart.
        return entity("NID", digits, 0.7)

    if len(digits) == 10:
        clue = _clue(normalised.text, match.start(), match.end())
        if clue == "ORDER":
            return None
        if clue == "NID":
            return entity("NID", digits, 0.9)
        if clue == "PHONE" and MOBILE.fullmatch(digits):
            return entity("PHONE", _phone_value(digits), 0.85)

    # shortcut: any other long run is hidden as an unclear number, which is safe
    # but noisy. Feature 3 names the bank, card, TIN and passport lengths.
    return entity("NUMBER", digits, 0.5)


def _phone_value(digits: str) -> str:
    return digits if digits.startswith("0") else "0" + digits


def _clue(text: str, start: int, end: int) -> str | None:
    """What the nearest naming word says this number is."""
    words = list(WORD.finditer(text))
    before = [word for word in words if word.end() <= start][-NEARBY_WORDS:]
    after = [word for word in words if word.start() >= end][:NEARBY_WORDS]

    best: str | None = None
    best_distance = None
    for word in before + after:
        written = word.group().lower()
        kind = STRONG_WORDS.get(written) or WEAK_WORDS.get(written)
        if kind is None:
            continue
        # A strong word always beats a weak one, however far away it is.
        rank = (0 if written in STRONG_WORDS else 1,)
        distance = start - word.end() if word.end() <= start else word.start() - end
        if best_distance is None or rank + (distance,) < best_distance:
            best, best_distance = kind, rank + (distance,)
    return best
