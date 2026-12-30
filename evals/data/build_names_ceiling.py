"""Builds a NAME-only label file from one careful reading of all 200 messages.

    python evals/data/build_names_ceiling.py

READ THIS BEFORE QUOTING ANY NUMBER PRODUCED FROM THIS FILE.

Claude read all 200 collected messages, one by one, looking for a person's
name, and wrote down every one it found. Claude also wrote the detector and
the name rule being scored. That is the same contamination that made
`claude_labelled.jsonl` score a meaningless 1.00: where the reader fails to
recognise something as a name, it is missing from these labels *and*
invisible to the detector, so it is never counted as a miss.

So the number this file produces is a CEILING, not a score. It says "recall is
at most this", and it cannot say more. Treat a real NAME recall figure as
unmeasured until an outside annotator marks names on these messages; the
labelling tool now has a key for them (`m`), and `blind_brief.md` is the
package to send.

What the reading found, and did not:

  dev-093  two names in a correction - the customer says which spelling is wrong
  dev-094  one name, with the honorific, taken off the customer's own NID

Nothing else in the other 198 messages is a person's name. Three near things
were considered and left out on purpose:

  dev-056  "r12shuvo@gmail" carries a given name inside an email address. It is
           already hidden whole as EMAIL, so marking the name inside it would
           score the same value twice.
  dev-144  "মিরপুর ১০" is a place, not a person. It is real personal data and it
           is NOT hidden - see the address limit in the README. It is left out
           because this file scores names, and inventing an ADDRESS type here
           would be scoring a type the detector does not claim to find.
  dev-152  "robi" is the mobile operator, not the given name that shares its
           spelling. Brand, not person.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "blind_annotator.jsonl"
OUT = HERE / "names_ceiling.jsonl"

# Every name the reading found, as (message id, exact value).
NAMES = [
    ("dev-093", "Shamim"),
    ("dev-093", "Shaium"),
    ("dev-094", "Md Shamim Hossain"),
]


def main() -> None:
    if not SOURCE.exists():
        raise SystemExit(f"Expected the blind annotator's file at {SOURCE}")

    rows = {}
    for line in SOURCE.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            rows[row["id"]] = {"id": row["id"], "language": row["language"],
                               "text": row["text"], "spans": []}

    for message_id, value in NAMES:
        if message_id not in rows:
            raise SystemExit(f"{message_id} is not in {SOURCE.name}")
        text = rows[message_id]["text"]
        if text.count(value) != 1:
            raise SystemExit(f"{message_id}: {text.count(value)} matches, expected exactly 1")
        start = text.index(value)
        rows[message_id]["spans"].append(
            {"type": "NAME", "start": start, "end": start + len(value)}
        )

    for row in rows.values():
        row["spans"].sort(key=lambda span: span["start"])

    OUT.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows.values()),
        encoding="utf-8",
    )
    print(f"Wrote {len(rows)} messages and {len(NAMES)} name spans to {OUT.name}")
    print("  This is a ceiling, not a score. Claude labelled it and Claude wrote the rule.")


if __name__ == "__main__":
    sys.exit(main())
