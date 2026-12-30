"""Builds claude_labelled.jsonl: Claude's labels over the user's messages.

READ THIS BEFORE QUOTING ANY NUMBER PRODUCED FROM THIS FILE.

The 200 messages are the user's and their friends'. The labels are Claude's.
Claude also wrote app/detect.py. So a score measured here is a detector being
marked against the judgement of the same assistant that built it, and that is
worth less than it looks:

  - Recall is inflated. If Claude failed to notice that something is an
    identifier, it is absent from the labels AND the detector will not find
    it, so it cannot be counted as a miss. The two share their blind spots.

  - Precision is more honest. A false alarm is the detector hiding something
    Claude marked as ordinary, and those disagreements are real.

So this file is a smoke test, not an evaluation. It proves the pipeline runs
end to end and it surfaces crashes and obvious errors. It does not say how
well the detector works on data nobody involved in writing it has seen.

The honest version of this file is evals/data/dev.jsonl, labelled by the user
with evals/label.py. That one is still the thing that fills the README's
scores table. This one must never be the source for it.

Offsets are found with str.find, never counted by hand. The build fails loudly
if a value does not appear in its message, so a typo cannot silently produce a
label pointing at the wrong characters.

    uv run python evals/data/build_claude_labels.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from evals.label import read_raw  # noqa: E402

RAW = Path(__file__).parent / "raw.txt"
OUT = Path(__file__).parent / "claude_labelled.jsonl"

# Everything not listed is banglish.
BANGLA = {4, 9, 17, 24, 31, 38, 43, 49, 68, 77, 84, 89, 99,
          112, 116, 125, 138, 143, 167, 182, 194}
# 50 was in here and should not have been: "money sent but recipient bollo
# pay nai" has two Bangla words in it. Found by the language threshold work,
# not by rereading - which is the point about one person labelling.
ENGLISH = {6, 10, 25, 33, 39, 42, 70, 85, 87, 115, 117, 128, 189}
MIXED = {21, 34, 50, 56, 61, 98, 126, 144, 151, 163}

# id -> the values in it that are personal data, exactly as written.
# Everything not listed here was judged to hold none. That is most of them,
# and those are the messages that make a false alarm countable.
SPANS: dict[int, list[tuple[str, str]]] = {
    1: [("PHONE", "01712-445566")],
    6: [("PHONE", "01634221109")],
    11: [("NID", "1992765443321")],
    19: [("PHONE", "01815 667722")],
    # Twelve digits, which is not a length the NID has. The person calls it
    # their NID, so that is what it is labelled; whether the detector agrees
    # is the detector's problem and exactly what is being measured.
    23: [("NID", "7731 2209 8841")],
    24: [("PHONE", "০১৯১১২২৩৩৪৪")],
    28: [("PHONE", "01777-001122")],
    31: [("PHONE", "০১৬২২৩৩৪৪৫৫")],
    40: [("PHONE", "01998 776655")],
    46: [("PHONE", "01733445566")],
    51: [("CARD", "4456 7781 2290 0031")],
    52: [("BANK", "2051 0099 8876 21")],
    53: [("PASSPORT", "BR0229918")],
    54: [("TIN", "445-882-990")],
    55: [("BIRTH_REG", "19998822110099332")],
    # Added when OTP and DOB became types. Before that both of these were
    # labelled as holding nothing, and both went out in the clear.
    58: [("DOB", "1998-07-12")],
    # No dot after the @, because that is how it was typed. Still the
    # person's email address as far as the person is concerned.
    56: [("EMAIL", "r12shuvo@gmail")],
    57: [("PHONE", "01712009988")],
    61: [("PASSPORT", "AB1123456")],
    62: [("PHONE", "01811223344")],
    64: [("NID", "7731220988")],
    65: [("PHONE", "01655 443322")],
    74: [("PHONE", "01722110033")],
    85: [("PHONE", "01966 220099")],
    92: [("PHONE", "01712003300"), ("PHONE", "01819774411")],
    100: [("CARD", "4921 0087 7765 3300")],
    105: [("BANK", "1402 5566 7788 99")],
    114: [("OTP", "882211")],
    117: [("PHONE", "01700112233")],
    137: [("PHONE", "01712556677")],
    151: [("PHONE", "01722003311")],
    156: [("PHONE", "01655009988")],
    181: [("PHONE", "01899665544")],
}

# Judgement calls worth writing down, because someone will disagree:
#
#   008 #BZ99213, 018 PAY77231, 027 8GH22KPL09, 029 TRK-5567A1, 045 INV00231,
#   049 99KLP23, 050 7YHN44RT, 078 SAVE50, 111 XZ-STORE, 122 55POKL22,
#   130 *247#, 169 CARE-99210, 170 77213
#       Order, reference, transaction, promo and ticket codes. They identify
#       a thing, not a person. Hiding them would be a false alarm.
#
#   096 1995/1999
#       A birth YEAR, discussed as being wrong in a profile. A year on its
#       own identifies nobody, so it stays unlabelled even though DOB is now
#       a type. Only a whole date is labelled. See 058, which is one.
#
#   059 routing number 090260325
#       Identifies a bank branch, not a person. Public information.
#
#   060 agent number 01544-props221
#       Garbled beyond being any identifier. Left unlabelled.
#
#   063 card ending 0031
#       Four digits. Not enough to identify a card.
#
#   093 Shamim, 094 Md Shamim Hossain, 144 মিরপুর ১০
#       Names and places. Deliberately out of scope for version 1.
#
#   120 "keu 5000 niye gese ami otp diyi nai"
#       The amount taken, not a code. The word "otp" is in the sentence
#       because the writer is saying they never gave one. Not labelled, and
#       the detector is tested against hiding it.


def language_of(number: int) -> str:
    if number in BANGLA:
        return "bangla"
    if number in ENGLISH:
        return "english"
    if number in MIXED:
        return "mixed"
    return "banglish"


def build() -> list[dict]:
    messages = read_raw(str(RAW))
    if len(messages) != 200:
        raise SystemExit(f"expected 200 messages, found {len(messages)}")

    out = []
    for number, text in enumerate(messages, start=1):
        spans = []
        cursor = 0
        for kind, value in SPANS.get(number, []):
            start = text.find(value, cursor)
            if start < 0:
                raise SystemExit(
                    f"message {number}: {value!r} is not in {text!r}. "
                    "Fix the label; never move the offset by hand."
                )
            spans.append({"type": kind, "start": start, "end": start + len(value)})
            cursor = start + len(value)
        out.append({
            "id": f"dev-{number:03d}",
            "language": language_of(number),
            "text": text,
            "spans": spans,
        })
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    rows = build()
    OUT.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )
    spans = sum(len(row["spans"]) for row in rows)
    carrying = sum(1 for row in rows if row["spans"])
    print(f"Wrote {OUT} - {len(rows)} messages, {spans} spans in {carrying} of them.")
    print(f"{len(rows) - carrying} messages hold nothing; those measure false alarms.")
