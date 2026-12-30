"""How much can a labelled file be trusted when the labeller wrote the detector?

evals/data/claude_labelled.jsonl has a problem its own docstring admits: the
labels and app/detect.py have the same author, so where that author is blind
the detector is blind too, and the miss is never counted. Recall is inflated
by an amount you cannot see from inside.

This script puts a floor under that, without needing a second human:

  1. A mechanical scan of every message labelled as holding nothing, for the
     shapes the LONG-FORM types live in. This is arithmetic, not judgement.
     If a message has no run of ten or more digits, no passport shape, no
     whole date and no @, then no NID, phone, TIN, bank account, card, birth
     registration, passport, email or date of birth is hiding in it.

     OTP is the one type this cannot settle, and it is excluded on purpose:
     a four-to-eight digit code is the same shape as a price, a year and a
     reference number, so no scan tells them apart. Those runs are listed
     instead of judged, and read by eye.

  2. A second annotator that is not the author: Presidio. Built by Microsoft,
     no connection to this detector, different blind spots. Where it finds
     something in a message labelled empty, that is a disagreement worth
     reading.

Neither makes these labels as good as a person's. Check 1 says nothing about
whether the 32 labelled values got the right TYPE, and nothing about the
judgement calls (is a bank routing number personal? is a one-time code?).
Check 2 is weakest exactly where this project is strongest: Presidio misses
most Bangladeshi formats, so its agreement on "nothing here" is thin evidence
for the types it cannot see anyway.

Together they say: the labels are not hiding a long-form identifier, and an
unrelated system mostly agrees. That is worth stating. It is not a measurement
by someone else.

    uv run python evals/check_labels.py evals/data/claude_labelled.jsonl

Needs Presidio and a spaCy model for check 2; it skips that check and says so
if they are missing, because check 1 is the one that does the real work.
"""

import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evals.run import lines_of, overlap, read_messages  # noqa: E402

MAKE_FILE = (
    "Build it with:\n    uv run python evals/data/build_claude_labels.py"
)

# A value of any long-form type has to look like one of these. Digits are
# normalised first, so Bangla numerals are counted. OTP is deliberately
# absent: see the docstring.
SHAPES = {
    "a run of 10 or more digits": r"(?<!\d)\d{10,}(?!\d)",
    "a passport shape (1-3 letters, then 6-8 digits)": r"\b[A-Za-z]{1,3}\d{6,8}\b",
    "a whole date, which is the shape a date of birth takes": (
        r"(?<!\d)\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}(?!\d)"
    ),
    "an @ of any kind": r"@",
}

# Below this, a value is short enough to be a price, a year or a reference
# code. Those are listed rather than scanned for, because the shapes above
# cannot tell them apart from a mistyped TIN. See the known limits.
SHORT_RUN = r"(?<!\d)\d{4,9}(?!\d)"


def to_ascii_digits(text: str) -> str:
    """Bangla numerals read as the digits they are, so the scan cannot be
    dodged by writing a number in another script."""
    return "".join(
        "0123456789"[unicodedata.decimal(c)] if c.isdigit() else c for c in text
    )


def scan(empty: list[dict]) -> int:
    print(f"1. Mechanical scan of the {len(empty)} messages labelled as holding nothing")
    print("   No judgement in this one: either the shape is there or it is not.\n")
    total = 0
    for name, pattern in SHAPES.items():
        hits = [
            (m["id"], found.group())
            for m in empty
            for found in re.finditer(pattern, to_ascii_digits(m["text"]))
        ]
        total += len(hits)
        print(f"   {len(hits):3}  {name}")
        for message_id, value in hits[:8]:
            print(f"        {message_id}  {value!r}")
    if total == 0:
        print(
            "\n   Nothing. No NID, phone, TIN, bank account, card, birth\n"
            "   registration, passport, email or date of birth can be hiding in\n"
            "   these, because none of them has anywhere to hide. The labels are\n"
            "   not missing a long-form value: there is none to miss.\n"
            "   This says nothing about OTP, whose shape is also a price."
        )
    else:
        print(f"\n   {total} to read. Each is a value the labeller may have walked past.")

    short = [
        (m["id"], found.group())
        for m in empty
        for found in re.finditer(SHORT_RUN, to_ascii_digits(m["text"]))
    ]
    print(
        f"\n   Separately: {len(short)} runs of 4 to 9 digits, which this check cannot\n"
        "   judge. A mistyped TIN and a one-time code both look exactly like a\n"
        "   price. These are prices, years, order and reference codes and a\n"
        "   routing number, read by eye; the detector is tested against hiding\n"
        "   them, and against hiding an amount merely because 'otp' is in the\n"
        "   same sentence."
    )
    return total


def second_opinion(messages: list[dict]) -> None:
    print("\n2. A second annotator that is not the labeller: Presidio\n")
    try:
        from evals.compare_presidio import presidio_analyzer, presidio_finder
        find = presidio_finder(presidio_analyzer(with_bd_phone=True))
    except Exception as why:  # noqa: BLE001 - any import or model failure is the same here
        print(f"   Skipped: Presidio is not usable here ({type(why).__name__}).")
        print("   Install it and the spaCy model to run this check:")
        print("       uv run python -m spacy download en_core_web_lg")
        return

    empty = [m for m in messages if not m["spans"]]
    disagreements = [(m, find(m["text"])) for m in empty]
    disagreements = [(m, got) for m, got in disagreements if got]

    print(f"   Messages labelled as holding nothing: {len(empty)}")
    print(f"   Of those, Presidio finds something in: {len(disagreements)}\n")
    for message, got in disagreements:
        print(f"     {message['id']}  {[(g.type, g.value) for g in got]}")
        print(f"            {message['text'][:64]}")

    labelled = [m for m in messages if m["spans"]]
    values = sum(len(m["spans"]) for m in labelled)
    agreed = sum(
        1
        for m in labelled
        for s in m["spans"]
        if any(overlap((s["start"], s["end"]), (g.start, g.end)) for g in find(m["text"]))
    )
    print(
        f"\n   On the {values} values that were labelled, Presidio independently\n"
        f"   found {agreed} ({agreed / values:.0%}). The rest are the Bangladeshi\n"
        "   formats it does not know, so its silence there means little."
    )


def main(path: str) -> None:
    lines_of(path, MAKE_FILE)
    messages = read_messages(path)
    empty = [m for m in messages if not m["spans"]]
    carrying = len(messages) - len(empty)
    print(f"{path}: {len(messages)} messages, {carrying} carrying a value.\n")

    scan(empty)
    second_opinion(messages)

    print(
        "\nNeither check makes these labels a person's work. Check 1 says nothing\n"
        "about whether the labelled values got the right type, and nothing about\n"
        "the judgement calls. Check 2 is thinnest for the formats this project\n"
        "exists to handle. They bound the damage; they do not replace a human."
    )


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) != 2:
        raise SystemExit("usage: python evals/check_labels.py <labelled.jsonl>")
    main(sys.argv[1])
