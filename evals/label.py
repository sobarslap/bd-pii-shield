"""Label messages by hand, without counting characters.

    python evals/label.py evals/data/raw.txt evals/data/dev.jsonl

`raw.txt` is one message per line, as your friends sent them. Blank lines and
lines starting with # are skipped. The labelled file is written as you go, one
line at a time, so stopping with Ctrl+C loses nothing and running it again
picks up where you left off.

WHY THE SUGGESTIONS ARE DELIBERATELY STUPID
-------------------------------------------
This offers you candidate spans to label, and it finds them with its own crude
pattern: a run of digits, an email, a letter or two followed by digits. It does
NOT use app/detect.py, and that is the whole point.

If the detector chose what you were asked about, anything the detector cannot
see would never be offered, so you could never label it, so it could never be
counted as a miss. Recall would come out at 100% by construction and the number
would be a lie. The suggester has to be independent of the thing being measured.

It is crude, so it will miss things. That is what [a] is for: add anything it
missed by typing the value. A span you add by hand counts exactly the same.
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evals.run import read_messages  # noqa: E402

# Bangla digits, and the separators people put inside numbers.
DIGIT = r"0-9\u09E6-\u09EF"
GAP = r"\s.\-\u2010-\u2015"

CANDIDATE = re.compile(
    rf"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"
    rf"|(?<![A-Za-z0-9])[A-Za-z]{{1,2}}[{DIGIT}]{{5,9}}(?![A-Za-z0-9])"
    rf"|[{DIGIT}][{DIGIT}{GAP}]*[{DIGIT}]"
)
# Six. Lowering this to four would let a four-digit PIN be offered, but it
# also offers every price and year, which is about twenty extra presses over
# two hundred messages. Not worth it: a short code that the suggester skips
# can still be typed whole at the "anything missed?" prompt, which is what
# that prompt is for.
ENOUGH_DIGITS = 6

KEYS = {
    "p": "PHONE",
    "n": "NID",
    "b": "BIRTH_REG",
    "t": "TIN",
    "k": "BANK",
    "c": "CARD",
    "s": "PASSPORT",
    "o": "OTP",
    "d": "DOB",
    "e": "EMAIL",
    # "m" for naam. The blind annotator was asked not to mark names, so no
    # scored label file holds one yet; the key exists so the next pass can.
    "m": "NAME",
}
LANGUAGES = {"1": "banglish", "2": "bangla", "3": "english", "4": "mixed"}

PROMPT_TYPE = (
    "  what is it? [p]hone [n]id [b]irth [t]in [k]bank [c]ard [s]passport "
    "[e]mail [m]name [x]not personal > "
)
PROMPT_LANGUAGE = "  language? [1]banglish [2]bangla [3]english [4]mixed > "


def candidates(text: str) -> list[tuple[int, int]]:
    """Anything that might be personal data, found crudely and on purpose."""
    spans = []
    for match in CANDIDATE.finditer(text):
        value = match.group()
        if "@" not in value and sum(character.isdigit() for character in value) < ENOUGH_DIGITS:
            continue
        # Trim separators the pattern swept up at either end.
        start, end = match.start(), match.end()
        while start < end and text[start] in " .-":
            start += 1
        while end > start and text[end - 1] in " .-":
            end -= 1
        spans.append((start, end))
    return spans


def overlaps(spans: list[dict], start: int, end: int) -> bool:
    return any(start < s["end"] and s["start"] < end for s in spans)


def read_raw(path: str) -> list[str]:
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        # A traceback here helps nobody. This is the first command a new
        # person runs, and the file it wants is one they have to write.
        raise SystemExit(
            f"{path} does not exist yet.\n\n"
            "It holds the messages you want to label, one per line, written by\n"
            "you and your friends with invented numbers. Lines starting with #\n"
            "are ignored, so you can keep notes in it.\n\n"
            f"Make a starter file with:\n"
            f"    uv run python evals/label.py --new {path}\n"
        ) from None
    messages = [line.strip() for line in lines if line.strip() and not line.startswith("#")]
    if not messages:
        raise SystemExit(
            f"{path} has no messages in it yet, only blank lines or # notes.\n"
            "Add one message per line, then run this again."
        )
    return messages


def already_done(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {
        json.loads(line)["id"]
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }


def show(text: str, start: int, end: int) -> str:
    return f"{text[:start]}>>>{text[start:end]}<<<{text[end:]}"


def ask(question: str, allowed: set[str]) -> str:
    """Takes the first word, so a pasted line still answers the question.

    Someone copying a crib sheet pastes "1    banglish", not "1", and being
    told off for it 200 times would be the tool's fault, not theirs. Only the
    menu questions go through here. A value typed at "anything missed?" is
    read whole, because a real value can contain spaces.
    """
    while True:
        words = input(question).strip().lower().split()
        if words and words[0] in allowed:
            return words[0]
        print(f"    please answer one of: {' '.join(sorted(allowed))}")


def label_one(text: str, ask_type=None, ask_language=None, ask_extra=None) -> dict:
    """The whole decision for one message. The asking is passed in so a test
    can drive it without a keyboard."""
    ask_type = ask_type or (lambda: ask(PROMPT_TYPE, set(KEYS) | {"x"}))
    ask_language = ask_language or (lambda: ask(PROMPT_LANGUAGE, set(LANGUAGES)))
    ask_extra = ask_extra or (lambda: input("  anything missed? [enter] no, or type it > ").strip())

    language = LANGUAGES[ask_language()]
    spans: list[dict] = []

    found = candidates(text)
    if found:
        print(f"  {len(found)} thing(s) that might be personal data:")
    for start, end in found:
        print(f"\n    {show(text, start, end)}")
        key = ask_type()
        if key != "x" and not overlaps(spans, start, end):
            spans.append({"type": KEYS[key], "start": start, "end": end})

    while True:
        extra = ask_extra()
        if not extra:
            break
        start = text.find(extra)
        if start < 0:
            print("    that is not in the message, character for character. try again.")
            continue
        end = start + len(extra)
        # A hand-typed value wins over anything it overlaps. The suggester is
        # crude by design and often finds only part of a value: it offered
        # "99-1234" out of "AB-99-1234". Refusing the correction would leave
        # the machine's half-right guess in the file, which is the opposite of
        # what this is for.
        clobbered = [s for s in spans if start < s["end"] and s["start"] < end]
        print(f"\n    {show(text, start, end)}")
        key = ask_type()
        if key == "x":
            continue
        for span in clobbered:
            print(f"    replacing the {span['type']} you labelled at {span['start']}")
            spans.remove(span)
        spans.append({"type": KEYS[key], "start": start, "end": end})

    spans.sort(key=lambda s: s["start"])
    return {"language": language, "text": text, "spans": spans}


STARTER = """\
# Your messages, one per line. Lines starting with # are ignored, so these
# notes can stay.
#
# INVENTED DATA ONLY. No real phone number, NID or name belongs in here.
#
# Aim for about 200 lines, and make roughly half of them contain no personal
# data at all. Those matter as much as the others: they are the only way a
# false alarm can be counted. Order numbers, prices, dates and tracking
# codes are exactly what the detector has to learn to leave alone.
#
# Mix the languages. Banglish, Bangla, English, and messages that switch
# halfway. Write them the way people actually type: short, lower case, with
# dashes and spaces inside numbers.
#
# Delete these notes or leave them, it makes no difference.
#
# Two examples of the shape, left commented out on purpose. They are
# Claude's sentences, and if they were live they would become dev-001 and
# dev-002 and quietly put Claude's writing into your measured set.
#
#   amar notun number 01712-345678, update kore den
#   order 9876543210 ta kothay? tracking dekhacche na

