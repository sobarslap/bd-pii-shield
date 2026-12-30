"""Converts another annotator's label file into the format evals/run.py reads.

    python evals/data/build_second_annotator.py                    # annotator 2
    python evals/data/build_second_annotator.py <in.jsonl> <out.jsonl>

READ THIS BEFORE QUOTING ANY NUMBER PRODUCED FROM THIS FILE.

Two annotators have now labelled these 200 messages. Everything below describes
annotator 2 (`second_annotator_raw.jsonl`). Annotator 3 was given only
`blind_brief.md` and `messages.txt` - no README, no source, no other labels -
and its file (`blind_annotator_raw.jsonl`) needs none of the three fixes below:
no renamed types, no unscorable types, no altered text. It is still a model
reading text, not a Bangladeshi person who has used these wallets.

The labels come from a different annotator working from the same 200 messages.
That makes them better evidence than `claude_labelled.jsonl`, which Claude wrote
after writing the detector, but it does NOT make them a human answer key:

  * The annotator was given this project's own README and conclusions. Its notes
    quote them back ("matches your 'probably permanent' conclusion"). So where
    this project reasoned wrongly, the annotator had every chance to inherit it.
  * It is still a language model reading text, not a Bangladeshi person who has
    used these wallets.

Agreement with Claude's labels is 33 of 34 spans. Read that as two annotators
with a shared source of error, not as confirmation.

Three things in the source file are dropped here, and each is printed when this
script runs so the exclusion is never silent:

  message 60  The annotator's copy of the message is not the message. Where
              raw.txt has the garbled "01544-props221", their copy reads
              "01544-221109", a clean phone number, and they labelled that.
              A label written against altered text cannot score anything, so
              the whole message is left out rather than scored either way.

  ROUTING     They mask "routing number 090260325"; this project decided a
              routing number names a branch, not a person, and left it visible.
              run.py has no ROUTING type, and adding one is a scope decision
              for the project owner, so the span is excluded and counted here.
              It is a real disagreement, not noise: if their call is right, the
              detector leaks it.

  language    Their file has none. The language of each message is carried over
              from claude_labelled.jsonl, so the per-language breakdown in the
              score is Claude's reading, not theirs. The headline numbers do
              not depend on it.
"""

import json
import sys
from collections import Counter
from pathlib import Path

# These messages are Bangla. Windows consoles default to cp1252 and crash on
# them, which would hide the very exclusions this script exists to report.
sys.stdout.reconfigure(encoding="utf-8")

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "second_annotator_raw.jsonl"
MINE = HERE / "claude_labelled.jsonl"
OUT = HERE / "second_annotator.jsonl"

# Their names for types this project already has.
ALIAS = {"ACCOUNT": "BANK", "OTP_PIN": "OTP"}

# Types run.py cannot express. Excluded, and reported.
UNSCORABLE = {"ROUTING"}

# The message whose text they changed. See the docstring.
ALTERED = 60


def convert(theirs: dict[int, dict], mine: dict[int, dict]) -> tuple[list, list, Counter]:
    """Returns (rows for run.py, messages dropped, spans excluded by type).

    Kept apart from file reading so the three judgement calls in the docstring
    can be tested without any file on disk.
    """
    rows, dropped, excluded = [], [], Counter()
    for number in sorted(mine):
        ours = mine[number]
        them = theirs[number]

        # The text that counts is this project's, never the annotator's copy.
        # Leading and trailing space is not a change to the message; anything
        # else is, and the whole message goes rather than be scored wrongly.
        if them["text"].strip() != ours["text"].strip():
            dropped.append((number, them["text"], ours["text"]))
            continue

        spans = []
        for span in them["pii"]:
            kind = ALIAS.get(span["type"], span["type"])
            if kind in UNSCORABLE:
                excluded[kind] += 1
                continue
            # Their offsets are into their copy, which can be shifted by the
            # stripped space. Find the value in OUR text instead of trusting
            # a number, the same way build_claude_labels.py does.
            if ours["text"].count(span["text"]) != 1:
                raise SystemExit(
                    f"message {number}: value appears "
                    f"{ours['text'].count(span['text'])} times, cannot place it"
                )
            start = ours["text"].index(span["text"])
            spans.append({
                "type": kind, "start": start, "end": start + len(span["text"]),
            })

        rows.append({
            "id": ours["id"],
            "language": ours["language"],  # ours, not theirs - see the docstring
            "text": ours["text"],
            "spans": spans,
        })
    return rows, dropped, excluded


def main() -> None:
    source, out = SOURCE, OUT
    if len(sys.argv) == 3:
        source, out = Path(sys.argv[1]), Path(sys.argv[2])
    elif len(sys.argv) != 1:
        raise SystemExit("usage: build_second_annotator.py [<in.jsonl> <out.jsonl>]")
    if not source.exists():
        raise SystemExit(f"Put the annotator's file at {source}")

    theirs = {r["id"]: r for r in read(source)}
    mine = {int(r["id"].split("-")[1]): r for r in read(MINE)}
    if len(theirs) != len(mine):
        raise SystemExit(f"{len(theirs)} their lines against {len(mine)} of ours")

    rows, dropped, excluded = convert(theirs, mine)

    out.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8"
    )

    kept = sum(len(r["spans"]) for r in rows)
    print(f"Wrote {len(rows)} messages and {kept} spans to {out.name}")
    for number, theirtext, ourtext in dropped:
        print(f"\n  DROPPED message {number}: their copy is not the message.")
        print(f"    raw.txt : {ourtext}")
        print(f"    theirs  : {theirtext}")
    for kind, count in sorted(excluded.items()):
        print(f"\n  EXCLUDED {count} {kind} span(s): run.py has no such type.")
        print("    This project leaves these visible. If that call is wrong,")
        print(f"    the real miss count is {count} higher than the score shows.")
    print(f"\n  Scored spans: {kept}. Spans in their file: "
          f"{sum(len(r['pii']) for r in theirs.values())}.")


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


if __name__ == "__main__":
    main()