"""


def write_starter(path: str) -> None:
    """Writes the template, and never over the top of real work."""
    target = Path(path)
    if target.exists():
        raise SystemExit(f"{path} already exists. Not touching it.")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(STARTER, encoding="utf-8")
    print(f"Wrote {path}. Open it, add your messages one per line, then run:")
    print(f"    uv run python evals/label.py {path} evals/data/dev.jsonl")


def main(raw_path: str, out_path: str) -> None:
    messages = read_raw(raw_path)
    out = Path(out_path)
    done = already_done(out)
    todo = [
        (f"dev-{number:03d}", text)
        for number, text in enumerate(messages, start=1)
        if f"dev-{number:03d}" not in done
    ]

    if not todo:
        print(f"All {len(messages)} messages are already labelled in {out}.")
        return
    print(f"{len(done)} already done, {len(todo)} to go. Ctrl+C stops and keeps what you did.\n")

    labelled = 0
    try:
        for id_, text in todo:
            print(f"[{id_}]  {text}\n")
            message = {"id": id_, **label_one(text)}
            with out.open("a", encoding="utf-8") as file:
                file.write(json.dumps(message, ensure_ascii=False) + "\n")
            labelled += 1
            print(f"  saved, {len(message['spans'])} span(s)\n{'-' * 70}\n")
    except (KeyboardInterrupt, EOFError):
        print("\n\nstopped.")

    print(f"\nLabelled {labelled} this time. {out} now holds {len(done) + labelled} messages.")
    if labelled:
        read_messages(str(out))  # stops here if anything is malformed
        print("Checked: the file is valid. Score it with:")
        print(f"  uv run python evals/run.py {out}")


if __name__ == "__main__":
    # Bangla text in a Windows console dies on cp1252 without this.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) == 3 and sys.argv[1] == "--new":
        write_starter(sys.argv[2])
    elif len(sys.argv) == 3:
        main(sys.argv[1], sys.argv[2])
    else:
        raise SystemExit(
            "usage: python evals/label.py <raw.txt> <out.jsonl>\n"
            "   or: python evals/label.py --new <raw.txt>"
        )
